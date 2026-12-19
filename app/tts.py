"""Natural speech for answers: Google Cloud Text-to-Speech (neural Indian voices) from the Cloud Run service.

* No key: on Cloud Run the service's own identity gets a short-lived token from the metadata server.
  Locally (no metadata server) synthesis is unavailable and the UI falls back to the browser's voice.
* The voice reads a spoken version of the answer, made in code: bracketed clause references and file names are
  dropped (the sources stay on screen), amounts are said in rupees, IDs are shortened.
* Abuse-safe: /tts speaks only text this server produced for a recent /ask reply, with a length cap and a
  per-client rate limit, so the free quota cannot be spent by others. Audio is cached by text.
"""
import base64
import collections
import hashlib
import os
import re
import threading
import time

VOICE = os.environ.get("TTS_VOICE", "en-IN-Neural2-A")
MAX_CHARS = 600
_lock = threading.Lock()
_recent = collections.OrderedDict()   # sha -> None : speech this server produced
_audio = collections.OrderedDict()    # sha -> mp3 bytes
_token = {"value": None, "exp": 0.0}
_hits = collections.defaultdict(collections.deque)  # client -> request times

MONTHS = "January February March April May June July August September October November December".split()


def _sha(text):
    return hashlib.sha256((VOICE + "|" + text).encode()).hexdigest()


def spoken_source(ref):
    """'16_Motor_Claims_Manual_2026.pdf, section 7.3' -> 'Motor Claims Manual 2026, section 7.3'.
    None for anything that should not be read out (claim files, IDs, masked values)."""
    m = re.match(r"\s*(?:\d+[_ -])?([^,]+?)\.(?:pdf|docx|xlsx|md|csv|png|jpg|wav)\b,?\s*(.*)$", ref or "")
    if not m or re.search(r"CL-\d|LS-PC|X{4}|@|\d{6,}", ref):
        return None
    name = re.sub(r"[_]+", " ", m.group(1)).strip()
    rest = re.sub(r"\s+", " ", m.group(2)).strip(" ,")
    return name + (", " + rest if rest else "")


def to_speech(answer, sources=None):
    """The answer as a person would say it, ending with its main source when one can be read out."""
    body = _speech_body(answer)
    src = next((x for x in (spoken_source(r) for r in (sources or [])) if x), None)
    if src:
        tail = f" Source: {src}."
        if len(body) + len(tail) <= MAX_CHARS:
            body += tail
    return body


def _speech_body(answer):
    t = answer or ""
    t = re.sub(r"\s*\([^()]*\b(manual|clause|section|annexure|sop|schedule|definition|endorsement|R\d|A1/A2|"
               r"approved)\b[^()]*\)", "", t, flags=re.I)
    def doc(m):  # a file name is not spoken: a dated bulletin becomes "of 16 November 2026", anything else "the document"
        d = re.search(r"(\d{4})-(\d{2})-(\d{2})", m.group(0))
        return f"of {int(d.group(3))} {MONTHS[int(d.group(2)) - 1]} {d.group(1)}" if d else "the document"
    t = re.sub(r"\b[\w\-]+\.(pdf|docx|xlsx|md|csv|png|jpg|wav)\b(, (item|page|sheet|section|clause) [\w.\-]+)?", doc, t)
    t = re.sub(r"\bLS/CL/(\d{4})/(\d+)\b", r"\2 of \1", t)
    t = re.sub(r"\bCL-\d{2}-\d{3}(\d{4})\b", r"claim ending \1", t)
    t = re.sub(r"\bLS-PC-\d{2}-\d{2}(\d{4})\b", r"policy ending \1", t)
    t = re.sub(r"\bX{4,}[ X]*(\d{4})\b", r"ending \1", t)
    t = re.sub(r"\b(?:garage )?G-(\d{3})\b", r"garage G \1", t, flags=re.I)
    t = re.sub(r"(\d{4})-(\d{2})-(\d{2})", lambda m: f"{int(m.group(3))} {MONTHS[int(m.group(2)) - 1]} {m.group(1)}", t)
    t = re.sub(r"₹\s?(\d[\d,]*\d|\d)", r"\1 rupees", t)
    t = re.sub(r"\s*[+−-]\s*(?:compulsory |voluntary )?[\w ]{0,25}? 0 rupees", "", t)  # "+ consumables 0 rupees"
    t = t.replace(" + ", " plus ").replace(" − ", " minus ").replace(" = ", " equals ").replace("×", "times")
    t = t.replace("≤", "up to").replace("–", "-").replace("SOP's", "S O P's")
    t = re.sub(r"\b(claim|policy|garage) \1\b", r"\1", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)
    sentences = re.split(r"(?<=[.!?])\s+", t)
    out = ""
    for s in sentences:  # a few sentences, not a lecture: the full answer is on screen
        if len(out) + len(s) > 420 and out:
            break
        out += (" " if out else "") + s
    return out[:MAX_CHARS]


def remember(speech):
    with _lock:
        _recent[_sha(speech)] = None
        while len(_recent) > 1000:
            _recent.popitem(last=False)


def allowed(text, client):
    """Only text this server produced, and at most 20 requests a minute per client."""
    if not text or len(text) > MAX_CHARS:
        return False, "text not allowed"
    now = time.time()
    with _lock:
        q = _hits[client]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= 20:
            return False, "too many requests"
        q.append(now)
        if _sha(text) not in _recent:
            return False, "only the assistant's own answers can be spoken"
    return True, ""


def _access_token():
    import httpx  # imported on use: a missing optional package must never stop the service from starting
    if _token["value"] and time.time() < _token["exp"] - 60:
        return _token["value"]
    r = httpx.get("http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token",
                  headers={"Metadata-Flavor": "Google"}, timeout=3)
    r.raise_for_status()
    j = r.json()
    _token.update(value=j["access_token"], exp=time.time() + int(j.get("expires_in", 300)))
    return _token["value"]


def synthesize(text):
    """MP3 bytes, or None when text-to-speech is unavailable (e.g. outside Google Cloud)."""
    key = _sha(text)
    with _lock:
        if key in _audio:
            _audio.move_to_end(key)
            return _audio[key]
    try:
        import httpx
        token = _access_token()
        body = {"input": {"text": text}, "voice": {"languageCode": VOICE[:5], "name": VOICE},
                "audioConfig": {"audioEncoding": "MP3", "speakingRate": 1.0, "pitch": 0.0}}
        r = httpx.post("https://texttospeech.googleapis.com/v1/text:synthesize", json=body,
                       headers={"Authorization": f"Bearer {token}"}, timeout=15)
        if r.status_code != 200:
            print(f"tts: {r.status_code} {r.text[:200]}")
            return None
        mp3 = base64.b64decode(r.json()["audioContent"])
    except Exception as e:
        print(f"tts unavailable: {type(e).__name__}")
        return None
    with _lock:
        _audio[key] = mp3
        while len(_audio) > 200:
            _audio.popitem(last=False)
    return mp3
