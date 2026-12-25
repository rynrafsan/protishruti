# Build the Protishruti Android app: everything the website offers, in one app

First read `CLAUDE.md`, `frontend/index.html` (the whole page: it is the product), `app/main.py`, `app/schema.py`, `app/whatsapp.py`, `data/docs/content.json` (business model, AI layer, features) and `android-kit/`. Then build the phases below in order. After each phase, build it, run the tests, and tell me what works and what to try on my phone. Commit only if I ask.

## The product
Protishruti helps Bangladeshi migrant workers and their families compare what a broker promised with the visa, contract and payslips, understand the law, and find help. It covers three moments: before paying, before flying, and after arriving abroad.

- **Users:** often limited reading, Bangla speakers, cheap Android phones, slow internet. Voice comes first.
- **AI model: rules decide, AI explains.** Whisper large-v3 listens, a Groq vision model reads documents, and the 12 rules in `app/rules.py` raise every warning. Rights answers come only from the sourced knowledge base. All of this stays on the server; no AI keys, rules or flag logic in the app.
- **Business model: free for workers, always.** No account, ads, paywall or tracking. The NGO and government versions are only ideas so far; do not build them.

## Everything the app must cover
The website is the reference. Match its features and wording, but design proper phone screens instead of wrapping the page in a WebView.

| Website section | In the app |
|---|---|
| Hero, `#why`, `#journey` | **Home:** main actions, the three stages with their rules (R05–R08, R01–R04 and R09, R10–R12), cap against actual cost for Saudi Arabia, Qatar and Oman |
| `#check` | **Check:** voice, text, documents, payslips, the 3 sample promises, results |
| Result and record | Flags with law, next step and sources; explanation; not checked; Promise Record with hash, open, print or save as PDF, copy hash; "এ নিয়ে প্রশ্ন করুন" on each flag |
| `#rights` | **Rights:** the 6 law cards and their sources |
| `#fees` | **Fee calculator:** 15 countries, quick amounts, over-payment, special notes |
| `#ask` | **Ask:** topics, typed and voice questions, cited answers, all the tools listed in phase 3 |
| `#wayout` | **Help:** step-by-step guides for "দেশে আছেন" and "বিদেশে আছেন", emergency, call buttons |
| `#whatsapp` | **Channels:** WhatsApp and imo |
| `#safety` | **Privacy and safety**, live server status, about, link to `/docs` |

Suggested bottom bar: হোম, যাচাই, প্রশ্ন, অধিকার, সাহায্য. Channels, history, safety and about open from Home.

`/docs/admin` is not part of the app. The website marks the complaint draft as "শিগগির আসছে"; show it the same way and do not build it.

## Stack
- Kotlin, Jetpack Compose, Material 3, one Gradle module, in a new `android/` folder. Application ID `com.protishruti.app`.
- minSdk 24. compileSdk and targetSdk 36 (installed), unless a library needs a newer one.
- OkHttp and kotlinx.serialization for the API, ViewModel and StateFlow for state, DataStore for local data. Add nothing else without a reason.
- Look up the current stable versions of AGP, Gradle, Kotlin and the Compose BOM, and check they work together. Do not rely on memory.
- This PC: SDK at `E:\Android\Sdk`, Android Studio's JDK at `E:\Android\Android Studio\jbr` (25), and JDK 17 at `C:\Program Files\Java\jdk-17`. No emulator device exists yet; an API 36 system image is installed. Python is at `C:\Users\Hp\AppData\Local\Python\bin\python.exe` (plain `python` opens the Store alias).

## Server
- Base URL from `BuildConfig`: release uses `https://protishruti.onrender.com`; debug can be switched to a local server. Allow cleartext HTTP in debug only.
- The free server sleeps. One cold request took 22 seconds, so call `/health` when the app opens, show "সার্ভার চালু হচ্ছে…", and use a long read timeout for checks (the website allows 4 minutes).

| Call | Request | Notes |
|---|---|---|
| `GET /api/public-config` | | voice on or off, AI provider, record chain state, WhatsApp number and link |
| `POST /api/transcribe` | multipart `audio` | returns `text`; 25 MB limit at the speech provider |
| `POST /api/check` | multipart `transcript`, `from_voice`, `audio`, repeated `documents`, repeated `payslips` | returns `CheckResult` |
| `POST /api/ask` | form `question`, max 500 characters | cited rights answer |
| `GET /api/ask/topics`, `GET /api/legal` | | topics and suggested questions; fee caps and sources |
| `GET /api/records/{id}` | | printable HTML page |

- `android-kit/fixtures/` holds real responses captured in offline mode, plus `openapi.json`. Use them for tests and previews. An `/api/ask` answer can also have mode `generated`, with `grounding` and `note` fields.
- Errors have a `detail` that can be a string (`error_400.json`) or a list (`error_422.json`). Never show raw errors to the worker.
- Ignore unknown JSON fields, and treat nullable fields in `app/schema.py` as nullable.
- The server picks the audio type from the file name, so always send a correct extension.
- The server cannot read PDFs, although the website offers them. Convert the first 3 pages to JPEG on the phone with `PdfRenderer`. Shrink photos to 1600 px on the long side and correct their rotation.
- Text that exists only in `frontend/index.html` (law cards, help steps, journey, safety) goes word for word into one bundled content file, so it works offline and a legal review can change it in one place. Do not write new legal text.

## Phase 1: fix the server first
The app would show these wrong results to workers. Reproduce each one with a failing test in `tests/`, then fix it:
1. A document that cannot be read (including every PDF), or has type "other", is treated as a contract and hides R07 (`docreader.py`, `_read_safely` in `main.py`).
2. In typed text, "৪ লাখ ৫০ হাজার" is read as 50,000 and "সাড়ে চার লাখ" as 0 (`extract.py`).
3. A typed salary in riyal, ringgit, dirham or dinar is saved as BDT, so R04 is missed (`extract.py`).
4. R01 and R04 compare only the first document that has a value; compare all of them (`rules.py`).
5. When a currency has no exchange rate, nothing says the salary was not compared. If both currencies are the same, compare directly; otherwise add it to `not_checked`.
6. Unreadable payslips are missing from `not_checked`.
7. `AGENCY_CSV` is ignored, "RL 9001" and "9001" do not match "RL-9001", and a licence missing from the fictional sample list is reported as critical. With the sample list, say it could not be checked.
8. ID numbers in document fields and evidence are stored unmasked, and transcripts are logged before masking (`main.py`).
9. A missing or damaged record file makes `/health` return 500, and `/api/records/chain` returns 500 instead of 404.

Keep the response format unchanged. Run `pytest -q`, `tools/evaluate.py` and `tools/rag_eval.py` before and after. Add `android/` and `android-kit/` to `.dockerignore`. The app only benefits once I deploy, so tell me when it is ready to push.

## Phase 2: Check, results and records
1. **Promise:** record a voice note (max 90 seconds, `.m4a`), pick an audio file, type it, or use one of the website's 3 samples. Send audio to `/api/transcribe`, then **always show the text for the worker to correct before checking**. Send `from_voice=true` for transcribed text. If voice is off on the server, say so and offer typing.
2. **Documents:** camera, system photo picker, PDF, or a sample `.json`. Keep visa, contract and demand letter separate from payslips and salary SMS screenshots. Removable thumbnails.
3. **Progress:** show elapsed time, allow cancel, and keep what was entered if the request fails.
4. **Result:** overall verdict with counts, what was heard, then a card per flag: `title_bn`, promised against found, `source`, `law_bn`, `action_bn`, links from `refs`, and "এ নিয়ে প্রশ্ন করুন" using the same questions as `askForFlag` in the website. Then the explanation, call buttons, and an always-visible "যা যাচাই করা যায়নি" section. Translate the known fixed English strings there; show any others as they are.
5. **Promise Record:** ID and SHA-256 hash, copy, open, and print or save as PDF through Android's print service.
6. **History:** record ID, date and flag counts only, on the phone, with delete. Free hosting erases records on restart, so suggest saving a PDF and handle a 404 with a clear message.

## Phase 3: Ask, rights and fees
1. **Ask:** all topics and suggested questions; Bangla, Banglish or English; voice questions (30 seconds) that the worker can correct before asking.
2. **Answer:** confidence label, tappable `[n]` citations that jump to the source, highlighted source sentences, the fee comparison (`compare`) and country table (`table`), `note`, buttons from `actions`, related questions, copy, and share with family. Put retrieval details in a collapsed section.
3. **Listen:** read answers and check results aloud with Android text-to-speech. If the phone has no Bangla voice, hide the button.
4. **Rights:** the 6 law cards, linked to the rules they support, with `/api/legal` sources and the legal-review notice.
5. **Fees:** the calculator with quick amounts and the `special` notes. Cache `/api/legal` with its `as_of` date so it works offline.

## Phase 4: Home, help and safety
1. **Home** as in the table above, with the check as the main action.
2. **Help:** both guides from the website, with 16135, +8809610102030 from abroad, 16699 and 999. All of it works offline. Use `ACTION_DIAL`; never call automatically. Include the website's honest note on how long arbitration takes.
3. **Safety and about:** what is masked and what is not, live status (voice, document reading, record chain), the prototype notice, team line and `/docs` link.

## Phase 5: Channels (WhatsApp and imo)
1. **WhatsApp:** show the website's four steps. When `/api/public-config` gives a link, show a button that opens the chat; when it is null, as it is now, show the pilot notice.
2. **Share in, from WhatsApp, imo or any app:** accept `ACTION_SEND` and `ACTION_SEND_MULTIPLE` for text, images, audio and PDF. Open a review screen and add the items to the current check. **Upload nothing until the worker taps the button.** Handle a cold start, an app already open, rotation, and unreadable or oversized files. Copy shared files into app cache at once, work out the type from the content, and delete the copies after the check.
3. **Share out:** send a short Bangla result or answer through the system chooser, with the main mismatches, what was not checked, 16135 and the disclaimer. Leave the record link out unless the worker turns it on, with a warning that anyone holding the link can open the record.
4. **imo card:** we found no public imo bot API, developer portal or webhook (checked 24 December 2026). So the imo card explains how to share a message, photo or voice note from imo to the app and send the result back. Do not use unofficial imo APIs, automate the imo app, read its notifications, use its logo, or say an imo bot exists. We have not confirmed what imo lets people share, so give me a checklist to test on my phone and write the steps from the results.
5. **Ready for an imo bot later:** move the conversation logic in `app/whatsapp.py` (help, promise, documents, check, questions) into a channel-neutral `app/chat.py`, with WhatsApp as a thin adapter that behaves exactly as before, covered by tests. If imo gives us API access, only a new adapter is needed. Do not write an imo adapter with guessed endpoints.

## Phase 6: compare with the website
Go through `frontend/index.html` section by section and give me a table: feature, screen, tested or not. Fix anything missing.

## Rules that must not be broken
- Never say a job, agency or document is safe or genuine. With no flags, say no mismatch was found in what was shown and that this does not mean the job is safe. Do not use a green tick or "all clear".
- Show the prototype notice (SPECIMEN data only) and "আইনি তথ্য, আইনি পরামর্শ নয়" on the first run and on results.
- Permissions: `INTERNET` and `RECORD_AUDIO` only, asking for the microphone when it is first used. No contacts, SMS, storage or location.
- No analytics. Set `allowBackup=false`. Do not log transcripts, documents or responses.

## Design
- Colours, from the website: green `#0E4B3B`, dark green `#0A3A2E`, paper `#EAF0EC`, sheet `#F8FAF7`, ink `#1F2D28`, muted `#586A63`, line `#CAD6CF`, gold `#C8A456`, red `#C0262D` (critical), violet `#5D3A9B` (warning).
- Fonts in `android-kit/fonts/`: Hind Siliguri for text, Tiro Bangla for headings. Logo and icons in `frontend/brand/`; make the launcher icon from `icon-maskable-512.png`.
- Simple Bangla, Bangla digits, an icon and a word on every main button, touch targets of at least 48 dp. It must work at 200% font size, with TalkBack, and on a 360 dp wide screen. Never show severity by colour alone.

## Done when
- `gradlew test lint assembleDebug` passes, with tests for JSON parsing, error handling, share intents and the no-flags wording.
- You have run it on an emulator or my phone and checked screenshots of every screen.
- A check with `android-kit/specimens/*.png`, a rights question and a fee calculation all work against a running server.
- `android/README.md` says how to build and install, and you have given me the full path of the debug APK.
- You have listed plainly what was not tested. Ask me before creating a signing key, deploying, pushing or publishing.
