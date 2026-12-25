# Demo script: 3 minutes

The people, papers and money in this demo are invented (SPECIMEN). The clicks were rehearsed on 25 December 2026 on a local server with the AI switched off.

## Before you start

1. Open the site 10 minutes early, so the free server is awake.
2. Copy the text below to your clipboard, and have `data/demo/specimen_visa.json` on the computer.
3. In a second tab, open `/docs/admin/review` and sign in. Leave it open.
4. On a screen narrower than about 1360 px, the top-bar links are behind the **মেনু** button.
5. In a third tab, open `/complaint/demo`. It is the backup if anything is slow.

```
সৌদি আরবে ড্রাইভারের কাজ, বেতন ৩৫ হাজার টাকা। আমি নগদ ৪ লাখ ৫০ হাজার টাকা দিয়েছি।
```

## The script

| Time | Click | Say |
|---|---|---|
| 0:00 | Home page | "A broker makes a promise by voice. The visa is in Arabic or English. The worker finds out after landing." |
| 0:20 | **যাচাই করুন** in the top bar. Paste the text into the promise box. (With good internet: press **রেকর্ড করুন**, read the text aloud, then press **শুনে লিখুন**.) | "This is what the broker said: driver, Saudi Arabia, 4,50,000 taka in cash." |
| 0:40 | Add `specimen_visa.json` under the documents. Tick **আমার বয়স ১৮ বা তার বেশি, আর আমি রাজি**. Press **যাচাই করুন** | "We ask for consent before any upload." |
| 0:55 | Result: R01 (promised driver, visa says loader) and R05 (4,50,000 against the cap of 1,65,000). Scroll to the not-checked list | "Fixed rules raised these, not the AI. We never say a job is safe, and we list what we could not check." |
| 1:20 | **অভিযোগের খসড়া** in the top bar. The country and amount are already filled in. Choose **পুরুষ**, **নগদ** and receipt **নেই**. Press **খসড়া তৈরি করুন** | "One tap turns the check into a complaint." |
| 1:40 | In the complaint, point at **সরকারি সীমার অতিরিক্ত ২,৮৫,০০০ টাকা**, then at sections 41 and 43. Click one official link | "Section 41 lets the worker complain to the government. Section 43 lets the government recover money. Each has its official link. The worker files it; we send nothing." |
| 2:10 | Admin tab: press **Play a sample fee change**. On the site, reload and open **খরচের হিসাব** | "Every day a program reads the official pages. When something changes, workers are warned at once. This change is invented and shows only in this browser." |
| 2:35 | Admin tab: show old and new text side by side, press **Approve (demo)**. Open `/status` | "The program may warn. Only a person may change a fee or a law." |
| 2:50 | Home page, **অ্যান্ড্রয়েড অ্যাপ নামান** | "The same features are in the Android app." |

## If something goes wrong

- **The AI or voice service is down:** type or paste the text and use the `.json` paper. Rules, law search and the complaint do not need the AI.
- **The site is slow:** switch to the `/complaint/demo` tab that is already open. It shows the whole case, the 2,85,000 taka and sections 41 and 43.
- **No internet:** run the site on the laptop and follow the same script at http://localhost:8000. The links to bdlaws will not open. Ask **ধারা ৪৩ কী বলে?** instead: the exact text is stored.

```
set LLM_PROVIDER=mock
set DOCS_ADMIN_PASSWORD=<any password of 12 or more characters>
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Test this backup on the presenting laptop, with Wi-Fi off, before the congress.
