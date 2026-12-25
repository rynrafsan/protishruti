@echo off
rem One command for a computer in Bangladesh: check the official pages, then tell the site.
cd /d "%~dp0.."
git fetch --depth 1 origin status && git show FETCH_HEAD:status.json > data\official\status.json
.venv\Scripts\python tools\update_check.py && .venv\Scripts\python tools\publish_status.py
