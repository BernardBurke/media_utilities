#!/usr/bin/env python3
"""Read-only smoke test for media_utilities (JellyfinClient + CLI scripts)."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from jellyfin_client import JellyfinClient

REPO_DIR = Path(__file__).resolve().parent
PY = sys.executable


def run_step(label, fn):
    try:
        detail = fn()
        msg = f"PASS  {label}"
        if detail:
            msg += f" — {detail}"
        print(msg)
        return True
    except Exception as exc:
        print(f"FAIL  {label} — {exc}", file=sys.stderr)
        return False


def check_env():
    url = os.getenv("JELLYFIN_URL", "").strip()
    key = os.getenv("JELLYFIN_API_KEY", "").strip()
    if not url or not key:
        raise RuntimeError("JELLYFIN_URL and/or JELLYFIN_API_KEY not set")
    return f"URL={url}"


def check_client_auth():
    client = JellyfinClient()
    user_id = client.admin_user_id
    return f"admin_user_id={user_id}"


def check_client_items():
    client = JellyfinClient()
    items = client.get_items(item_types="Movie,Series", fields="Tags,Path")
    return f"fetched {len(items)} Movie/Series item(s)"


def check_client_dto():
    client = JellyfinClient()
    items = client.get_items(item_types="Movie,Series", fields="Tags")
    if not items:
        return "skipped (no items returned)"
    first_id = items[0]["Id"]
    dto = client.get_item_dto(first_id)
    return f"DTO OK for '{dto.get('Name', first_id)}'"


def run_cli(args):
    proc = subprocess.run(
        [PY, *args],
        cwd=REPO_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(f"exit {proc.returncode}: {err[:200]}")
    return proc


def check_ping_cli():
    proc = run_cli(["jellyfin_ping.py"])
    last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else "ok"
    return last


def check_tags_export_and_find():
    with tempfile.TemporaryDirectory() as tmp:
        out_file = Path(tmp) / "tags_smoke.txt"
        run_cli(["jellyfin_tags.py", "export", "-o", str(out_file)])
        if not out_file.exists():
            raise RuntimeError("export did not create output file")
        tags = [l.strip() for l in out_file.read_text(encoding="utf-8").splitlines() if l.strip()]
        if tags:
            sample = tags[0][:12]
            proc = run_cli(["jellyfin_tags.py", "find", sample])
            match_count = len([l for l in proc.stdout.splitlines() if l.strip()])
            return f"exported {len(tags)} tags, find('{sample}') -> {match_count} path(s)"
        return "exported 0 tags (find skipped)"


def check_missing_cli():
    with tempfile.TemporaryDirectory() as tmp:
        # Empty temp dir verifies CLI arg parsing, API query, and diffing without scanning huge disks
        dummy = Path(tmp) / "smoke_dummy_movie.mkv"
        dummy.write_bytes(b"")
        proc = run_cli(["jellyfin_missing.py", tmp, "-v"])
        lines = [l.strip() for l in proc.stdout.splitlines() if l.strip()]
        if str(dummy) not in lines:
            raise RuntimeError(f"expected dummy file in missing output, got: {lines}")
        return "detected dummy missing file cleanly"


def main():
    checks = [
        ("env vars", check_env),
        ("JellyfinClient.admin_user_id", check_client_auth),
        ("JellyfinClient.get_items", check_client_items),
        ("JellyfinClient.get_item_dto", check_client_dto),
        ("CLI: jellyfin_ping.py", check_ping_cli),
        ("CLI: jellyfin_tags.py (export + find)", check_tags_export_and_find),
        ("CLI: jellyfin_missing.py", check_missing_cli),
    ]

    passed = sum(run_step(label, fn) for label, fn in checks)
    total = len(checks)
    print(f"\nSmoke test result: {passed}/{total} passed.")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()