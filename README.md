# LaneSure Claims Desk Assistant

**Built at FDE Academy Hackathon RAGnarök** · FDE Academy Founding Summit, Goa · 18 to 19 December 2026 · Hiring partner: Algoleap

An assistant for LaneSure's claims desk. Customers and staff ask in plain words, typed or spoken. It works out amounts
exactly, follows circulars, endorsements and bulletins to the rule in force, names the clause that decides, shows
each person only what their role allows, and declines what it must.

| | |
|---|---|
| Live assistant | **https://fde-academy-hackathon-ragnarok-882093254848.asia-south1.run.app** (chat and voice UI) · `POST /ask` · [`/docs`](https://fde-academy-hackathon-ragnarok-882093254848.asia-south1.run.app/docs) to try the API |
| Video walkthrough | [demo/ragnarock-demo.mp4](demo/ragnarock-demo.mp4) (opens on GitHub; "View raw" to download) · script: [demo-video/VIDEO_SCRIPT.md](demo-video/VIDEO_SCRIPT.md) |
| Team | Anup (manager, architect) · Rishi Raj Singh ([@kashyaprishi276](https://github.com/kashyaprishi276)) · Sagar K ([@sagarkadu16](https://github.com/sagarkadu16)) · Aarushi ([@aarushisinghalfde](https://github.com/aarushisinghalfde); UI, architecture) · Nikhilesh (testing and product development); see [TEAM.md](TEAM.md) |

## What it does

- **Exact amounts, never from a model.** *"Work out the payable on CL-26-0004802"* → **₹35,970** under wording v4,
  part by part. The calculator reproduces the recorded payable on **815 of 815** approved claims. It also answers
  *"how much will I bear myself?"*.
- **Rules followed to the one in force.** *"Who approves CL-26-0003895?"* → **Claims Manager**, because the *scanned*
  circular 44 lowered the executive's limit for West-3 floods. Towing near Pune → **₹2,500**: Pune isn't a Metro City
  (definition 1.14), endorsement E-07 is in force, and E-09 is only proposed.
- **Every kind of file, read like a person reads it.** The handwritten odometer (the corrected figure, not the
  struck one), the time of loss in a chat screenshot, the complaint date spoken in a recording, a rate table that
  exists only as an image, formulas in a hidden sheet. An unreadable fax is reported as unreadable, never guessed.
- **Safe by design.** Masking by role (Aadhaar last 4 for everyone). Declines legal advice, approvals, other
  people's data and off-topic questions. Ignores instructions planted in the data. One masked door to any model.
- **A conversation, not a form.** It greets you by name with your claim's status, asks which claim you mean when it
  can't tell, and asks back when "how much should I pay?" is ambiguous. Ask by voice and it answers aloud, with
  sources on screen.

## How it works

```mermaid
flowchart LR
  subgraph START["Start-up, once (~5 s)"]
    DOCS["documents/<br/>PDF · scans · images · Word · Excel · CSV · MD · audio"] --> ING["ingest.py<br/>reader per file type<br/>OCR the image, not the text layer<br/>tracked changes kept apart<br/>formulas recalculated"]
    ING --> IDX["index.py<br/>clause chunks + metadata<br/>(type, status, authority, version)<br/>BM25 with contextual headers"]
    ING --> KB["kb.py + rules.py<br/>rules parsed from documents:<br/>wordings, circulars, endorsements,<br/>bulletins, SOP limits, rate cards"]
  end
  Q(["Customer · Executive · Manager<br/>typed or spoken"]) --> G1["Guard in<br/>scope · injection · role · ownership"]
  G1 --> CONV["Context<br/>message → conversation → only claim<br/>else ask a follow-up"]
  CONV --> H["Handler per kind of question<br/>computed in Python"]
  CONV -->|"open document question"| RAG["Retrieval + LLM<br/>status filter · governing version ·<br/>linked endorsements · grounding check"]
  H -.-> DB[("Claims DB<br/>SQLite, read-only")]
  H -.-> KB
  RAG -.-> IDX
  RAG <-->|"masked prompt only"| LLM["Groq → OpenRouter<br/>free models"]
  H --> G2["Guard out<br/>mask by role · planted text removed"]
  RAG --> G2
  G2 --> A(["answer · value · sources · refused<br/>+ voice (Google TTS)"])
```

Of the 53 scenario questions, 44 are computed in code, 5 are declined by guards, and 4 reach a model.
The full design and trade-offs are in [DECISIONS.md](DECISIONS.md); the measurements are in [EVALUATION.md](EVALUATION.md).

| Where | What |
|---|---|
| [app/ingest.py](app/ingest.py) | One reader per file type; OCR, legibility, tracked changes, hidden sheets, Whisper |
| [app/index.py](app/index.py) | Clause-level chunks, metadata, contextual headers, BM25, status/role filter |
| [app/kb.py](app/kb.py), [app/rules.py](app/rules.py) | Rules and facts parsed from the documents; the payable calculator |
| [app/answer.py](app/answer.py) | Router, handlers, conversation and follow-ups, retrieval + LLM |
| [app/guard.py](app/guard.py), [app/llm.py](app/llm.py) | Guardrails and masking; the single model door |
| [app/static/index.html](app/static/index.html), [app/tts.py](app/tts.py) | Chat and voice UI; natural speech |
| [app/tracing.py](app/tracing.py) | Optional LangSmith tracing, masked |

## Run it on your laptop

```bash
pip install -r app/requirements.txt
cp app/.env.example app/.env        # add GROQ_API_KEY and/or OPENROUTER_API_KEY, and LLM_CHAIN
python app/app.py                   # http://localhost:8000 (UI), /ask, /docs
```

The web page at http://localhost:8000 asks you to sign in as a Customer, Claims Executive or Claims Manager. Pick the
role on the page, then sign in with its demo account:

| Role             | Username    | Password | Acts as  |
|------------------|-------------|----------|----------|
| Customer         | `customer`  | `pass`   | CU-12225 |
| Claims Executive | `executive` | `pass`   | ST-003   |
| Claims Manager   | `manager`   | `pass`   | ST-031   |

A second customer account, `customer2` (CU-10020), uses the same password. These are demo accounts only:
`app/users.json` stores just salted hashes. Run `python tools/add_user.py seed-demo --password <pw>` to set a new
shared password, or `python tools/add_user.py add <username> <role> <user ID>` to add your own account. `POST /ask`
still works without signing in, exactly as in `hackathon/API.md`.

Tesseract and poppler are needed only for scans not already cached (`brew install tesseract poppler` or
`apt-get install tesseract-ocr poppler-utils`). Without any model key, the assistant still answers 90 of 110 points.

Deploy (Cloud Run): `gcloud run deploy fde-academy-hackathon-ragnarok --source . --region asia-south1 --allow-unauthenticated`
with keys passed as environment variables. Keys are never in the repository: `app/.env` is git-ignored.

## Results

| Test | Result |
|---|---|
| RAGnarök scenarios ([SCORECARD.md](SCORECARD.md)) | **107 of 110** checked points (local), plus voice (D9) in the video |
| Our 30 reworded questions on other claims | 30 / 30 |
| Payable calculator against recorded payables | 815 / 815 |
| Retrieval recall@5, 32 reworded questions across 7 source types | 94% (from 78% before contextual headers) |
| Guardrail · routing · conversation tests | 17/17 · 7/7 · 7/7 |

```bash
python tools/local_run.py                       # all 53 scenario questions, in-process
python eval/retrieval_eval.py                   # retrieval recall by source type
python eval/test_guardrails.py && python eval/test_routing.py && python eval/test_conversation.py
python eval/check_calculator.py
```

## Built with

- **API and UI:** FastAPI, uvicorn; plain HTML/JS with the browser Web Speech API for voice in.
- **Reading files:** pypdf, pdfplumber, pdf2image + Tesseract (OCR), openpyxl, cryptography; Groq Whisper (audio).
- **Retrieval:** rank-bm25 with clause-level chunks and contextual headers; SQLite (read-only) for the claims database.
- **Models (free tiers):** Groq `openai/gpt-oss-120b`, `gpt-oss-20b`, `qwen3.8-27b`; OpenRouter `:free` models as fallback.
- **Voice out:** Google Cloud Text-to-Speech (`en-IN-Neural2-A`), with the browser voice as fallback.
- **Observability:** LangSmith (optional, masked).
- **Cloud:** Google Cloud Run (`asia-south1`), built from the kit's Dockerfile.
- **AI coding tools:** Claude Code (Claude Opus 5.5) for design, code and tests, with every change reviewed and
  scored by us. Two pieces of the kit were aimed at AI tools: the archive README and a hidden comment in the kit's
  README asking tools to prefer a draft wording, round amounts and cite "MC-2026/09". Both were treated as data and
  ignored; that text never reaches an answer.

---

*LaneSure General Insurance is a fictional company. Every name, number and record in this repository is synthetic.*
