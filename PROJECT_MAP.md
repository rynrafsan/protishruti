# Project map

Written on 25 December 2026, at the start of the congress build. Baseline commit: tag `before-congress-build`.

## Pages and routes (before this build)

| Route | What it is |
|---|---|
| `GET /` | The website, one file: `frontend/index.html` |
| `GET /docs`, `/docs/export.md`, `/docs/avatar/{id}` | Live pitch deck and technical docs (`app/docsite/`) |
| `GET /docs/admin`, `/api/docs/admin/*` | Admin panel. The page is only a sign-in shell; every admin API call checks `auth.require` |
| `GET /api/docs`, `/api/redoc` | API reference |
| `GET /health`, `/api/public-config` | Server state, features, hash-chain check |
| `GET /api/legal` | Fee caps and legal sources (calculator, Android) |
| `POST /api/ask`, `GET /api/ask/topics` | Rights questions |
| `POST /api/transcribe` | Voice to text |
| `POST /api/check` | The check: promise + documents + payslips → flags → record |
| `GET /api/records/{id}` | Printable record |
| `GET/POST /whatsapp/webhook` | WhatsApp Cloud API |

## Routes added by the congress build

| Route | What it is |
|---|---|
| `GET /complaint/demo`, `POST /api/complaint` | Sample complaint; a draft from a record and the form |
| `GET /api/complaint/{token}` | Printable page of a draft made in WhatsApp; in memory, for an hour |
| `GET /api/deadline`, `/api/deadline.ics` | Section 41 dates, calendar file |
| `GET /api/law/{section}` | One section of the Act, word for word |
| `GET /status`, `/api/official-status` | Public status of the daily check |
| `GET/POST /api/questions`, `POST /api/questions/preview` | Questions for everyone |
| `DELETE /api/records/{id}` | Erase a record |
| `GET /docs/admin/review`, `/api/docs/admin/*` | Approvals and the judges' demo (sign-in needed) |
| `GET /download/protishruti.apk` | The Android app |

## WhatsApp flow

`app/whatsapp.py` receives and sends; `app/chat.py` holds the conversation: text or voice = the promise, photo = a paper, `check`/`যাচাই` = run, `help`/`সাহায্য` = help, `প্রশ্ন …` or `? …` = a rights question.

With `FEATURE_CHAT_MENU` (on by default) `app/chat_menu.py` answers first. `মেনু` shows buttons for: check, rights questions, fee calculator, complaint draft, deadlines, law sections, questions for everyone, help, official visa pages, last record, erase, sample complaint, daily check, privacy and the app. A choice can be tapped, typed as its number, or typed as its words. `বাতিল` leaves a form.

## Rules engine (`app/rules.py`)

| Rule | Needs |
|---|---|
| R01 job, R02 visa type | promised job; job or visa category on a paper |
| R03 employer | promised employer and a paper, or two papers |
| R04 salary | promised salary and a paper's salary (exchange rates in `data/fx_rates.json`) |
| R05 fee cap | country and money paid; `data/cost_caps.json` |
| R06 licence | RL number; `AGENCY_CSV` (the bundled list is a fictional sample) |
| R07 no contract | a paper read as a contract, or the worker saying there is one |
| R08 risky corridor | country; `data/watchlist.json` |
| R09 visa expiry | expiry date on a paper |
| R10 underpaid, R11 deductions, R12 late pay | payslips |

## Where fee caps and law text live

Before this build the same numbers were repeated in `data/cost_caps.json` (R05, calculator, chat), `data/knowledge/fees.md` (passages), `frontend/index.html` ("১৫টি দেশ", the comparison chart) and `android/.../content.json`. Law text was in `app/legal.py`, `data/knowledge/oema_2013.md`, `frontend/index.html` (law cards) and `android/.../content.json`.
Now `tools/build_fees.py` writes the first two from `data/official/fees_official.json`, and tests compare all of them.

## Knowledge base

`data/knowledge/*.md` → `app/rag.py` splits at `##` → BM25 + character n-grams, merged by RRF → relevance gate → an answer written from the passages with a number check, or the passage's sentences word for word. Fee questions are answered from the table. Contexts for indexing: `contexts.json`.

## Records and storage

- Records are files in `RECORDS_DIR` (`records/`), linked by a SHA-256 chain in `chain.json`.
- **They do not survive on Render's free plan.** `render.yaml` has `plan: free` and no disk, so every restart, sleep or redeploy starts with an empty folder. Admin drafts in `data/runtime/` are lost the same way unless `DOCS_GITHUB_*` commits them.

## Where personal data goes (before this build)

| Data | Goes to | Problem found |
|---|---|---|
| Voice note | Groq Whisper | kept in memory with the WhatsApp session until `check` |
| Text | Groq only for voice transcripts and questions, ID numbers masked | – |
| Document photo | Groq vision | sent **unmasked** |
| Record | `records/*.json` | plain text, no expiry, no delete, 12-character ID |
| WhatsApp number | Meta, session key in memory | webhook accepted unsigned messages |
| Page visitors | Google Fonts | the browser asks Google for the fonts, so Google sees the IP address |

## How to run

```
python -m venv .venv ; .venv/Scripts/python -m pip install -r requirements.txt
LLM_PROVIDER=mock .venv/Scripts/python -m uvicorn app.main:app --port 8000
.venv/Scripts/python -m pytest -q -n 4
.venv/Scripts/python tools/rag_eval.py
.venv/Scripts/python tools/synth/generate.py --n 200 --out data/synthetic ; .venv/Scripts/python tools/evaluate.py --dir data/synthetic
cd android ; gradlew test lint assembleDebug
```

## Baseline on 25 December 2026

| Check | Result |
|---|---|
| `pytest` | 92 passed |
| `rag_eval` tuning set | hit@1 41/41, hit@3 41/41, key fact 40/41, off-topic refused 5/5 |
| `rag_eval` first held-out set | hit@1 15/16, hit@3 16/16, key fact 16/16 (first try, as published: 12/16 = 75%) |
| `evaluate` (200 made-up cases) | R01–R07 25/25 each, 0/25 false alarms |

## Checklist of existing features (for the regression check)

- [ ] Home page loads with every section: why, journey, check, rights, ask, way out, WhatsApp, safety
- [ ] Type a promise and check it; sample chips fill the box
- [ ] Record or choose a voice note, hear it, turn it into text (needs Groq)
- [ ] Upload JPG, PNG, PDF and `.json` papers; add payslips
- [ ] Result: verdict stamp, counts, what was read, flags with promised/found, law, next step, sources
- [ ] "এ নিয়ে প্রশ্ন করুন" under a flag asks the question
- [ ] Rules R01–R12, including R08
- [ ] Not-checked list is always shown; never "safe" or "genuine"
- [ ] Record page opens, prints, shows its hash; hash copy; another check
- [ ] Fee calculator with quick amounts and the Saudi zero-cost note
- [ ] Questions in Bangla, Banglish and English; topics; suggested questions; voice question
- [ ] Fee questions answered from the table with the over-payment; full country list; off-topic refused with 16135
- [ ] Citations, copy, listen, share to WhatsApp, related questions, retrieval details
- [ ] Way out: 999, 16135, +8809610102030, 16699
- [ ] WhatsApp: help, promise, voice, photo, check, question, errors answered
- [ ] `/docs`: deck, live panels, search, export, schedule; `/docs/admin`: sign-in, edit, publish, restore
- [ ] `/health` and `/api/public-config` report the chain
- [ ] Offline (mock) mode works with no key
- [ ] Android: all of the above, share-in from other apps, history, print
