# Protishruti privacy plan

Written against the gaps your own `/docs` page lists. Code for every P0 and
P1 item marked ✅ is in `privacy_kit/` with tests (`pytest privacy_kit/tests`,
15 passing).

## 1. Where personal data goes today

| Step | Data | Leaves your server to | Gap |
|---|---|---|---|
| Voice note | worker's and broker's voices | Groq Whisper (US) | broker never consented; audio handling not stated |
| Typed promise | free text | Groq LLM | masked for passport, NID, BD phone only |
| Visa / contract / payslip photo | passport no., NID, name, birth date, face, MRZ | Groq vision model | **sent unmasked** |
| Record | result + upload hashes | disk (`records/chain.json`) | plain JSON, no expiry, no delete, 12-char ID is the only lock |
| WhatsApp | all of the above + phone number | Meta, then your webhook | webhook accepts unsigned POSTs |
| Any endpoint | – | – | no rate limit, so anyone can drain the AI quota or guess record IDs |

The worst one is row 3. A passport page sent to a third-party model abroad is
the kind of transfer the Personal Data Protection Act 2026 treats most
strictly (section 4 below), and it is the thing a worker would be most upset
to learn about.

## 2. P0: do before the demo (each is under 30 minutes)

1. ✅ **Verify Meta's signature on the webhook.** `privacy_kit/webhook_sig.py`.
   Add `dependencies=[Depends(require_meta_signature)]` to the POST route and
   set `META_APP_SECRET`. It fails closed (503) when the secret is missing.
2. ✅ **Rate limits, upload cap, security headers.** `privacy_kit/http_guard.py`,
   one `app.add_middleware(...)` call. Limits are per client and per route;
   `Referrer-Policy: no-referrer` and `Cache-Control: no-store` stop record
   links leaking through browser history, proxies and outbound clicks. The CSP
   ships in report-only mode so it cannot break the page before judging.
3. ✅ **Scrub logs.** `logging.getLogger().addFilter(ScrubFilter())` from
   `privacy_kit/pii.py`. Render keeps your stdout; identifiers must not be in it.
4. **Turn on Zero Data Retention at Groq.** Console → Settings → Data Controls.
   Groq's docs say inference data is not retained by default, but inputs and
   outputs can be logged for up to 30 days for abuse and reliability checks
   unless ZDR is on. https://console.groq.com/docs/your-data
5. **Check `/docs/admin` and the admin endpoints need a login** in production.
   If they do not, disable them on Render with an env flag.
6. **Keep `ALLOW_REAL_DATA=false`** until P1 item 1 is live. Say so to the
   judges; `privacy_kit/demo_before_after.png` shows what is coming.

## 3. P1: do before the first real user

1. ✅ **Mask document photos on your own server.** `privacy_kit/image_redact.py`
   runs Tesseract locally and returns a masked image, the OCR text with
   placeholders, and a `safe` flag. Recommended order inside `docreader.py`:
   1. `res = redact_image(img)`.
   2. Send **`res.text` only** to the LLM (your existing text path). The photo
      never leaves the server.
   3. Only if the rules cannot find job, employer, salary or expiry in the
      text, and `res.safe` is true, send `res.image` (the masked copy).
   4. If `res.safe` is false, send nothing. Ask for a clearer photo.

   Dockerfile: `apt-get install -y tesseract-ocr tesseract-ocr-eng
   tesseract-ocr-ben tesseract-ocr-ara` and `pip install pytesseract`.
2. ✅ **Encrypt records and make them erasable.** `privacy_kit/vault.py` keeps
   your hash chain, encrypts each record with its own key, and deletes a
   record by destroying that key, so "delete my data" and the evidence chain
   no longer conflict. Access tokens are 192-bit and are not stored. Call
   `purge_expired()` at startup and daily. Carry the same design into Postgres.
3. ✅ **Consent, age gate, delete command.** Bangla and English consent text,
   the words to accept (`রাজি`) and to erase (`মুছুন`), and the consent record
   shape are in `privacy_kit/pii.py`. Ask once per user before the first
   upload, on web and on WhatsApp.
4. ✅ **Stop storing phone numbers.** Use `pseudonym(wa_id, PSEUDONYM_KEY)` as
   the user reference everywhere (consent, rate limit, record owner).
5. **Never write uploads to disk.** Process audio and images in memory; if a
   temp file is unavoidable (ffmpeg), delete it in a `finally` block. Download
   WhatsApp media, process it, drop it.
6. **The broker's voice is someone else's personal data.** Transcribe, keep
   the promise fields and the audio's SHA-256, discard the audio.
7. **Self-host the two fonts and Mermaid.** If Tiro Bangla and Hind Siliguri
   load from Google's servers, every visitor's IP address goes to Google. Put
   the `.woff2` files under `/brand/`. Then tighten the CSP to `'self'` only
   and switch `csp_report_only=False`.
8. **List your processors on the page**: Groq (AI), Meta (WhatsApp), Render
   (hosting), with what each one receives. Sign Groq's data processing
   addendum.

## 4. What the Personal Data Protection Act 2026 asks of you

Act No. 63 of 2026, passed 9 April 2026, treated as in force from 6 November
2025; the complaint and fine sections (31 to 35) and the Chief Data Officer
rule (23) start later by government notice. Summary below is from a law-firm
compliance guide, not from the gazette; have your legal reviewer confirm it.
https://bdadvocacy.com/guides/personal-data-protection-act-2026-compliance-bangladesh/

| Duty (per the guide) | What it means for Protishruti | Covered by |
|---|---|---|
| Consent must be free, specific, unambiguous, withdrawable | ask before first upload; `মুছুন` withdraws | P1.3 |
| NID, passport, biometric data are a stricter class needing specific consent | name them in the consent text | P1.3 |
| Large transfers of NID/passport numbers abroad are restricted | mask before anything goes to Groq | P1.1 |
| Keep data no longer than the purpose needs (s.18) | 30-day expiry, no stored uploads | P1.2, P1.5 |
| Security measures such as encryption and pseudonymisation | vault, pseudonyms, scrubbed logs | P0.3, P1.2, P1.4 |
| Rights: access, correction, erasure | record link, erase command | P1.2, P1.3 |
| Under-18s need a guardian's consent | 18+ line in the consent text | P1.3 |
| Written contract with each processor | Groq DPA, Meta terms, Render DPA | P1.8 |
| Notify the Authority of a harmful breach (s.20) | write a one-page breach plan | P2 |
| Keep a register of processing | section 1 of this file is the start | P2 |

## 5. P2: when you move off the free tier

- Postgres with the vault design; master key in a secrets manager, rotated.
- Read documents with a model you host yourself, so nothing crosses a border.
- Mask faces and names on photos (needs a face detector and Bangla NER).
- A "quick exit" button and neutral WhatsApp replies: a worker may be checking
  the broker's promise while the broker is standing next to them.
- Treat every uploaded document as untrusted input to the LLM. Keep the model
  on a fixed output schema and let the rules decide, as you do now.
- One-page breach response plan; a named contact for data requests.

## 6. Limits of this kit

- `image_redact.py` was tested on a clean synthetic specimen. It has not seen
  skewed or glare-heavy phone photos; run it over your synthetic case
  generator and count any identifier still readable after masking.
- The test machine had English and Arabic Tesseract models but not Bangla.
  Bangla digits are normalised in code; Bangla OCR itself is untested.
- Names outside the machine-readable zone are not masked.
- The rate limiter is per process. The upload cap reads `Content-Length`, so
  also stop reading in the route once the limit is passed.

## 7. Text for the "নিরাপত্তা" section once P1 is live

> **আপনার কাগজের নম্বর আমাদের সার্ভার ছাড়ে না।** পাসপোর্ট, এনআইডি ও ফোন নম্বর
> ছবি ও লেখা দুই জায়গাতেই আমাদের সার্ভারে ঢেকে দেওয়া হয়। ঢাকা কপিটিই শুধু এআই
> সেবায় যায়। ছবি পরিষ্কার না হলে আমরা সেটি পাঠাই না, আপনাকে আবার তুলতে বলি।
>
> **৩০ দিন পর নিজে থেকেই মুছে যায়।** ফলাফল এনক্রিপ্ট করে রাখা হয়। যেকোনো সময়
> "মুছুন" লিখলে তখনই মুছে যায়। ভয়েস নোট ও ছবি আমরা জমা রাখি না।
>
> **আপনার তথ্য যারা পায়:** এআই বিশ্লেষণের জন্য Groq, WhatsApp বার্তার জন্য Meta,
> সার্ভারের জন্য Render। আর কেউ নয়। আমরা তথ্য বিক্রি করি না।
