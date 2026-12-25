#!/bin/sh
# One command for a computer in Bangladesh: check the official pages, then tell the site.
cd "$(dirname "$0")/.." || exit 1
if git fetch --depth 1 origin status; then git show FETCH_HEAD:status.json > data/official/status.json; fi
.venv/bin/python tools/update_check.py && .venv/bin/python tools/publish_status.py
