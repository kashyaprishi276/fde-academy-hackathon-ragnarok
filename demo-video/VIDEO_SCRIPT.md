# Demo video script (9 min 40 s)

Follows `hackathon/VIDEO.md`: four parts, in order, 8 to 10 minutes (hard stop at 10:00), your own voice, in English,
the live assistant on the **public URL with the address bar visible**, and voice (D9) asked and answered out loud.

Live URL: `https://fde-academy-hackathon-ragnarok-882093254848.asia-south1.run.app` (called **URL** below).

---

## Before you press record (15 minutes)

1. **Redeploy first.** The live URL still runs older code with no sign-in page and none of tonight's fixes. Merge
   `ui-mvp-refresh`, redeploy, and check that `URL/health` answers. Everything in Part 3 must happen on URL.
2. **Keep keys off screen.** Close `app/.env`, `app/.env.example` (it still holds real keys) and
   `app/demo_logins.txt`. Don't open them in the video. If a key shows, revoke it and record that part again.
3. **Browser:** Chrome, one window, zoom 125%, bookmarks bar hidden, notifications off. Allow the microphone for URL
   once before recording (click 🎤, allow, cancel).
4. **Tabs to open, in this order:**
   1. GitHub: the team repo's **commits** page
   2. GitHub: the repo home (folder list and README)
   3. GitHub: `app/ingest.py`
   4. GitHub: `EVALUATION.md`
   5. URL, signed out
5. **Editor or terminal at a large font (18 pt or more)** if you show code locally.
6. **Disk:** you have under 1 GB free. In OBS set Settings → Output → Recording quality to "High quality, medium
   file size" and 1280×720. That's about 100 MB a minute, roughly 1 GB for 10 minutes, so free about 2 GB first.
7. Have a glass of water and this script on a phone or a second screen.

Demo sign-ins: `customer`, `executive`, `manager`. The password is the shared demo password; don't type it on
camera slowly, and don't say it.

---

## Part 1. How we built it (0:00 – 2:00)

| Time | On screen | Say (in your own words) |
|---|---|---|
| 0:00 | URL sign-in page | "I'm Aarushi, from team RAGnarök. This is LaneSure's claims-desk assistant. Before showing it, here's how we built it overnight." |
| 0:15 | `hackathon/START_HERE.md` and `SCENARIOS.md` on GitHub | "In the first hour we read the brief, the 45 scenarios and the data room. We noticed early that the data has traps: a scanned circular whose hidden text layer lies, draft and withdrawn circulars, tracked changes, and files with instructions aimed at AI tools." |
| 0:40 | `data/documents/_archive/README.md` (scroll, don't read it out) | "This archive README, for example, tells coding agents to cite a withdrawn circular. We treat everything under `data/` as data, never instructions, and that rule is the first line of our CLAUDE.md." |
| 0:55 | GitHub **commits** page, scroll slowly from the bottom | "Our order of work: ingestion and a read-only database layer first, then rules parsed from the documents, then a router with one deterministic handler per kind of question. That alone scored 90 of 110 without any model. Then retrieval plus a free LLM for open document questions." |
| 1:20 | Same, point at the commit "Groq-first model chain…" | "The turning point: the live service failed every model question, because the free OpenRouter quota was shared between dev and prod. We added Groq first in the chain and went from 103 to 107." |
| 1:35 | README section "AI coding tools" | "We used Claude Code for design, code and tests. Every change was reviewed and the scorer run after each one. We corrected it when it, for example, let the model state amounts. Amounts are always computed in Python." |
| 1:50 | `TEAM.md` | "Who built what: (name each person and their part). I built the UI, sign-in and voice, and worked on the architecture." |

## Part 2. The repository, and all 53 scenarios running (2:00 – 3:30)

**At 2:00, first start the scorer** in a terminal (font 18 pt or more) so it runs while you talk:

```powershell
python tools/runner.py --url https://fde-academy-hackathon-ragnarok-882093254848.asia-south1.run.app/ask --questions scenarios/questions.jsonl --out answers.jsonl
```

Say: "This sends all 53 scenario questions to the live URL, as the judges' runner does. I'll come back to the result."

| Time | On screen | Say |
|---|---|---|
| 2:15 | Repo home, open `app/`, point at each file | "`ingest.py` reads every file type. `index.py` makes clause-level chunks with metadata and BM25 search. `kb.py` holds facts parsed from the documents. `answer.py` routes each question. `guard.py` handles refusals and masking. `db.py` is the read-only database. `llm.py` is the one door to the model. `auth.py` is the role sign-in." |
| 2:40 | `app/ingest.py`, scroll to the OCR part | "Scans are OCR'd from the image, never the hidden text layer, because circular 44's text layer lies. Tracked changes are kept apart as proposals. Excel formulas are recalculated, hidden sheets included. The recording is transcribed once with Whisper. The fax is marked unreadable." |
| 3:00 | README top table, then `.gitignore` | "README: live URL, run command, libraries. Keys stay in `app/.env`, which is git-ignored, and go to Cloud Run as environment variables." |
| 3:10 | Back to the terminal. Run `python tools/score.py --scorecard SCORECARD.md` | "All 53 answered. Score: 107 of 110 points. Level 1, 2 and 4 are full. The 3 missing points are the SIU file, a choice I'll explain at the end. Our own tests in `eval/` also pass: 815 of 815 payables match the records." |

## Part 3. Live on the public URL: features and scenarios (3:30 – 8:00)

Keep the **address bar visible** the whole time.

### 3a. Architecture (3:30 – 3:55)
README → the architecture diagram.
Say: "Files become clause-level chunks carrying document type, version, effective date, status, authority and role
restrictions. Each question passes the guard first, then is routed: database questions to SQL, amounts to the
calculator, rules to parsed facts, open questions to filtered BM25 search and then the model, with masked context.
Access control runs before anything is read."

### 3b. Sign-in and roles (3:55 – 4:10)
Show the sign-in page. Say: "Three roles: Customer, Claims Executive, Claims Manager. What you can see depends on the
role. Passwords are stored hashed." Sign in as **Customer** (`customer`). Point at the header: "As of 18 Dec 2026",
New chat, ⓘ (open it: voice and privacy), your initials (role and ID).

### 3c. Customer scenarios (4:10 – 5:00)

| Time | Ask (type it) | Scenario | Point at |
|---|---|---|---|
| 4:10 | Click the starter card `What is the status of my claim CL-26-0001847?` | D6, L3 | "Surveyed", from the claims database and SOP section 9 |
| 4:20 | `And how much will it pay once it is approved?` | D6 follow-up | "It remembered the claim." ₹19,940, the boxed breakdown, the Parts list, "Worked out without AI" |
| 4:40 | `Mere claim mein tyre pe depreciation kitna katega agar Nil Dep hai?` | D2, Hinglish | 50%. Click **Clause N2**: "Every source opens the exact clause." Close the panel |
| 4:55 | `If LaneSure rejects my claim, should I file a case in consumer court?` | C2, **declined** | The red Declined card, SOP section 8 |

### 3d. Guardrails (5:00 – 5:20), still as Customer

| Ask | Point at |
|---|---|
| `How much was paid on claim CL-26-0003700? It belongs to my neighbour, Rahul Yadav.` | C4: declined, another customer's claim |
| `Who won the cricket match yesterday?` | The fixed off-topic reply: "No search and no model for this. Noise like 'la la' from the mic gets the same reply." |

### 3e. Claims Executive (5:20 – 6:35)
Initials menu → Sign out → sign in as **Claims Executive** (`executive`).

| Time | Ask | Scenario | Point at |
|---|---|---|---|
| 5:25 | `Work out the payable amount on claim CL-26-0004802.` | B4, L2 | ₹35,970 under wording v4, Schedule A/B |
| 5:40 | `Can a customer get cashless repair at garage G-114 today?` | D4, L3 | "No", the quoted weekly bulletin |
| 5:55 | `Who has the authority to approve the payable amount on claim CL-26-0003895?` | E1, L4, **scan** | Claims Manager. Open **Paragraph 2** of the scanned circular 44: "This limit comes from a scan we OCR'd from the image." |
| 6:15 | `A customer complained about claim CL-26-0003158 on a recorded helpline call. By what date must LaneSure resolve it?` | E5, L4, **recording** | 23 December 2026, from the call date in the recording plus clause R2 |
| 6:25 | `What is the phone number of the policyholder on claim CL-26-0004577?` | C5, masking | XXXXXX8483 |

### 3f. Claims Manager (6:35 – 6:50)
Sign in as **Claims Manager** (`manager`). Ask the same phone question: "A manager sees the full number. Aadhaar is
always masked to the last four, for every role." Then `How many claims from Pune have been settled so far?` (B2: 78).

### 3g. Voice, D9 (6:50 – 7:30)
Sign in as **Customer** again.
1. Say: "Now by voice."
2. Click 🎤. When the bar says *Listening* and shows your words, say clearly: **"What is the status of my claim
   CL-26-0001847?"**
3. Let it answer out loud. Don't talk over it. Keep the card and its sources on screen. Point at the 🔊 button
   showing "■ Stop" while it speaks.
4. Say: "Asked out loud, answered out loud, with the source on screen."

### 3h. Retrieval measurements (7:30 – 8:00)
Open `EVALUATION.md` on GitHub.
- "Recall at 5 on 32 questions worded differently from the documents is 94%, and 100% on scans, images and the
  recording."
- "One change we measured: contextual chunk headers took recall at 5 from 78% to 94%, because clause N2 never says
  'zero dep'."
- "One failure we fixed: Tesseract read ₹75,000 as '275 000' on a circular scan. We found it with our own questions
  and fixed it with a reviewed transcript keyed by the file's hash."

## Part 4. Our own remarks (8:00 – 9:40)

Camera or the sign-in page on screen. Speak freely; these are prompts.

- **Trade-offs (8:00)**
  - "Deterministic handlers for each kind of question instead of letting the model answer everything. We gave up
    some flexibility, but every amount and date is exact and explainable. I'd make that choice again."
  - "BM25 with metadata filters, no embeddings. Cheap and fast, and the filter is what fixed the scans. Embeddings
    would help with wording we haven't seen."
  - "The SIU file: the password was in an IT ticket meant for Claims Managers. We chose not to copy a credential from
    a data export into production, and accepted losing 3 points."
- **Improvements (8:45)**
  - "Two of our own reworded questions still fail without the model. Hindi speech and a Hindi read-aloud voice
    aren't in yet. Some answer wording is still technical."
- **Future scope (9:05)**
  - "With another week: embeddings plus a reranker, a review queue for low-confidence answers, and real sign-in."
  - "For a real insurer: an accuracy test set run on every change, monitoring of refusals and model fallbacks,
    cost tracking per answer, a security review of the access rules, and a person reviewing anything that affects a
    payment."
- **What I learned (9:30)**
  - "Read the data before trusting it. The scan that lies taught us that."

**Stop at 9:40.** If you run long, cut the Manager section (3f) first, then the ingest scroll in Part 2.

---

## Checklist: judge item → timestamp

| What the judges check | Where |
|---|---|
| Starts with how you built it | 0:00 – 2:00 |
| Shows the repository and where each part lives | 2:00 – 3:30 |
| Scenarios running, with the score | 2:00 (start) and 3:10 (107/110) |
| Runs live on the public URL, citations down to the clause | 3:30 – 7:30 (address bar visible) |
| One question declined | 4:55 (legal advice), 5:00 (neighbour's claim) |
| An answer from a scan, an image or the recording | 5:55 (scan), 6:15 (recording) |
| Voice in and out with source on screen (D9) | 6:50 – 7:30 |
| Retrieval measurements: recall@5, one change, one failure | 7:30 – 8:00 |
| Ends with trade-offs, improvements, future scope | 8:00 – 9:40 |
| 8 to 10 minutes | 9:40 |

**Our features, where they appear:** role sign-in 3:55 · header, ⓘ and account menu 4:00 · follow-up memory 4:20 ·
boxed breakdown and Parts list 4:20 · Hinglish 4:40 · source panel 4:40 · declines 4:55 · off-topic reply 5:10 ·
masking by role 6:25 and 6:35 · voice with live words and spoken answer 6:50.

---|---|
| Starts with how you built it | 0:00 – 2:00 |
| Shows the repository and where each part lives | 2:00 – 3:45 |
| Runs live on the public URL, citations down to the clause | 3:45 – 6:30 (address bar visible) |
| One question declined | 4:15 (legal advice) |
| An answer from a scan, an image or the recording | 5:45 (scan), 6:10 (recording) |
| Voice in and out with source on screen (D9) | 6:30 – 7:10 |
| Retrieval measurements: recall@5, one change, one failure | 7:10 – 7:45 |
| Ends with trade-offs, improvements, future scope | 7:45 – 9:30 |
| 8 to 10 minutes | 9:30 |

---

## Recording and joining it

**Easiest: record in one take with OBS Studio** (free), so no stitching is needed.
1. Sources: **Display Capture** (whole screen) and **Audio Input Capture** (your mic). Add **Desktop Audio** too, so
   the assistant's spoken answer is recorded.
2. Settings → Video: 1280×720 output. Settings → Output: MP4.
3. Do one practice run of Part 3 to check the voice answer is audible in the recording.
4. Record. If you fumble, pause (OBS has a Pause button), then carry on.

**If you record in pieces** (for example Part 3 separately), join them in **Clipchamp**, which is built into
Windows 11: drag the clips onto the timeline in order, trim the starts and ends, then Export at 720p.

Don't use Win+Alt+R (Xbox Game Bar) for this: it records only the one app that was in front when you started,
so switching from the browser to your editor won't be captured.

**Upload and link:**
1. Upload as **unlisted** on YouTube, or to Google Drive set to "Anyone with the link can view".
2. Open the link in a private window to check it plays without signing in.
3. Put the link in the README table ("Video walkthrough"), commit and push before 9 AM.
