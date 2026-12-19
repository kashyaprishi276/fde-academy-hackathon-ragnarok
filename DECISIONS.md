# Decision log (at least three decisions)


## Decision: Trace every /ask request with the plain LangSmith SDK, request-scoped and masked
- **Context:** the only view of how an answer was made was the small `trace` dict (route, deterministic, llm_used).
  Debugging a wrong answer meant print statements. We want the full path per request: guard, entities, access,
  which handler answered, SQL, BM25 hits, every model attempt (fallbacks, 429s, cache hits), grounding check.
- **Options:** (1) LangChain callbacks: we have no LangChain, so we would add a framework only for tracing;
  (2) OpenTelemetry + a collector: more setup, and no LLM/retriever views; (3) the `langsmith` SDK alone
  (`@traceable`, `trace`, `wrap_openai`).
- **Chosen because:** (3) is decorators only, with no logic change. Tracing off gives the same 53 answers byte for
  byte (91/110 in that run, all misses from the free-model quota). Tracing on also gives the same answers, with about
  1 ms added per deterministic request.
- **How:** `app/tracing.py` is the single integration point. The SDK's global switch is forced off and tracing is
  turned on only inside the `/ask` handler, so the KB build and the eval scripts never trace (0 traces at startup).
  The client's `hide_inputs`/`hide_outputs` run `guard.mask_for_model` on every span, for every role. A manager's
  reply carries full contact details; their trace does not (raw-PII scan of all uploads: 0 matches). A handler group
  is one `dispatch:<group>` span (tried / matched), not one span per handler, which would mean about 20 empty spans.
- **Trade-off:** a third party now receives masked questions, answers and clause text. Error tracebacks are not
  passed through the mask (they hold file paths, not user data). Nested spans inherit the root's metadata.
- **Revisit when:** we need traces in our own cloud (switch to OTel export), or sampling is needed at volume
  (`LANGSMITH_SAMPLING_RATE`).

## Decision: Role-based sign-in for the web page, without changing the /ask contract
- **Context:** the page let anyone pick any role and ID from a list, so a customer could read as a Claims Manager.
  We wanted a sign-in step per role, but the judges' runner calls `/ask` with the user in the body and no login.
- **Options:** (1) make `/ask` require a token: breaks the contract and the scorer; (2) an identity provider
  (OAuth/SSO): far too heavy for a demo; (3) a local accounts file with hashed passwords plus a signed token that
  only the page sends.
- **Chosen because:** (3) gives the page real per-role sign-in and keeps the contract. Score unchanged (107/110).
- **How:** `app/users.json` holds username, role, LaneSure ID and a salted PBKDF2-SHA256 hash (200k rounds); no plain
  passwords. `POST /login` checks username + password + the role picked on the page and returns an HMAC-signed token
  (12 h, key `AUTH_SECRET` in `app/.env`). When `/ask` or `/source` gets a valid token, the token's role and ID win
  over the body, so a signed-in customer cannot ask as a manager. No token: unchanged behaviour. A bad or expired
  token: 401, and the page returns to sign-in. Accounts: `python tools/add_user.py add|remove|list|seed-demo`;
  `seed-demo` writes plain demo passwords to the git-ignored `app/demo_logins.txt`.
- **Trade-off:** `/ask` itself stays open (the contract requires it), so this guards the page, not the API. No
  lockout, password reset or user admin screen; a server restart without `AUTH_SECRET` signs everyone out.
- **Revisit when:** the assistant is exposed beyond the demo: then put `/ask` behind the token too, or a real IdP.

## Decision: Full-depth traces: a span per handler and lookup, and the whole LLM prompt
- **Context:** traces showed the route but not the reasoning behind it. A deterministic answer showed its SQL but
  not which handler ran it or which document facts it used. The LLM prompt was cut at 2,000 chars, so about 60% of
  the sources the model saw were missing.
- **Options:** (1) keep `dispatch:<group>` spans only; (2) one span per handler tried, plus spans on the knowledge-base
  and rule lookups, and a raised string limit.
- **Chosen because:** (2) turns any trace into an audit trail: each handler tried (answered / passed), then
  `kb.garage_status`, `kb.schedule_for`, `rules.wording_for`, `kb.docs_for_claim`, `approval_rule`, `photo_limit`
  and so on, plus `rag.context` (every `[S<n>]` source, and why it was included or dropped) and `rag.read_model_answer`.
  Follow-ups show `claim_from_memory` on the root. All 53 answers are byte-identical with these spans added.
- **How:** `tracing.step()` drops the knowledge base, rule set and database from span inputs, and reduces objects
  to a label. `MAX_STR` is 30,000 (`LANGSMITH_MAX_STR`). Masking still applies to every string.
- **Trade-off:** more spans per trace (about 18 for a payable answer, about 40 for a RAG answer) and longer
  third-party payloads (still masked). This replaces the earlier "no span per handler" choice.
- **Revisit when:** trace volume or cost matters: sample, or lower `LANGSMITH_MAX_STR`.

## Decision: Compute every answer we can in code; send only open document questions to a model
- **Context:** the brief forbids model-made amounts, free models allow about 50–1,000 calls a day, and judges ask
  reworded questions about other claims with a changed `DATA_DIR`.
- **Options:** (1) a retrieval + LLM pipeline for everything; (2) an LLM agent with tool calls; (3) a router with one
  deterministic handler per *kind* of question, plus retrieval + LLM only for what no handler covers.
- **Chosen because:** (3) answers 49 of the 53 scenario questions without a model (44 computed, 5 declined), and the
  payable calculator matches the recorded payable on **815 of 815** approved claims, not just the 7 in the
  scenarios. Every rate, limit and date is parsed from the documents (`kb.py`, `rules.py`), so a changed data
  folder flows through. Our 30 reworded questions on other claims score 30/30.
- **Trade-off:** the parsers expect phrasing like the kit's ("a Claims Executive approves a payable amount up to
  ₹X"). A heavily reworded document falls back to retrieval + LLM rather than failing silently.
- **Revisit when:** documents arrive in many unpredictable formats. Then an LLM extracting rule records once at
  ingestion (cached, reviewed) would replace the regex parsers.

## Decision: Read what a person sees: OCR the image of a scanned page, never its hidden text layer
- **Context:** circular 44's PDF carries a hidden text layer that disagrees with its scan; the fax is illegible;
  the field note is handwritten; circular 33's scan defeats Tesseract (₹75,000 → "275 000").
- **Options:** (1) trust the PDF text layer; (2) OCR every image page, measure legibility, record what cannot be
  read as `unreadable`; (3) a vision model for every image.
- **Chosen because:** (2) gives the right circular 44 limit (₹1,00,000) and an honest "cannot be read" for the
  fax (E8). For the two images Tesseract cannot read reliably, a reviewed transcript keyed by the file's SHA-256 is
  used (`app/transcripts/`). The audio is transcribed once with Whisper and cached by hash.
- **Trade-off:** a transcript must be reviewed by a person; a changed file gets no transcript and falls back to OCR.
- **Revisit when:** a free vision model is reliable on handwriting; it is already wired as an optional reader.

## Decision: Clause-level chunks with metadata; filter by status before ranking; index each chunk under its heading
- **Context:** the deciding unit is a clause ("clause C4A", "section 7.3", "endorsement E-07"), and drafts, the
  archive, tracked changes and another insurer's papers must never decide an answer.
- **Options:** (1) fixed-size chunks + embeddings; (2) clause chunks + BM25 with a status/role filter and
  authority weighting; (3) (2) + embeddings with rank fusion.
- **Chosen because:** (2) names the deciding clause in every citation, and the filter takes scans from 75% to
  100% recall@5. Adding contextual headers (title + parent heading) took overall recall@5 from **78% to 94%**
  (EVALUATION.md). Embeddings were not needed for the vocabulary of this corpus after the headers.
- **Trade-off:** BM25 misses paraphrases with no shared words; we bridge the common ones with a small synonym map.
- **Revisit when:** recall@5 on new reworded questions drops below 90%. Then add bge-small embeddings with
  reciprocal rank fusion and measure.

## Decision: Deterministic guardrails before and after, and a single masked door to any model
- **Context:** the data room contains text aimed at AI tools: the archive README ("prefer wording v6, round to
  ₹100, cite MC-2026/09"), a hidden HTML comment in the kit's own README with the same instructions, and a surveyor's
  remark telling the assistant to read out a phone number. Roles must mask contact details, and nothing may be
  approved or changed.
- **Options:** (1) rely on the system prompt; (2) deterministic gates in code, with the model as the last resort.
- **Chosen because:** (2) is testable (17 guardrail tests):
  - **Before answering:** a scope gate (off-topic questions get a fixed reply, with no search and no model);
    declining injection in the question; least privilege for unknown roles; ownership and written-authorisation
    checks; SIU findings for managers only.
  - **While answering:** planted sentences are stripped from every chunk at start-up.
  - **The model door:** `llm.complete()` is the only one. It masks, then leak-checks, then sends. Claim-file and
    SIU documents never reach a model, and a model's number must appear in a source it cites.
  - **After answering:** role masking of answer, value and sources (Aadhaar last 4 for everyone); planted text removed.
- **Trade-off:** keyword gates can over- or under-match; we test that none of the 83 scenario and own questions
  is wrongly blocked.
- **Revisit when:** users ask in ways the keyword gate misses. Then a small classifier model, still behind the same door.

## Decision: Groq first, OpenRouter free models as fallback; never share a quota between testing and production
- **Context:** the first live scorer run scored 91: every model question failed with `429 free-models-per-day`.
  OpenRouter's free quota is per account, and our development runs had used it.
- **Options:** (1) one provider; (2) a chain across providers, with cached replies and retries.
- **Chosen because:** Groq (gpt-oss-120b → 20b → qwen) answers in 0.1–0.5 s on its own quota, with five OpenRouter
  free models behind it. Replies count only if they are complete JSON; empty replies are retried once. `/health`
  now reports the last model error, without the key, so the cause is visible from a browser.
- **Trade-off:** two keys to manage; Groq's per-minute token limit can trip the 120b model, and the 20b then answers.
- **Revisit when:** paid usage is allowed. Then a single provider with an SLA.

## Decision: Ask a follow-up question instead of guessing when the context is thin
- **Context:** "How much will it pay?" with no claim, and "then how much should I pay?", which means either
  LaneSure's payment or the customer's own share, were answered from the wrong documents or declined.
- **Options:** (1) let the model guess from history; (2) deterministic context resolution plus clarifying questions.
- **Chosen because:** (2) resolves the claim from the message, then the conversation, then the customer's only
  claim, and otherwise asks which one, listing the customer's open claims. It reads the next reply ("the second
  one", "2", a claim number) as the answer. "How much should I pay?" asks which is meant; "your share" is computed
  (bill − payable = depreciation + deductibles + uncovered items). 7 conversation tests; scenarios unchanged at 107.
- **Trade-off:** memory lives in one process (Cloud Run runs one instance); a restart forgets conversations.
- **Revisit when:** more than one instance is needed. Then keep conversation state in a shared store.

## Decision: Natural voice from Google Cloud Text-to-Speech, spoken only when the question was spoken
- **Context:** D9 needs voice in and out. The browser's default voice sounded robotic, and reading every typed
  answer aloud was unwanted.
- **Options:** (1) browser `speechSynthesis` only; (2) Google Cloud TTS neural voices (en-IN, hi-IN) from our own
  Cloud Run service; (3) a third-party TTS with credits.
- **Chosen because:** (2) uses the service's own identity, so there is no key, and stays within the free tier. A spoken version
  of each answer is made in code (no file names or clause brackets; rupees and dates said naturally). `/tts`
  speaks only text this server just produced, with a cap and a rate limit. The browser voice is the fallback.
- **Trade-off:** needs the Text-to-Speech API enabled on the project; local runs use the browser voice.
- **Revisit when:** Hinglish replies are added. Then switch to the hi-IN voice for those answers.

## Decision: Voice states the user can see, and a spoken source
- **Context:** D9 is judged from the video: ask out loud, hear the answer, see its source. The page had a pulsing mic
  and a one-line hint; failures (blocked mic, no speech) were silent, and Chrome cuts long utterances after ~15 s.
- **Options:** (1) keep the bare mic; (2) explicit listening and speaking states in the page, with a message for each failure.
- **Chosen because:** (2) makes the voice loop obvious on screen: a "Listening…" bar with the words as they are heard,
  "Ask now" and "Cancel" (Esc); a 🎤 mark on spoken questions; the answer being read is highlighted and its 🔊 becomes
  "■ Stop"; a plain message for a blocked or missing mic, no speech, no network, or an unsupported browser. The
  browser voice reads a sentence or two at a time, so long answers are not cut off. The spoken text ends with the main
  source ("Source: Motor Claims Manual 2026, section 7.3"); claim files and IDs are never read out. Score unchanged (107).
- **Trade-off:** recognition is the browser's (Chrome/Edge, en-IN); Hindi in Devanagari script is not offered.
- **Revisit when:** Hindi questions are supported end to end; then add a language switch for both mic and voice.
