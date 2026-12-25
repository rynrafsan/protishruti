# Progress of the congress build

Read this and `CLAUDE.md` first if your context was cleared. Plan: `MASTER_PROMPT.md`.

## State

| Phase | State |
|---|---|
| 0 Read the project | done, see `PROJECT_MAP.md` |
| 1 Correct the facts | done: 17 caps from one file (`tools/build_fees.py`), ধারা ২২/২৬, record wording, sources and dates |
| 2 Privacy | done: signature, limits, clean logs, masking, vault, consent, `মুছুন`. Settings are in `.env.example` |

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
