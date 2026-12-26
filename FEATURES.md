# What is built, and what to do next

State on 25 December 2026, branch `congress-build`. Nothing is pushed or deployed.

## Features

"Both" means the website and the Android app.

### Checking a promise
| Feature | Where |
|---|---|
| Type, record or upload the broker's promise; voice becomes text to correct first | Both, WhatsApp |
| Read visas, contracts and payslips from photos | Both, WhatsApp |
| 12 fixed rules: job, visa type, employer, salary, fee cap, licence, contract, risky route, visa expiry, underpayment, deductions, late pay | Both, WhatsApp |
| Each mismatch with what was promised, what was found, the law and the next step | Both |
| A list of what could not be checked | Both |
| A calm reply to insults or random text, without a check or a record; angry messages with real facts are checked | Both, WhatsApp |
| Printable record that shows if it was changed | Both |

### WhatsApp
| Feature | Where |
|---|---|
| Menu with buttons for the website's tools: check, questions (text or voice), fee calculator, complaint draft with a printable page, deadlines, law sections, questions for everyone, official links, helplines, last record, erase, daily check | WhatsApp |
| Shows what it heard and what it read, so mistakes are corrected before the check | WhatsApp |
| Not possible there: reading answers aloud (it needs the phone's own Bangla voice) | – |

### Money, law and complaint
| Feature | Where |
|---|---|
| Official fee caps for 17 countries, with source and date | Both |
| Warnings for cash, a personal account or no receipt | Both |
| Complaint draft with the amount over the cap, sections of the Act and an evidence list; a sample in one tap | Both |
| Section 41 dates, with a calendar file | Both |
| Rights questions in Bangla, Banglish and English, by text or voice, with sources | Both; WhatsApp by text |
| Every section of the 2013 Act, word for word, with its official link | Both |
| Questions for everyone: sent without a name, public only after approval, with search | Both |
| Links to the official visa pages of Saudi Arabia, the UAE, Qatar and Singapore | Both |
| Helplines and what to do in trouble | Both, WhatsApp |
| Read aloud, if the phone has a Bangla voice | Both |

### Keeping the facts current
| Feature | Where |
|---|---|
| Daily check of official pages; a change becomes a pull request | GitHub, or a computer in Bangladesh |
| "Last checked" dates, a change warning, a warning after 7 days without a check | Both |
| Public status page `/status` | Website, linked from the app |
| Approval page: official text beside the draft, with approve, edit and reject | Admin |
| Sample fee change for judges, marked as a demo | Admin |

### Privacy and safety
| Feature | Where |
|---|---|
| Consent and an 18+ statement before any upload | Both, WhatsApp |
| ID numbers covered on our server before the AI sees a photo | Server |
| Encrypted records that expire after 30 days and can be erased | Both, WhatsApp |
| Signed WhatsApp messages, request limits, upload cap, logs without personal data | Server |
| Clear Bangla messages when the internet, the AI or voice is down | Both |

### Other
- **Android app download button** on the website, in the first screen and in its own section
- Live pitch deck and technical docs at `/docs`, with an admin panel

Every new feature has its own `FEATURE_…` setting in `.env.example`.

## What to do next

### Before the congress
1. **Add the keys.** To run it on this computer, copy `.env.example` to `.env` and fill in at least `OPENAI_API_KEY` (your Groq key), `RECORD_MASTER_KEY` and `DOCS_ADMIN_PASSWORD`. For the live site, set the variables listed in `DEPLOY.md` in Render. Without `META_APP_SECRET`, WhatsApp refuses every message.
2. **Turn on Zero Data Retention** in the Groq console: Settings → Data Controls.
3. **Try it with the real keys:** one voice note, one photo of a specimen paper and one WhatsApp message.
4. **Install the app on a real phone** and go through one check.
5. **Push, merge and deploy** with the steps in `DEPLOY.md`. The download button and the new features reach the public only then.
6. **Start the daily check** (`DEPLOY.md`, section 4).
7. **Rehearse `DEMO.md`** once online and once with Wi-Fi off.

### Facts a person must confirm
- Compare the 17 fee caps with the image on the BMET notice. Look first at Egypt 1,20,080, Singapore 2,62,270 and Japan 1,48,500.
- Section 31: the fine is now "at least 1 lakh". Sections 22 and 26 were rewritten.
- The 2017 rule on paying by cheque, draft or pay order. It appears only in an image.
- The zero cost for women going to Saudi Arabia for domestic work.
- 70 waiting texts (19 on the law, 51 from the pack). Approve them in small steps and rerun `tools/rag_eval.py`: with all of them on, the old test falls from 41 to 38 first hits.
- The 9 sample questions and answers.
- The first stored copies of the official pages, which nobody has compared with the site.

### After the congress
1. Have a lawyer review the texts and the complaint draft.
2. Test masking on real phone photos before considering real papers.
3. Ask BMET or OEP for the agency licence list. The bundled list is invented.
4. Add this year's holidays to `data/holidays.json`.
5. Move the records to permanent storage.
6. Sign the app with your own key and publish it on the Play Store.
7. Test with real workers and dialect recordings.
