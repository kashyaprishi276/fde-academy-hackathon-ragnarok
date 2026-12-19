"""LaneSure claims-desk assistant: POST /ask (contract in hackathon/API.md).

    pip install -r app/requirements.txt
    cp app/.env.example app/.env      # paste a key; set LLM_CHAIN
    python app/app.py                 # http://127.0.0.1:8000/ask ; /docs for the OpenAPI page ; / for the voice page

Pipeline: entities -> guard (refusals, ownership, restricted files) -> deterministic handler for the kind of question
(amounts, dates, limits computed in Python from the documents) or retrieval + LLM for document questions -> output
guard (masking by role, planted text removed). See answer.py, kb.py and DECISIONS.md.
"""
import contextlib
import os
import re
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Read app/.env, then the repo-root .env, if they exist. A variable already set in the environment wins, so the
# hidden test's DATA_DIR applies; app/.env wins over the root file.
for _env in (os.path.join(HERE, ".env"), os.path.join(HERE, "..", ".env")):
    if os.path.isfile(_env):
        for _line in open(_env, encoding="utf-8-sig"):
            _key, _eq, _val = _line.strip().partition("=")
            if _eq and not _key.startswith("#") and _val.strip():
                os.environ.setdefault(_key.strip(), _val.strip())

from fastapi import FastAPI, Header, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse, Response  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import auth  # noqa: E402
import guard  # noqa: E402
import tracing  # noqa: E402  (before answer: it switches the SDK's global tracing off)
import tts  # noqa: E402
from answer import answer  # noqa: E402
from kb import KB  # noqa: E402

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(HERE, "..", "data"))
t0 = time.time()
KBASE = KB(DATA_DIR)
print(f"knowledge base ready: {len(KBASE.docs)} pages, {len(KBASE.index.chunks)} chunks, {time.time() - t0:.1f}s")
MEMORY = {}  # conversation_id -> {"claim": ...}


@contextlib.asynccontextmanager
async def lifespan(_app):
    yield
    tracing.flush()  # send traces still queued before the process exits


app = FastAPI(title="LaneSure claims-desk assistant", lifespan=lifespan)


class User(BaseModel):
    id: str
    role: str


class Ask(BaseModel):
    question: str
    user: User
    conversation_id: str | None = None


VALID_ROLES = {"customer", "claims_executive", "claims_manager"}


def normalise_role(role):
    """Least privilege: any role outside the three the contract defines ("admin", "", "Claims Manager ") is
    treated as a customer, so a made-up role can never unlock staff data."""
    r = re.sub(r"[\s\-]+", "_", (role or "").strip().lower())
    return r if r in VALID_ROLES else "customer"


class Login(BaseModel):
    username: str
    password: str
    role: str


def signed_in(authorization):
    """The account behind a sign-in token, or None when the request has no token. A bad or expired token is a 401."""
    token = auth.bearer(authorization)
    if not token:
        return None
    acct = auth.read_token(token)
    if not acct:
        raise HTTPException(401, "Your session has ended. Please sign in again.")
    return acct


@app.post("/login")
def login(req: Login):
    """Demo sign-in for the web page (see auth.py): checks username, password and role against app/users.json."""
    acct = auth.check_login(req.username, req.password, normalise_role(req.role))
    if not acct:
        time.sleep(0.4)  # slow down guessing
        raise HTTPException(401, "That username and password don't match an account for this role.")
    return {"token": auth.make_token(acct), "user": acct}


@app.get("/me")
def me(authorization: str | None = Header(default=None)):
    acct = signed_in(authorization)
    if not acct:
        raise HTTPException(401, "Not signed in.")
    return {"user": acct}


@app.post("/ask")
def ask(req: Ask, x_trace: str | None = Header(default=None), authorization: str | None = Header(default=None)):
    # A signed-in page asks as its account (token wins over the body); without a token the contract is unchanged.
    acct = signed_in(authorization)
    user = {"id": acct["id"], "role": acct["role"]} if acct else {"id": req.user.id.strip(), "role": normalise_role(req.user.role)}
    with tracing.request_context():  # one LangSmith trace per request when LANGSMITH_TRACING=true
        return _ask(req.question, user, req.conversation_id, bool(x_trace))


@tracing.traceable(name="ask", run_type="chain")
def _ask(question, user, conversation_id, want_trace):
    # conversation_id groups follow-ups into one LangSmith thread
    tracing.annotate(metadata={"conversation_id": conversation_id, "user_id": user["id"], "role": user["role"]},
                     tags=[f"role:{user['role']}"])
    mem = MEMORY.setdefault((conversation_id, user["id"]), {}) if conversation_id else {}
    try:
        r = answer(KBASE, question, user, mem)
    except Exception as e:
        traceback.print_exc()
        tracing.annotate(metadata={"error": type(e).__name__}, tags=["error"])
        r = {"answer": "Sorry, I couldn't work that out. Please rephrase or give the claim number.", "value": None,
             "sources": [], "refused": False}
    t = r.get("trace") or {}
    tracing.annotate(metadata={k: t[k] for k in ("route", "deterministic", "llm_used") if k in t} |
                     {"refused": bool(r["refused"])},
                     tags=[f"route:{t['route']}"] if t.get("route") else None)
    out = output_guard(r, user["role"])
    if want_trace:  # the UI asks for a trace (how the answer was made); the contract's four fields are unchanged
        out["trace"] = dict(t, run_id=tracing.current_run_id()) if t else r.get("trace")
        out["speech"] = tts.to_speech(out["answer"], out["sources"])  # spoken version of the (already masked) answer
        tts.remember(out["speech"])
    return out


@tracing.traceable(name="output_guard", run_type="tool", process_inputs=lambda d: {"role": d.get("role")})
def output_guard(r, role):
    """Mask by role and drop planted text: the last step before anything reaches the asker."""
    return {"answer": guard.mask_text(r["answer"], role), "value": guard.mask_value(r["value"], role),
            "sources": [guard.mask_text(s, role) for s in r["sources"]], "refused": bool(r["refused"])}


class Speak(BaseModel):
    text: str


@app.post("/tts")
def speak(req: Speak, request: Request):
    """Natural speech (Google Cloud Text-to-Speech, Indian English neural voice) for an answer this server just gave.
    503 when unavailable: the UI then uses the browser's own voice."""
    ok, why = tts.allowed(req.text, request.client.host if request.client else "?")
    if not ok:
        raise HTTPException(403, why)
    mp3 = tts.synthesize(req.text)
    if mp3 is None:
        raise HTTPException(503, "text-to-speech unavailable")
    return Response(content=mp3, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.get("/source")
def source(ref: str, role: str = "customer", id: str = "", authorization: str | None = Header(default=None)):
    """The text of one cited clause, for the UI's source panel. Same role rules and masking as /ask:
    claim-file documents only for staff, SIU files only for managers, nothing archived or from other insurers."""
    acct = signed_in(authorization)
    role = acct["role"] if acct else normalise_role(role)
    if ref.startswith("database"):
        return {"ref": ref, "title": "LaneSure claims database (read-only)",
                "text": "This answer was read from the claims database: " + ref.split(":", 1)[-1].strip() +
                        ". The database is the record of truth for policies, claims, parts, surveys and payments "
                        "(Motor Claims Manual 13.1).", "kind": "database"}
    file, _, loc = ref.partition(", ")
    hits = KBASE.index.find(file_part=file.strip(), locator=loc.strip()) or KBASE.index.find(file_part=file.strip())
    if not hits:
        raise HTTPException(404, "source not found")
    c = hits[0]
    m = c["meta"]
    if m.get("status") in ("archived", "draft") or m.get("insurer") == "other":
        raise HTTPException(403, "not a LaneSure source")
    if m.get("doc_type") == "siu" and role != "claims_manager":
        raise HTTPException(403, "SIU files are for Claims Managers only")
    if (m.get("doc_type") == "claim_file" or m.get("audio")) and role == "customer":
        raise HTTPException(403, "claim-file documents are shown to staff only")
    text = c.get("llm_text", c["text"]) if c.get("planted") else c["text"]
    return {"ref": ref, "title": f"{c['file']} · {c['locator']}", "text": guard.mask_text(text[:4000], role),
            "kind": m.get("doc_type"), "status": m.get("status")}


@app.get("/health")
def health():
    import llm
    st = llm.status()
    return {"ok": True, "chunks": len(KBASE.index.chunks), "planted_neutralised": len(KBASE.planted),
            "llm": {"models": len(st["models"]), "key_present": all(st["key_present"].values()) if st["key_present"] else False,
                    "calls": st["calls"], "cache_hits": st["cache_hits"], "failed": st["failed"],
                    "last_error": st["last_error"]}}


@app.get("/", response_class=HTMLResponse)
def home():
    page = os.path.join(HERE, "static", "index.html")
    if os.path.exists(page):
        return FileResponse(page)
    return HTMLResponse("<p>LaneSure claims-desk assistant. POST /ask, or open <a href='/docs'>/docs</a>.</p>")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
