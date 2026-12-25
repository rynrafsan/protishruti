"""Old tests describe the app without the congress-build privacy settings and the calm reply, so they run with those off.
New tests (test_cb_*.py) run with the real defaults."""
import pytest

SETTINGS = ("CONSENT_REQUIRED", "IMAGE_MASKING", "RECORD_VAULT", "RATE_LIMITS", "WEBHOOK_SIGNATURE", "FEATURE_CALM_REPLY")


@pytest.fixture(autouse=True)
def privacy_settings(request, monkeypatch):
    if request.module.__name__.startswith("test_cb_"):
        return
    from app import config
    for name in SETTINGS:
        monkeypatch.setattr(config, name, False, raising=False)


@pytest.fixture(autouse=True)
def fresh_request_limits():
    """Each test starts with an empty request counter, so a flood in one test cannot block the next."""
    from app import main
    layer = main.app.middleware_stack
    while layer is not None:
        if hasattr(layer, "limiter"):
            layer.limiter._hits.clear()
        layer = getattr(layer, "app", None)
