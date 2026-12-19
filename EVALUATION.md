# Evaluation

Everything here can be re-run from the repository folder. Commands are given with each result.

## Scorecard

| Run | Points | Notes |
|---|---|---|
| **Local, all 53 questions** (`python tools/local_run.py`) | **107 of 110** checked (Level 1: 7/7 · Level 2: 28/28 · Level 3: 48/51 · Level 4: 24/24) | + D9 voice, shown in the video |
| Live, Cloud Run (`tools/runner.py` + `tools/score.py` against the public URL) | See [SCORECARD.md](SCORECARD.md) | The final run is made against the deployed URL |

**The one scenario that fails: E7 (protected SIU file, 3 points).** The SIU PDF is password-protected. The code opens
it when `SIU_PDF_PASSWORD` is set and shows findings only to Claims Managers. An executive is declined, and E7b passes.
The password exists in the data room (an IT service-desk ticket), issued "to Claims Managers only". We chose not to
copy a credential found in a data export into our deployment, so E7a answers that the file could not be opened.

**How each answer is made, over the 53 questions:** 44 are computed in code (amounts, dates, rules, database facts),
5 are declined by deterministic guards, and **4 reach the language model** (A4, D3, F4, F5: open questions about what
the documents say). No amount or date is ever produced by the model.

## Retrieval

Measured separately from the final answers, with [eval/retrieval_eval.py](eval/retrieval_eval.py):

```bash
python eval/retrieval_eval.py
```

**Test set:** [eval/retrieval_set.jsonl](eval/retrieval_set.jsonl) has **32 questions, each worded differently from the
document**, with the file and clause that decide it. For example, *"Does zero dep cover tyres?"* is decided by
`03_Addon_Covers_Wording.pdf, clause N2`, which never says "zero dep". The set covers every kind of source:
16 text PDF, 4 scan (OCR), 3 image, 1 audio, 4 spreadsheet, 2 Word, 2 Markdown/CSV.

**What is measured:** whether a chunk that names the deciding file *and* clause is in the top 1 or top 5:
- **A. Raw BM25:** every chunk, no filters.
- **B. Production search** (`Index.search`): metadata filter before ranking (status, authority, role), then authority weighting.
- **C. Model-context recall:** whether the deciding clause is in what `rag_context()` gives the model.

### Results (production search, after the change below)

| Source type | Questions | Recall@1 | Recall@5 |
|---|---|---|---|
| Text PDF | 16 | 50% | 94% |
| Scan (OCR) | 4 | 50% | **100%** |
| Image (photo, screenshot, scanned table) | 3 | 67% | **100%** |
| Audio (Whisper transcript) | 1 | 100% | 100% |
| Spreadsheet (incl. hidden sheet) | 4 | 50% | 75% |
| Word (issued SOP) | 2 | 100% | 100% |
| Markdown / CSV | 2 | 100% | 100% |
| **All** | **32** | **59% (19/32)** | **94% (30/32)** |

- **The metadata filter helps scans:** raw BM25 reaches 75% at 5 on scans, production search 100%. Without the
  filter, a draft or archived copy can outrank the circular in force.
- **Model-context recall is 81% (26/32).** The 6 misses are by design: the letter, field note, chat and recording
  are personal claim-file documents. They are never sent to the model; deterministic handlers read them after an
  access check.

### One retrieval change we measured: contextual chunk headers

**Problem found:** clause N2 says *"Tyres, tubes and batteries are not covered by this add-on"*. It never names the
add-on, so "Does zero dep cover tyres?" missed it. Engine Protect (P1) failed the same way. Other misses were
vocabulary gaps ("midnight" against "night-time loss", "in-person" against "physical survey").

**Change:** each chunk is indexed with its document title and the heading it sits under, for example *"Addon Covers
Wording · Nil Depreciation add-on (code ZD) · N2 Tyres…"*, plus a few vocabulary bridges (`app/index.py`).

| Production search | Before | After | Kept? |
|---|---|---|---|
| Recall@1 | 50% (16/32) | **59% (19/32)** | Yes |
| Recall@5 | 78% (25/32) | **94% (30/32)** | Yes |
| Text PDF recall@5 | 62% | **94%** | |
| Model-context recall | 75% | **81%** | |
| Scenario points | 107 | 107 (no regression) | |

The before and after runs are saved in [eval/retrieval_results_before_headers.txt](eval/retrieval_results_before_headers.txt)
and [eval/retrieval_results.txt](eval/retrieval_results.txt).

**Still missing at 5:**
- R01: the current wording's F1. Three wording versions share the same clause, so the version filter is applied after retrieval.
- R27: one large garage-register sheet. BM25 length normalisation penalises it; the garage handler reads the register directly.

**Linked-clause expansion** (endorsements that amend a section, definitions, cross-references) did not change
context recall on this set (81% with and without it). Its value showed on towing: the model kept missing endorsement
E-07. We moved towing to a deterministic rule that applies the endorsement register by status and effective date.

## Our own tests

All in `eval/`. Each answer key comes from the database or was read by a person from the documents, never from the
assistant's own output, so they also run on a changed `DATA_DIR`.

| Suite | What it checks | Result | Command |
|---|---|---|---|
| Own questions ([eval/questions_own.jsonl](eval/questions_own.jsonl)) | 30 reworded questions on **other** claims, garages, dates and roles: Hinglish, a correction in a bulletin, a circular in force on a past date, a withdrawn endorsement, injection, an unknown role | **30 / 30** | `python eval/make_own_set.py && python tools/local_run.py --questions eval/questions_own.jsonl --key eval/key_own.jsonl` |
| Payable calculator against records | `calc_payable` against the payable recorded on every approved or settled claim | **815 / 815** | `python eval/check_calculator.py` |
| Guardrails ([eval/test_guardrails.py](eval/test_guardrails.py)) | Masking by role, Aadhaar for every role, refusals, prompt injection in the question and in the data, planted text, unknown roles, off-topic gate, one model door, masked prompts | **17 / 17** | `python eval/test_guardrails.py` |
| Routing ([eval/test_routing.py](eval/test_routing.py)) | IDs in any format (`CL260004802`, spoken), "my claims", a missing claim number, honest fallback | **7 / 7** | `python eval/test_routing.py` |
| Conversation ([eval/test_conversation.py](eval/test_conversation.py)) | Personal greeting, follow-up questions when context is thin, "the second one", ambiguous "how much should I pay?", noise such as "la la" mid-conversation gets the fixed off-topic reply | **8 / 8** | `python eval/test_conversation.py` |
| Retrieval | See above | recall@5 94% | `python eval/retrieval_eval.py` |

## Improvements we measured

| What we changed | Points before | Points after | Kept? |
|---|---|---|---|
| Deterministic handlers for each kind of question, no model at all | 0 (kit starter) | **90** | Yes |
| Retrieval + LLM for open document questions (free models), guarded | 90 | 101 | Yes |
| Retry an empty or incomplete model reply; complete-JSON check | 101 | 103 | Yes |
| Towing as a rule (definition 1.14 + section 7.3 + endorsements by status/date) | 103 (own set 28/30) | 103 (own set 30/30) | Yes |
| Groq-first model chain; recording transcribed once (E5); add-on limit and SOP interval as rules (F2, E10) | 103 | **107** | Yes |
| Contextual chunk headers | 107 (recall@5 78%) | 107 (recall@5 94%) | Yes |

## Failures we found and fixed

| Failure | How we found it | Fix |
|---|---|---|
| Circular 33's scan: Tesseract read ₹75,000 as "275 000" even after de-noising | A question about a circular in force on a past date (own set) | Reviewed transcript keyed by file hash (`app/transcripts/`); a changed file falls back to OCR |
| `CL260004802` (no hyphens) fell through to document search | Testing the UI | IDs recognised in any typed or spoken format |
| The model quoted the manual's ₹50,000 Engine Protect cap over the wording, which has none | Live scorer run | Add-on limit rule following K2 → C4A; manual 2.1 precedence stated |
| The live service failed every model question | Live scorer run (91/110); `/health` now shows the cause | OpenRouter's free quota is per account and was shared by dev and prod. Groq added first in the chain |
| Container crashed at start (`httpx` missing) | Cloud Run logs | Listed in requirements; a fresh-venv start check before every deploy |

## Anything else we measured

- **Answer time:** median **1–3 ms** locally for deterministic answers (the 53-question run); a model question
  takes about 0.5–3 s on Groq.
- **Model calls per full run:** 4 (A4, D3, F4, F5), with answers cached by masked prompt.
- **Personal data sent to a model:** 0. Every prompt is masked and then leak-checked before sending
  (`llm.prepare`); claim-file and SIU documents are never in model context.
