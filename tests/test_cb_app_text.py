"""The Android app's bundled text must be the website's text (same check as ContentTest.kt, without Gradle)."""
import json
import re

from app import config


def _strings(x, key=None):
    if key == "_note":
        return
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(v, k)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)
    elif isinstance(x, str):
        yield x


def test_app_text_is_on_the_website():
    html = (config.ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    body = html.split("<body>", 1)[1].replace("&lt;", "<").replace("&amp;", "&")
    sq = lambda s: re.sub(r"\s+", "", s)  # noqa: E731
    no_en = re.sub(r'<span class="en"[^>]*>.*?</span>', "", body)
    plain = sq(re.sub(r"<[^>]+>", "", no_en)) + sq(body)
    content = json.loads((config.ROOT / "android/app/src/main/assets/content.json").read_text(encoding="utf-8"))
    assert [s for s in _strings(content) if sq(s) not in plain] == []


def test_new_texts_never_promise_safety():
    html = (config.ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert "রেকর্ড বদলানো যায় না" not in html and "পরিবর্তন করলে ধরা পড়ে" in html


def test_the_apps_own_consent_text_is_the_servers():
    from app import privacy
    words = (config.ROOT / "android/app/src/main/java/com/protishruti/app/data/Words.kt").read_text(encoding="utf-8")
    assert f'Consent(true, "{privacy.CONSENT_VERSION}", "{privacy.WEB_CONSENT_BN}")' in words
