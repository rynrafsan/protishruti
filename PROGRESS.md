# Progress of the congress build

Read this and `CLAUDE.md` first if your context was cleared. Plan: `MASTER_PROMPT.md`.

## State

| Phase | State |
|---|---|
| 0 Read the project | done, see `PROJECT_MAP.md` |
| 1 Correct the facts | done: 17 caps from one file (`tools/build_fees.py`), ধারা ২২/২৬, record wording, sources and dates |
| 2 Privacy | done: signature, limits, clean logs, masking, vault, consent, `মুছুন`. Settings are in `.env.example` |
| 3 Complaint draft, fee warnings, deadlines | done on the website and in the Android app; the app also got consent, erase and law links |
| 4 Law search and approvals | done on the website and in the app; 19 law drafts and 51 pack passages wait for a person, **0 approved** |
| 5 Daily check | done and run once for real; the GitHub job and the `status` branch start only after you push |
| 6 Read aloud, official check links | done on the website and in the app |
| 7 Questions for everyone | done on the website and in the app, with 9 samples |
| 8 Freeze and rehearse | done: `DEMO.md`, `JUDGE_QA.md`, `DEPLOY.md`, `FEATURES.md` |
| Added on request | The website's tools on WhatsApp: menu, buttons, forms (`app/chat_menu.py`, 26 Dec 2026). Not yet tried with a real WhatsApp number |
| Added on request | "অ্যান্ড্রয়েড অ্যাপ নামান" on the website (`tools/publish_apk.py`, `/download/protishruti.apk`) |

## Scores (25 Dec 2026)

| Test | Before | Now |
|---|---|---|
| Old benchmark, 41 questions | hit@1 41, key fact 40, refusals 5/5 | the same |
| Old held-out, 16 | hit@1 15, hit@3 16, fact 16 | the same |
| New: right law section shown | 66% tune, 79% held-out | 95% tune (55/58), 93% held-out (13/14) |
| New: right section is the first card | not kept | 69% tune, 57% held-out |
| New: refuses what it does not know | 6/12 tune, 3/3 held-out | 11/12, 3/3 |
| New: pack questions, nothing approved yet | | 19% / 18%: the texts are not live |
| New: pack questions, if all were approved | 84% / 91% | 93% / 91% |

If everything were approved the old benchmark would fall to 38/41 first hits (41/41 in the first three), so approve in small steps and rerun `tools/rag_eval.py`.

## Decisions

- The working tree had uncommitted work (Android app, chat split, server fixes). The tag `before-congress-build` is on the commit that was live (`141ab5b`); that work is the first commit on `congress-build`.
- "Sync to the website and the Android app" is read as: build every worker-facing feature in both. Nothing is pushed or deployed, as the master prompt says.
- Old tests run with the new consent, masking and vault settings off (`tests/conftest.py`), because they describe the behaviour without them. New tests (`test_cb_*.py`) use the real defaults.
- The fee figures are in image attachments on `objectstorage…oraclecloud15.com`, not on `*.gov.bd`. The crawl is limited to `*.gov.bd`, so the images were not fetched: the figures come from the pack, and a person must compare them with the image on the notice page.
- Section 43 on bdlaws has a stray control character inside "লঙ্ঘন" (the page shows "ল?ঘন"). Only that word is repaired, and the file says so (`repairs`).
- Facts changed on 25 Dec 2026, for a person to confirm: Egypt 1,20,780 → 1,20,080; Singapore 2,62,270 and Japan 1,48,500 added; section 31 fine "up to 1 lakh" → "at least 1 lakh" (অন্যূন, official text); section 22 passage and card rewritten, section 26 added. No other cap differed.
- The caps are for male workers (2017 order). The chat no longer works out an over-payment for a woman outside Saudi domestic work.
- Singapore: an old test needs "একমত নয়" in the answer. It is still true (news figures disagree), and the official figure is now shown beside it.
- Masking: the kit covers only the numbers OCR recognises, so tilted and shiny photos leaked 10 of 96 numbers. `app/photo_mask.py` straightens the photo and covers everything except words that were read and look harmless. Measured with `tools/ocr_specimens.py` (24 invented photos, 96 numbers: tilt, dim, glare, blur, noise, Bangla digits): first version 10 readable, final 0; on a new set never used for adjusting (`--fresh`) 0 in the image and 0 in the text. An earlier new set showed 3 of 96 and led to the line rule. These are drawn papers, not real phone photos, and names are not masked.
- Everything runs in 512 MB in Docker (OCR alone and the kit tests); a full check on Render itself is not tested.
- `RECORD_MASTER_KEY` missing: records are encrypted with a key that dies with the process, never stored in plain text. `/health` shows `record_key`.
- Old Android builds do not send consent, so their uploads get a clear 400 until the new APK is installed.
- PDF uploads: before this build a PDF could not be read by the photo reader ("not an image"), and that is unchanged; `.json`, JPG and PNG work.
- Complaint draft: nothing is stored on the server. It shows 16135 and 16699 only, because no official online complaint channel could be confirmed (`employee.oep.gov.bd` is a login page).
- The rule "pay by cheque, draft or pay order" is only in the image attached to the 2017 notice, so it carries "আইনজীবীর যাচাই বাকি". `data/holidays.json` is empty until someone copies the official list; until then deadlines are marked "আনুমানিক".
- Two old Android test lines had to follow the plan: law cards 6 → 7 (section 26 added) and the help page's "শিগগির আসছে" → "অভিযোগের খসড়া বানান" (the feature now exists). The old 15-country check still runs unchanged, on the server answer it was written for (`legal_first_version.json`).
- Daily check: `status.json` goes to its own branch `status`, so a daily commit never triggers a deploy. A changed page becomes a pull request; merging it is the approval. No program merges.
- The first approved copies (`data/official/approved.json`) were made from pages saved on 24 and 25 Dec 2026. No person has compared them with the site yet.
- The agency licence list is not read: no official export was found, permission is needed first.
- The judges' demo of a fee change is an admin button. It shows only in that browser (cookie, 15 minutes) and says "ডেমো: বানানো পরিবর্তন", so no real worker can see an invented change.
- 4 pack passages say whether a country or visa is open. They are flagged in the queue: the plan says not to show such a status.
- Check links: the Saudi, Qatari and Singaporean pages opened in a browser. The UAE page answered a plain request with its full text but timed out in the test browser; its link is kept.
- The 9 sample questions are our own and were not approved one by one by a person. Their label says both things.
- Questions waiting for approval are a file on the server: lost at a restart on Render's free plan. Approving with `DOCS_GITHUB_*` set makes a commit, which starts a deploy.
- Read aloud is not on the printed record and complaint pages. WhatsApp can now send a question for everyone, after a preview.
- WhatsApp menu: old tests run with `FEATURE_CHAT_MENU` off, like the calm reply; new ones are in `tests/test_cb_chat_menu.py`. A draft made in the chat waits in memory for an hour behind an address nobody can guess, because a chat has no form to post; "মুছুন" removes it at once. The last record's ID stays in the session for up to 24 hours. Sessions are in memory, so a restart in the middle of a form starts it again.
- WhatsApp answers now run beside the event loop; before, one slow AI answer blocked the whole website. Meta's repeated deliveries are answered once, and long answers are split instead of cut at 4000 characters.
- Phase 8 found and fixed: English "Failed to fetch" and raw server errors shown to the worker, a result page 5 px too wide at 360 px, and an uncompressed 160 KB page (on a 400 kbit/s connection, all data now arrives in about 6 s instead of 12 s).
- One test floods the server on purpose, and its count could block a later test in the same process. `tests/conftest.py` now empties the counter between tests; no expectation changed.
- Menu: folds behind a "মেনু" button whenever its links do not fit in one line (measured, not a fixed width). Pages checked from 280 to 2560 px.
- The top menu jumped to its end on load because hidden sections counted as "on screen"; fixed.
- The shrunk APK was installed and opened on an Android 16 emulator (home, fees, rights, questions). No real phone was used.
- The APK on the website is a shrunk "preview" build signed with this computer's debug key. A Play Store release needs the owner's own key.
- Calm reply (`app/calm.py`, `FEATURE_CALM_REPLY`): a text with no fact, no work-related word and no paper is not checked or saved. The word list only chooses the reply; it never blocks a message with facts. Old tests run with it off, like the privacy settings: one sends only "দালাল করিম" to test the logs.
