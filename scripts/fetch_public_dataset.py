#!/usr/bin/env python3
"""Fetch and unpack the public evidence dataset from a GitHub Release/Pre-Release if missing."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = PROJECT_ROOT / "evidence"
RELEASES_API = "https://api.github.com/repos/hannah-coleman/Corruptionmapper.py/releases"
DEFAULT_ASSET_NAME = "signal-ledger-beta.zip"


def _find_release_asset_url() -> str:
    explicit = os.environ.get("SIGNAL_LEDGER_DATA_URL", "").strip()
    if explicit:
        return explicit
    req = urllib.request.Request(
        RELEASES_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "SignalLedgerBuild/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        releases = json.loads(resp.read().decode("utf-8"))
    for release in releases:
        if release.get("draft"):
            continue
        for asset in release.get("assets", []):
            if asset.get("name") == DEFAULT_ASSET_NAME and asset.get("browser_download_url"):
                return str(asset["browser_download_url"])
    return ""


def unpack_evidence_from_zip(zip_path: Path, target_evidence_dir: Path) -> int:
    """Safely extract only evidence/ members from a release archive into target_evidence_dir."""
    target_root = target_evidence_dir.resolve()
    target_root.mkdir(parents=True, exist_ok=True)
    extracted = 0
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            parts = Path(info.filename).parts
            if len(parts) >= 2 and parts[0] == "signal-ledger-beta" and parts[1] == "evidence":
                rel = Path(*parts[2:])
            elif len(parts) >= 1 and parts[0] == "evidence":
                rel = Path(*parts[1:])
            else:
                continue
            if not rel.parts:
                continue
            dest = (target_root / rel).resolve()
            if target_root not in dest.parents:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, dest.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted += 1
    return extracted


def main() -> int:
    if (EVIDENCE_DIR / "casefile.json").is_file():
        print(f"Public dataset already present at {EVIDENCE_DIR}")
        return 0
    try:
        url = _find_release_asset_url()
        if not url:
            print("No SIGNAL_LEDGER_DATA_URL or GitHub release asset found; --public-web will fall back to synthetic demo.")
            return 0
        print(f"Downloading public dataset archive from {url} ...")
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tmp:
            tmp_path = Path(tmp.name)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SignalLedgerBuild/1.0"})
            with urllib.request.urlopen(req, timeout=120) as resp, tmp_path.open("wb") as out:
                shutil.copyfileobj(resp, out)
            count = unpack_evidence_from_zip(tmp_path, EVIDENCE_DIR)
            print(f"Unpacked {count} files into {EVIDENCE_DIR}")
        finally:
            tmp_path.unlink(missing_ok=True)
    except Exception as exc:
        print(f"Warning: could not fetch public dataset ({exc}); --public-web will fall back to synthetic demo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
