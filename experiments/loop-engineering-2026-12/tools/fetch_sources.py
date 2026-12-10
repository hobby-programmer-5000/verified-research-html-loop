#!/usr/bin/env python3
"""Download or rebuild the third-party files listed in sources_manifest.json and check their SHA-256.

These files (spec chapters, a scanned paper, blog posts, upstream source files, the Guava jar) are what the
evidence ledgers quote. This repository does not redistribute them. Run from anywhere:

    python3 tools/fetch_sources.py            # fetch what is missing, then verify everything
    python3 tools/fetch_sources.py --check    # verify only, fetch nothing
    python3 tools/fetch_sources.py --force    # re-fetch every file

Exit 0 when every file is present with the recorded SHA-256, 1 otherwise. Upstream main/master files drift; on a
mismatch the report prints the git blob id to look up with `git log --all --find-object=<id> -- <path>`.
Needs Python 3.10+, and `pdftotext` (poppler) and `diff` on PATH for the two rebuilt kinds that use them.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import io
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = Path(__file__).resolve().with_name("sources_manifest.json")
UA = "loop-engineering-experiments/1.0 (source fetcher)"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def html_text(raw: str, strip_script_style: bool) -> str:
    if strip_script_style:
        raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw)))


def build(entry: dict) -> bytes:
    m = entry["method"]
    if m == "download":
        return download(entry["url"])
    if m == "jar_member":
        with zipfile.ZipFile(io.BytesIO(download(entry["url"]))) as z:
            return z.read(entry["member"])
    if m == "html_text":
        raw = (ROOT / entry["from"]).read_text(encoding="utf-8", errors="replace")
        return html_text(raw, entry["strip_script_style"]).encode("utf-8")
    if m == "pdftotext":
        exe = shutil.which("pdftotext")
        if not exe:
            raise RuntimeError("pdftotext not on PATH (install poppler)")
        p = subprocess.run([exe, *entry["args"], str(ROOT / entry["from"]), "-"], capture_output=True, check=True)
        return p.stdout
    if m == "diff":
        exe = shutil.which("diff")
        if not exe:
            raise RuntimeError("diff not on PATH")
        p = subprocess.run([exe, str(ROOT / entry["a"]), str(ROOT / entry["b"])], capture_output=True)
        if p.returncode not in (0, 1):
            raise RuntimeError(p.stderr.decode(errors="replace"))
        return p.stdout
    if m == "copy_of":
        return (ROOT / entry["from"]).read_bytes()
    raise ValueError(f"unknown method {m}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="verify only")
    ap.add_argument("--force", action="store_true", help="re-fetch every file")
    a = ap.parse_args()
    files = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]
    bad = 0
    for e in files:  # manifest order: downloads, then files rebuilt from them
        path = ROOT / e["path"]
        if not a.check and (a.force or not path.exists()):
            try:
                data = build(e)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            except Exception as exc:  # report and keep going: one blocked host should not hide the others
                print(f"FETCH-FAIL {e['path']}: {exc}")
                bad += 1
                continue
        if not path.exists():
            print(f"MISSING    {e['path']}")
            bad += 1
        elif sha256(path) != e["sha256"]:
            print(f"SHA-DIFF   {e['path']} (expected {e['sha256'][:12]}..., git blob {e['git_blob_sha1']})"
                  + (f"  note: {e['note']}" if e.get("note") else ""))
            bad += 1
        else:
            print(f"OK         {e['path']}")
    print(f"{len(files) - bad}/{len(files)} files match the manifest")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
