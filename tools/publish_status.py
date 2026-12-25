"""After tools/update_check.py: tell the site, and open a pull request for any change.

    python tools/publish_status.py             push status.json; open or update the pull request
    python tools/publish_status.py --dry-run   only print what would happen

Needs git with push rights to the repository, and the GitHub program "gh" signed in for the pull request.
- status.json goes to the branch `status` (one file, nothing else). The site reads it from
  https://raw.githubusercontent.com/<owner>/<repo>/status/status.json (OFFICIAL_STATUS_URL).
- a change goes to the branch `official-update` as the proposed new copy, with old and new side by side
  in the pull request. It is never merged by a program: a person reads and merges, and that is the approval.
- a page that could not be read for 3 days gets one issue.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools import law_ingest as li, update_check as uc  # noqa: E402

DRY = False
BRANCH = "official-update"
BOT = ["-c", "user.name=protishruti-check", "-c", "user.email=protishruti-check@users.noreply.github.com"]


def sh(*cmd: str, cwd: Path = ROOT, check: bool = True, write: bool = True) -> str:
    if DRY and write:
        print("would run:", " ".join(cmd)[:200])
        return ""
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        raise SystemExit(f"{' '.join(cmd[:4])} failed: {r.stderr.strip()[:400]}")
    return r.stdout.strip()


def push_status() -> None:
    """One commit on the `status` branch, made in a temporary folder so the working copy is not touched."""
    with tempfile.TemporaryDirectory() as tmp:
        wt = Path(tmp) / "status"
        have = sh("git", "ls-remote", "--heads", "origin", "status", write=False)
        if have:
            sh("git", "fetch", "--depth", "1", "origin", "status")
            sh("git", "worktree", "add", "--detach", str(wt), "FETCH_HEAD")
        else:
            sh("git", "worktree", "add", "--detach", str(wt), "HEAD")
        if DRY:
            print("would push status.json to the branch status")
            return
        try:
            if not have:
                sh("git", "checkout", "--orphan", "status-new", cwd=wt)
                sh("git", "rm", "-rfq", "--cached", ".", cwd=wt)
            (wt / "status.json").write_text(uc.STATUS.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
            sh("git", "add", "-f", "status.json", cwd=wt)
            sh("git", *BOT, "commit", "-q", "--allow-empty", "-m", "Daily check of official pages", cwd=wt)
            sh("git", "push", "origin", "HEAD:refs/heads/status", cwd=wt)
            print("status.json pushed to the branch status")
        finally:
            sh("git", "worktree", "remove", "--force", str(wt), check=False)
            sh("git", "branch", "-D", "status-new", check=False)


def cell(text: str) -> str:
    t = text.replace("|", "\\|").replace("<", "&lt;").replace("@", "@\u200b")
    return re.sub(r"([০-৯0-9][০-৯0-9,.]*)", r"**\1**", t).replace("\n", "<br>") or "—"


def pr_body(status: dict) -> str:
    out = ["The daily check found changes on official pages. **Merging this pull request is the approval**, so please read the official page first.",
           "Changed fees, penalties, deadlines and section numbers must be compared by a person.", ""]
    for p in status["pending"]:
        out += [f"### {p['title']}", f"Official page: {p['url']}", f"Found: {p['detected_at']}"]
        if p["kind"] != "new_notice":
            out += ["", "| Approved copy | Page now |", "| --- | --- |", f"| {cell(p['old'])} | {cell(p['new'])} |"]
            if p["figures"]:
                out.append(f"\nFigures that differ: {', '.join(p['figures'])}")
        else:
            out.append("New notice. If it changes a fee or a rule, update the figures by hand in this branch before merging.")
        if p["uses"]:
            out.append("Also read: " + "; ".join(p["uses"]))
        out.append("")
    out.append("After merging, run `python tools/draft_passages.py` and `python tools/build_fees.py`, then the tests.")
    return "\n".join(out)


def open_pull_request(status: dict) -> None:
    prop = uc.PROPOSED / "proposals.json"
    if not status["pending"] or not prop.exists():
        print("no change to propose")
        return
    data = json.loads(prop.read_text(encoding="utf-8"))
    base = sh("git", "rev-parse", "--abbrev-ref", "origin/HEAD", check=False, write=False).split("/")[-1] or "main"
    with tempfile.TemporaryDirectory() as tmp:
        wt = Path(tmp) / "update"
        sh("git", "fetch", "origin", base)
        sh("git", "worktree", "add", "-B", BRANCH, str(wt), f"origin/{base}")
        if DRY:
            print(pr_body(status))
            return
        try:
            off = wt / "data" / "official"
            for no, rec in data["sections"].items():
                li.write_json(off / "laws" / uc.ACT / f"{no}.json", rec)
            approved = uc.read_json(off / "approved.json", {"pages": {}, "links": []})
            approved["pages"].update(data["pages"])
            known = {uc.link_key(x["url"]) for x in approved["links"]}
            approved["links"] += [x for x in data["links"] if uc.link_key(x["url"]) not in known]
            li.write_json(off / "approved.json", approved)
            sh("git", "add", "data/official", cwd=wt)
            if not sh("git", "status", "--porcelain", cwd=wt):
                print("the proposal is already in the main branch")
                return
            sh("git", *BOT, "commit", "-q", "-m", "Official pages changed: needs a person's approval", cwd=wt)
            sh("git", "push", "--force", "origin", f"HEAD:refs/heads/{BRANCH}", cwd=wt)
        finally:
            sh("git", "worktree", "remove", "--force", str(wt), check=False)
    body = Path(tempfile.gettempdir()) / "protishruti-pr.md"
    body.write_text(pr_body(status)[:60000], encoding="utf-8")
    title = f"Official pages changed: {len(status['pending'])} to approve"
    if sh("gh", "pr", "list", "--head", BRANCH, "--state", "open", "--json", "number", "--jq", ".[].number", write=False):
        sh("gh", "pr", "edit", BRANCH, "--title", title, "--body-file", str(body))
    else:
        print(sh("gh", "pr", "create", "--base", base, "--head", BRANCH, "--title", title, "--body-file", str(body)))


def report_unreachable(status: dict) -> None:
    down = {k: v for k, v in status["sources"].items() if v["fail_days"] >= 3}
    if not down:
        return
    title = "Official pages cannot be read"
    if sh("gh", "issue", "list", "--state", "open", "--search", f'"{title}" in:title', "--json", "number", "--jq", ".[].number", write=False):
        print("an issue about unreadable pages is already open")
        return
    lines = "\n".join(f"- {v['title']}: {v['url']} ({v['fail_days']} days, {v['error']})" for k, v in down.items())
    sh("gh", "issue", "create", "--title", title, "--body", f"Not readable for 3 days or more. The approved copies stay in use.\n\n{lines}\n\nIf the site blocks GitHub, run the check on a computer in Bangladesh (see DEPLOY.md).")


def main() -> int:
    global DRY
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    DRY = ap.parse_args().dry_run
    status = json.loads(uc.STATUS.read_text(encoding="utf-8"))
    push_status()
    open_pull_request(status)
    report_unreachable(status)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
