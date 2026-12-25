# Protishruti for Android

The Android app for Protishruti. It covers everything the website offers: check a promise, ask about rights, the fee calculator, the way out, WhatsApp and imo, safety and history. The app only calls the server's API. It holds no rules, no AI keys and no flag logic.

## Build

You need the Android SDK (platform 37.2, build-tools 36.0.0) and a JDK 17 or newer. Android Studio's own JDK works.

```
cd android
gradlew test lint assembleDebug
```

The debug APK is written to `android/app/build/outputs/apk/debug/app-debug.apk`.

`local.properties` must point at the SDK (`sdk.dir=E\:\\Android\\Sdk`), or set `ANDROID_HOME`.

## Install on a phone

1. On the phone, turn on Developer options and USB debugging, then connect it by USB.
2. Run `adb install -r app/build/outputs/apk/debug/app-debug.apk`.

You can also copy the APK to the phone and open it there. Android will ask you to allow installs from that source.

## Which server it uses

- Release builds, and debug builds by default, use `https://protishruti.onrender.com`. The free server sleeps, so the first request can take up to a minute. The app shows "সার্ভার চালু হচ্ছে…" while it waits.
- To use a server on this PC, start it, forward the port and build with the address:

```
set LLM_PROVIDER=mock
python -m uvicorn app.main:app --port 8000
adb reverse tcp:8000 tcp:8000
gradlew assembleDebug -PserverUrl=http://127.0.0.1:8000
```

Plain HTTP is allowed in debug builds only. In mock mode the server reads `.json` sample documents only, and voice is off.

## Tests

`gradlew test` runs 65 tests on the PC, with no phone needed:

| Test | What it covers |
|---|---|
| `ApiTest` | every reply in `android-kit/fixtures`, unknown and missing fields, errors, timeouts, cancel, the upload form |
| `WordsTest` | Bangla numbers, the no-flags wording, the "not checked" lines, follow-up questions against the website, shared text |
| `ContentTest` | the bundled text is the website's text, word for word |
| `ShareInTest` | share intents, file type from content, photo shrinking, bad files, the review step |
| `ScreensTest` | every screen at 360 dp wide, at normal and 200% font: touch targets, cut-off text, TalkBack names. Pictures go to `app/build/screens/` |

## Layout

- `app/src/main/assets/content.json`: the website's law cards, help steps, journey and safety text. A legal review changes the text here.
- `data/`: API client and models, local store, file handling, Bangla wording.
- `ui/`: one file per screen group, plus the theme and shared parts.
- `AppModel`, `CheckModel`, `AskModel`: screen state.
- `ShareIn.kt`: what other apps share into this one.

## Privacy rules the app keeps

- Permissions: internet and microphone only. The microphone is asked for at first use.
- Nothing shared from another app is uploaded until the worker taps "যাচাই করুন".
- Copies of photos and voice notes are deleted after the check, and on the next start.
- The phone keeps only record IDs, dates, flag counts and the fee table. No backup, no analytics, no logging of transcripts or replies.
- Calls open the dialler; the app never places a call itself.

## imo: test on a phone

We found no public imo bot API. The imo card explains sharing from imo into the app. These steps are not confirmed yet. Please try each one with imo installed, using sample data only, and note the result:

1. Long-press a text message in imo. Is there a "Share" or "Forward to other apps" option? Does "প্রতিশ্রুতিতে যাচাই" appear in the list?
2. The same for a photo. Does the photo arrive on the review screen?
3. The same for a voice message. Does it arrive, and does "শুনে লিখুন" work?
4. The same for a PDF or document.
5. Select several photos and share them together.
6. If there is no share option, can the text be copied? Can the photo be saved to the gallery?
7. In the app, tap "পরিবারকে পাঠান" on a result. Does imo appear in the chooser, and does the text arrive whole?

The card's wording should then be corrected to match what imo allows.
