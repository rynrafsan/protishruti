# Progress of the congress build

Read this and `CLAUDE.md` first if your context was cleared. Plan: `MASTER_PROMPT.md`.

## State

| Phase | State |
|---|---|
| 0 Read the project | done, see `PROJECT_MAP.md` |

## Decisions

- The working tree had uncommitted work (Android app, chat split, server fixes). The tag `before-congress-build` is on the commit that was live (`141ab5b`); that work is the first commit on `congress-build`.
- "Sync to the website and the Android app" is read as: build every worker-facing feature in both. Nothing is pushed or deployed, as the master prompt says.
- Old tests run with the new consent, masking and vault settings off (`tests/conftest.py`), because they describe the behaviour without them. New tests (`test_cb_*.py`) use the real defaults.
