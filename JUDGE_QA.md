# Questions judges may ask

**How accurate is it?**
On 200 invented cases, rules R01 to R07 found every planted problem (25 of 25 each) with no false alarm in 25 clean cases. Those cases follow one template, so this shows that the rules work, not how the tool does in real life. On questions it was never tuned on, it showed the right law section 13 times out of 14, but as the first card only 8 times out of 14. On our older test, the first try on new questions gave the key fact 12 times out of 16 (75%). We have not tested it with real workers.

**What if the law it shows is wrong?**
The section text is copied word for word from bdlaws.minlaw.gov.bd, with a link and the date we last read it. The AI does not write verdicts, amounts, dates or section numbers. If a number in an AI answer is not in the source, the answer is thrown away and the source sentences are shown instead. A lawyer has not reviewed our plain-language texts yet.

**What if the law or a fee changes?**
A program reads the official pages every day. If a page changes, the site warns the worker to call 16135 before paying. If the check has not succeeded for 7 days, the site says so.

**Why does a person approve changes?**
A wrong fee can cost a worker lakhs of taka. A program can misread a page, and a page can be wrong or attacked. So the program may warn and draft, but only a person can change a fee, penalty, deadline or section.

**Why not fine-tune a model on the law?**
A fine-tuned model cannot show where an answer came from, and it can repeat old law after an amendment. We search stored official text and quote it, so an update means replacing one file.

**What happens to a worker's papers?**
We ask for consent first. ID numbers are covered on our own server before a photo goes to the AI; if the photo is too unclear to cover them, it is not sent. We do not keep the photo or the voice note. Records are encrypted, expire after 30 days and can be erased. Names outside the passport's machine-readable zone are not covered. Masking was measured on 24 drawn papers, not on real phone photos. For now, only specimen papers may be used.

**Who receives data?**
Groq (voice, masked text, and a masked photo when needed), Meta (WhatsApp messages) and Render (hosting). The page also loads its fonts from Google, so Google sees the visitor's IP address.

**Can you prove a record was not changed?**
A changed record is detected, because each record is linked to the one before by a hash. Someone who controls the server could rebuild the whole chain, so we say "a change is detected", not "it cannot be changed".

**Why no forum or broker ratings?**
Brokers could post there and pose as helpers, and ratings can be faked or defame someone. Instead, a worker can send a question without a name, and it becomes public only after a person approves it.

**Do you file the complaint?**
No. The worker reads it, corrects it and files it. We could not confirm an official online complaint channel, so we show 16135 and the legal aid line 16699.

**What is not done yet?**
- Legal review and approval of the plain-language texts: 70 are waiting
- Tests with real workers, real phone photos and real dialect recordings
- A check of agency licences against the official list; the list in the demo is invented
- Permanent storage: on the free server, records are lost at every restart
- The official holiday list, so complaint deadlines are marked as approximate
