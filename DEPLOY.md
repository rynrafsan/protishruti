# Deploy guide

Nothing on the branch `congress-build` has been pushed or deployed.

## 1. Environment variables (Render → your service → Environment)

Never put a value in the code, a commit or a chat.

| Name | Needed for | If it is missing |
|---|---|---|
| `OPENAI_API_KEY` | Groq: voice, photos, written answers | Those stop; rules, law search and the complaint still work |
| `META_APP_SECRET` | Checking that WhatsApp messages come from Meta | **WhatsApp stops working** (it refuses every message) |
| `WA_VERIFY_TOKEN`, `WA_ACCESS_TOKEN`, `WA_PHONE_NUMBER_ID`, `PUBLIC_BASE_URL`, `WA_DISPLAY_NUMBER` | WhatsApp | WhatsApp is off, or its number is not shown |
| `RECORD_MASTER_KEY` | Opening records after a restart | Records open only until the next restart |
| `PSEUDONYM_KEY` | Hiding phone numbers; Render creates it | A new one at every restart |
| `DOCS_ADMIN_PASSWORD` (12+ characters) | Approvals and the demo button | Admin is off |
| `DOCS_SUPERADMIN_PASSWORD`, `DOCS_SECRET` | Restoring versions; staying signed in | Sign-ins end at every restart |
| `DOCS_GITHUB_REPO`, `DOCS_GITHUB_TOKEN` | Keeping approvals made on the live site | Approvals are lost at the next restart |
| `OFFICIAL_STATUS_URL` | The latest daily check, without a deploy | The site shows the check that was deployed with it |
| `APP_DOWNLOAD_URL` | Optional: a Play Store link | The button offers the APK in `frontend/download` |

- `OFFICIAL_STATUS_URL` is `https://raw.githubusercontent.com/rynrafsan/protishruti/status/status.json`. This address works only while the repository is public.
- Make the record key with this command and paste the result straight into Render:

```
python -c "import secrets,base64;print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

Keep `ALLOW_REAL_DATA=false`. Any feature can be switched off with its `FEATURE_…` setting (see `.env.example`).

## 2. Before you deploy

1. In the Groq console, open Settings → Data Controls and turn on Zero Data Retention.
2. Run the tests: `.venv\Scripts\python -m pytest -q -n 4` and `.venv\Scripts\python tools\rag_eval.py`.
3. Set the variables above. Saving them restarts the live site.

## 3. Deploy

```
git push origin congress-build before-congress-build
```

Open a pull request from `congress-build` to `main` on GitHub, read it, and merge it. Render deploys `main`. The first build takes longer than before because it installs the program that covers ID numbers.

Then check:

1. `/health` answers, and `record_key` is `set`.
2. The script in `DEMO.md` works on the live site.
3. A JPG of a specimen paper is read. This is the heaviest step, and it has not been tried on Render itself.
4. A WhatsApp message gets an answer: send `মেনু`, tap "খরচের হিসাব" and finish it, then make a complaint draft and open its link. `FEATURE_CHAT_MENU=false` brings back the small bot.
5. The app downloads, installs and opens on a real phone.

## 4. Start the daily check

- **GitHub:** the job starts once the code is on `main`. Under Settings → Actions → General, allow read and write access and allow Actions to create pull requests. Then open Actions → "Daily check of official pages" → Run workflow. A changed page becomes a pull request; merging it is the approval.
- **If the government sites block GitHub,** use a computer in Bangladesh with push access and `gh` signed in:
  - Windows: `schtasks /Create /TN "Protishruti check" /SC DAILY /ST 07:30 /TR "\"C:\path\to\protishruti\tools\daily_check.cmd\""`
  - Linux: run `crontab -e` and add `30 7 * * * /path/to/protishruti/tools/daily_check.sh`

## 5. On the day

- Open the site 10 minutes before the demo. The free server sleeps after 15 idle minutes.
- **Do not deploy during judging.** A deploy restarts the server, and its disk is not permanent: records and questions waiting for approval are lost.
- **Do not approve real texts during judging** if `DOCS_GITHUB_*` is set. Each approval is a commit, and a commit on `main` starts a deploy. The demo approval is not a commit and is fine.

## 6. Roll back

Fastest: Render → your service → Events → the last deploy before the merge → **Rollback**. Render then stops deploying automatically until you switch that on again.

In Git, without rewriting history:

```
git switch main
git pull
git restore --source before-congress-build --staged --worktree .
git commit -m "Roll back to before-congress-build"
git push
```

## 7. A new version of the Android app

```
cd android
gradlew testDebugUnitTest assemblePreview
cd ..
.venv\Scripts\python tools\publish_apk.py
```

Raise `versionCode` and `versionName` in `android/app/build.gradle.kts` first, then commit `frontend/download`. This APK is signed with the debug key of the computer that built it. A phone accepts an update only if it has the same signature, so build on the same computer until you have your own signing key. The Play Store needs your own key.
