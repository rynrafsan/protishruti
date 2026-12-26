#!/usr/bin/env python3
"""Records the Protishruti Android app for the promo video, hands-free, over USB.

Run:  python capture_app.py        (Python 3.8+, nothing to install except adb)
Out:  promo-captures/*.mp4, *.png and promo-captures.zip

Uses invented sample data only. File picking is never recorded. Do Not Disturb and
the stay-awake setting are put back at the end. It does not tap the app's consent box: you do.
"""
import hashlib, json, os, re, shutil, subprocess, sys, time, unicodedata, urllib.request, zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

PKG = "com.protishruti.app"
SITE = "https://protishruti.onrender.com"
APK_URL = "https://raw.githubusercontent.com/rynrafsan/protishruti/main/frontend/download/protishruti.apk"
APK_SHA = "b990b56fcc4375c672ed42cf47f185d92b462e2efdf8eaf04d7aa26685e634a3"
PROMISE = "সৌদি আরবে ড্রাইভারের কাজ, বেতন ৩৫ হাজার টাকা। আমি নগদ ৪ লাখ ৫০ হাজার টাকা দিয়েছি।"
VISA = {"source": "visa", "employer_name": "SPECIMEN Trading Est. (FICTIONAL)", "job_title": "loader",
        "visa_category": "company worker", "country": "SA", "visa_expiry": "2027-12-31"}
OUT = Path("promo-captures")
TMP = "/data/local/tmp/"
VISA_ON_PHONE = "/sdcard/Download/specimen_visa.json"
SPEED = float(os.environ.get("CAPTURE_SPEED", "1"))  # tests only
notes = []


def say(text): print(text, flush=True)
def rest(seconds): time.sleep(seconds * SPEED)
def norm(text): return unicodedata.normalize("NFC", text or "").strip()
def stop(text): sys.exit("\nSTOPPED: " + text)


def find_adb():
    spots = [shutil.which("adb"), Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk/platform-tools/adb.exe",
             Path(os.environ.get("ANDROID_HOME", "")) / "platform-tools" / ("adb.exe" if os.name == "nt" else "adb"),
             "E:/Android/Sdk/platform-tools/adb.exe", Path.home() / "Library/Android/sdk/platform-tools/adb"]
    for spot in spots:
        if spot and Path(spot).is_file(): return str(spot)
    stop("adb was not found. Install Android platform-tools: https://developer.android.com/tools/releases/platform-tools")


ADB, SERIAL = None, []


def adb(*args, check=True, timeout=120):
    r = subprocess.run([ADB, *SERIAL, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    out = r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")
    if check and r.returncode: stop("adb %s failed: %s" % (args[0], out.strip()[:400]))
    return out


def shell(command, **kw): return adb("shell", command, **kw)


def pick_phone():
    global SERIAL
    for attempt in range(20):
        rows = [l.split() for l in adb("devices").splitlines()[1:] if len(l.split()) >= 2]
        ready = [r[0] for r in rows if r[1] == "device" and not r[0].startswith("emulator-")]
        if len(ready) > 1: stop("More than one phone is connected. Unplug the others.")
        if ready:
            SERIAL = ["-s", ready[0]]
            return
        if attempt == 0: say("Waiting for the phone. Unlock it and tap Allow on the USB debugging message.")
        rest(3)
    stop("No phone was found. Check the cable and USB debugging.")


def install():
    here = [Path.cwd(), Path(__file__).resolve().parent]
    apk = next((p for d in here for p in [d / "frontend/download/protishruti.apk"] if p.is_file()), None)
    if not apk:
        say("Downloading the app from the project's GitHub...")
        apk = OUT / "protishruti.apk"
        urllib.request.urlretrieve(APK_URL, str(apk))
    if hashlib.sha256(apk.read_bytes()).hexdigest() != APK_SHA:
        notes.append("The APK is not version 0.1.1 from commit f8ea5d7, so it was not installed.")
        if apk.parent == OUT: apk.unlink()
    else:
        out = adb("install", "-r", str(apk), check=False, timeout=240)
        if apk.parent == OUT: apk.unlink()
        if "Success" not in out: notes.append("Install was refused (%s). Used the version already on the phone." % out.strip()[-120:])
    if PKG not in shell("pm list packages " + PKG): stop("The app is not on the phone. Allow 'Install via USB' in Developer options and run again.")


def wake_server():
    say("Waking the free server (up to 2 minutes)...")
    end = time.time() + 120
    while time.time() < end:
        try:
            with urllib.request.urlopen(SITE + "/health", timeout=60) as r:
                if r.status == 200: return
        except Exception: rest(3)
    notes.append("The server did not answer. The fee and result screens may be missing.")


class Box:
    def __init__(self, node):
        self.text, self.desc, self.cls = norm(node.get("text")), norm(node.get("content-desc")), node.get("class", "")
        self.x1, self.y1, self.x2, self.y2 = map(int, re.findall(r"-?\d+", node.get("bounds", "[0,0][0,0]")))


def look():
    for _ in range(4):
        shell("uiautomator dump %sui.xml" % TMP, check=False)
        raw = shell("cat %sui.xml" % TMP, check=False)
        at = raw.find("<?xml")
        shell("rm -f %sui.xml" % TMP, check=False)
        if at >= 0:
            try: return [Box(n) for n in ET.fromstring(raw[at:raw.rfind(">") + 1].encode("utf-8")).iter("node")]
            except ET.ParseError: pass
        rest(1)
    return []


def seen(text, part=False, boxes=None):
    want = norm(text)
    for b in look() if boxes is None else boxes:
        if b.y2 > b.y1 and any((want in t) if part else (want == t) for t in (b.text, b.desc)): return b


def size():
    return tuple(map(int, re.findall(r"(\d+)x(\d+)", shell("wm size"))[-1]))


def tap(b): shell("input tap %d %d" % ((b.x1 + b.x2) // 2, (b.y1 + b.y2) // 2))


def swipe(amount=0.35, ms=1100):  # positive: the page moves up
    w, h = size()
    a, z = (0.72, 0.72 - amount) if amount > 0 else (0.35, 0.35 - amount)
    shell("input swipe %d %d %d %d %d" % (w // 2, h * a, w // 2, h * z, ms))
    rest(0.9)


def wait_for(text, seconds=20, part=False):
    end = time.time() + seconds * SPEED
    while True:
        b = seen(text, part)
        if b or time.time() > end: return b
        rest(1)


def scroll_to(text, part=False, tries=9):
    h = size()[1]
    for _ in range(tries):
        b = seen(text, part)
        if b and b.y1 > h * 0.1 and b.y2 < h * 0.88: return b
        swipe(0.3)
    return seen(text, part)


def hide_keyboard():
    if "mInputShown=true" in shell("dumpsys input_method", check=False): shell("input keyevent 4"); rest(1)


def in_app(): return PKG in shell("dumpsys activity activities | grep -E 'ResumedActivity|mFocusedApp'", check=False)


def fresh_start():
    shell("am force-stop " + PKG)
    shell("am start -W -n %s/.MainActivity" % PKG)
    rest(2)
    if not in_app(): stop("The app did not open. Is the phone unlocked?")
    if seen("প্রোটোটাইপ") and not seen("হোম"):  # first-run notice
        b = scroll_to("বুঝেছি, শুরু করুন")
        if b: tap(b); rest(2)


class Clip:
    def __init__(self, name): self.name = name
    def __enter__(self):
        self.p = subprocess.Popen([ADB, *SERIAL, "shell", "screenrecord --bit-rate 16000000 --time-limit 170 %s%s.mp4" % (TMP, self.name)],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        rest(1.5)
        return self
    def __exit__(self, *error):
        shell("pkill -2 screenrecord", check=False)  # lets the phone finish the file
        try: self.p.wait(15)
        except subprocess.TimeoutExpired: self.p.kill()
        rest(1)
        adb("pull", "%s%s.mp4" % (TMP, self.name), str(OUT / (self.name + ".mp4")), check=False)
        shell("rm -f %s%s.mp4" % (TMP, self.name), check=False)


def picture(name):
    shell("screencap -p %sshot.png" % TMP)
    adb("pull", TMP + "shot.png", str(OUT / (name + ".png")))
    shell("rm -f %sshot.png" % TMP)


def film_home():
    say("1/3  Home screen")
    fresh_start()
    with Clip("app-home"):
        rest(1.5); picture("app-home")
        for _ in range(4): swipe(0.3)
        rest(1)
        for _ in range(4): swipe(-0.3, 700)
        rest(1)


def film_fees():
    say("2/3  Fee calculator")
    fresh_start()
    row = scroll_to("খরচের হিসাব")
    if not row: notes.append("Fee row was not found."); return
    with Clip("app-fees"):
        rest(1); tap(row)
        field = wait_for("মোট কত টাকা চাওয়া হয়েছে বা দিয়েছেন?", 25, part=True)
        if not field: notes.append("The fee table did not load."); return
        edit = next((b for b in look() if b.cls.endswith("EditText")), field)
        rest(1); tap(edit); rest(1)
        for digit in "450000": shell("input text " + digit); rest(0.12)
        rest(0.6); hide_keyboard()
        if not scroll_to("সীমার চেয়ে", part=True): notes.append("The over-the-cap line was not found.")
        rest(2.5); picture("app-fees")


def attach_visa():
    """Not recorded: the phone's file list can show private file names."""
    b = scroll_to("PDF বা ফাইল দিন")
    if not b: return False
    tap(b); rest(3)
    name = seen("specimen_visa.json", part=True)
    for _ in range(3):
        if name: break
        swipe(0.3); name = seen("specimen_visa.json", part=True)
    if not name:
        say("     Please pick Download > specimen_visa.json on the phone (60 seconds). This part is not recorded.")
        end = time.time() + 60 * SPEED
        while time.time() < end and not in_app(): rest(2)
    else:
        tap(name); rest(2.5)
        if not in_app():
            done = seen("Select") or seen("SELECT") or seen("Open") or seen("OPEN") or seen("নির্বাচন করুন")
            if done: tap(done); rest(2)
    for _ in range(3):
        if in_app(): break
        shell("input keyevent 4"); rest(1.5)
    return visa_attached()


def visa_attached():
    """Exact match: the app's own help text also contains the words "নমুনা .json"."""
    if seen("নমুনা .json"): return True
    swipe(-0.3)
    return bool(scroll_to("নমুনা .json", tries=4))


def visa_link():
    """The phone's own link to the sample visa, so it can be shared without opening the file list."""
    out = shell("content query --uri content://media/external/file --projection _id --where \"_data='%s'\"" %
                VISA_ON_PHONE.replace("/sdcard/", "/storage/emulated/0/"), check=False)
    found = re.search(r"_id=(\d+)", out)
    return "content://media/external/file/" + found.group(1) if found else None


def film_check():
    say("3/3  Checking a promise")
    fresh_start()
    script = OUT / "share.sh"
    link = visa_link()
    visa = "-d %s --eu android.intent.extra.STREAM %s --grant-read-uri-permission" % (link, link) if link else ""
    script.write_bytes(("am start -a android.intent.action.SEND -t text/plain -n %s/.MainActivity --es android.intent.extra.TEXT '%s' %s\n" % (PKG, PROMISE, visa)).encode("utf-8"))
    adb("push", str(script), TMP + "share.sh"); script.unlink()
    shell("sh %sshare.sh; rm -f %sshare.sh" % (TMP, TMP))
    add = wait_for("যাচাইয়ে যোগ করুন", 15) or scroll_to("যাচাইয়ে যোগ করুন")
    if not add: notes.append("The sample promise could not be shared into the app."); return
    tap(add); rest(2)
    if not visa_attached() and not attach_visa(): notes.append("The sample visa was not attached, so driver and loader will not appear.")
    for _ in range(5): swipe(-0.45, 400)
    with Clip("app-check"):
        rest(1.5); picture("app-check")
        if scroll_to("নমুনা .json"): rest(1.5); picture("app-visa")
        go = scroll_to("যাচাই করুন", tries=12)
        if not go: notes.append("The check button was not found."); return
        rest(0.8); tap(go); rest(1.5)
        if seen("আমি রাজি"):
            say("     >>> On the phone: read the consent message and tap 'আমি রাজি' if you agree. Waiting 90 seconds.")
            end = time.time() + 90 * SPEED
            while time.time() < end and seen("আমি রাজি"): rest(1)
        if not wait_for("অমিল পাওয়া গেছে", 75, part=True): notes.append("No result appeared. See app-check.mp4."); return
    with Clip("app-result"):
        rest(1.5); picture("app-result")
        if scroll_to("loader", part=True): rest(2); picture("app-mismatch")
        if scroll_to("450,000", part=True): rest(2); picture("app-overpaid")
        rest(1)


def main():
    global ADB
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"): s.reconfigure(encoding="utf-8", errors="replace")
    ADB = find_adb()
    OUT.mkdir(exist_ok=True)
    pick_phone(); install(); wake_server()
    zen = shell("settings get global zen_mode", check=False).strip()
    awake = shell("settings get global stay_on_while_plugged_in", check=False).strip()
    had_visa = "yes" in shell("[ -e %s ] && echo yes" % VISA_ON_PHONE, check=False)
    try:
        if zen == "0": shell("cmd notification set_dnd priority", check=False)
        shell("svc power stayon usb", check=False)
        shell("input keyevent KEYCODE_WAKEUP")
        if not had_visa:
            sample = OUT / "specimen_visa.json"
            sample.write_text(json.dumps(VISA, indent=2), encoding="utf-8")
            adb("push", str(sample), VISA_ON_PHONE); sample.unlink()
            shell("am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d file://" + VISA_ON_PHONE, check=False)
        films = {"home": film_home, "fees": film_fees, "check": film_check}
        for name in [a for a in sys.argv[1:] if a in films] or films: films[name]()  # e.g. "check" records only that part
    finally:
        if zen == "0": shell("cmd notification set_dnd off", check=False)
        if awake.isdigit(): shell("settings put global stay_on_while_plugged_in " + awake, check=False)
        if not had_visa: shell("rm -f " + VISA_ON_PHONE, check=False)
    files = sorted(p for p in OUT.iterdir() if p.suffix in (".mp4", ".png") and p.stat().st_size)
    with zipfile.ZipFile("promo-captures.zip", "w") as z:
        for p in files: z.write(str(p), p.name)
    say("\nDone. %d files in %s" % (len(files), Path("promo-captures.zip").resolve()))
    for n in notes: say("Note: " + n)


if __name__ == "__main__": main()
