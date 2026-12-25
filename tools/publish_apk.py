"""Put a built Android APK on the website: copies it to frontend/download and writes its version, size and SHA-256.

    cd android && ./gradlew assemblePreview && cd ..
    python tools/publish_apk.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILT = ROOT / "android" / "app" / "build" / "outputs" / "apk" / "preview"
LIVE = b"https://protishruti.onrender.com"
OUT = ROOT / "frontend" / "download"


def main(folder: Path = BUILT) -> None:
    meta = json.loads((folder / "output-metadata.json").read_text(encoding="utf-8"))
    item = meta["elements"][0]
    apk = folder / item["outputFile"]
    data = apk.read_bytes()
    with zipfile.ZipFile(apk) as z:
        if not any(LIVE in z.read(n) for n in z.namelist() if n.endswith(".dex")):
            sys.exit("This APK does not call the live server. Build it without -PserverUrl.")
    OUT.mkdir(exist_ok=True)
    shutil.copyfile(apk, OUT / "protishruti.apk")
    info = {"version": item["versionName"], "android": "7", "size_mb": round(len(data) / 1e6, 1), "sha256": hashlib.sha256(data).hexdigest()}
    (OUT / "app.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print("frontend/download/protishruti.apk", info)


if __name__ == "__main__":
    main()
