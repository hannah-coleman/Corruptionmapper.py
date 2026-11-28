#!/usr/bin/env python3
"""Initialize and launch Signal Ledger on an available loopback port."""
from __future__ import annotations

import argparse
import json
import os
import re
import socket
import threading
import webbrowser
from datetime import datetime, timezone
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

from casefile_db import import_case
import config
from server import SignalLedgerHandler
import web_security

PROJECT_ROOT = config.PROJECT_ROOT
available_port = config.available_port


def new_case(path: Path, title: str, places: list[str]) -> None:
    """Write an empty casefile (no sample data) so a new user can start from a clean slate."""
    template = json.loads((PROJECT_ROOT / "casefile.example.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    case_id = "case-" + (re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "new") + "-" + now.strftime("%Y%m%d")
    case = {key: template[key] for key in ("schema_version", "governance") if key in template}
    case.update({"case_id": case_id, "title": title, "jurisdiction": places, "scope": {"start": None, "end": None, "agencies": [], "record_types": []},
                 "technical_lenses": [], "logos": [],
                 "entities": [], "relationships": [], "observations": [], "sources": [], "requests": [], "discrepancies": [],
                 "audit_log": [{"id": "audit-001", "action": "case-created", "actor": "", "timestamp": now.isoformat(), "object_id": case_id, "reason": "", "previous_version": None}]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(case, indent=2), encoding="utf-8")


def main() -> int:
    defaults = config.load_config()
    parser = argparse.ArgumentParser(description="Launch a local Signal Ledger casefile.")
    parser.add_argument("--casefile", type=Path, default=defaults.casefile)
    parser.add_argument("--database", type=Path, default=defaults.database)
    parser.add_argument("--port", type=int, default=defaults.port)
    parser.add_argument(
        "--allow-protected",
        action="store_true",
        default=defaults.allow_protected,
        help="Show restricted and counsel-protected evidence in this local session.",
    )
    parser.add_argument("--new-case", metavar="TITLE", help="Create an empty casefile with this title, then start.")
    parser.add_argument("--places", default="", help="Comma-separated places the case covers, used with --new-case.")
    parser.add_argument("--demo", action="store_true", help="Seed and launch the 100%% synthetic beta demo dataset (never overwrites real evidence).")
    parser.add_argument("--public-web", action="store_true", help="Bind 0.0.0.0 for cloud/online hosting serving public records (falls back to synthetic demo if no casefile is present).")
    parser.add_argument("--open", action="store_true", help="Automatically open Signal Ledger in the default web browser on startup.")
    args = parser.parse_args()
    evidence_dir = defaults.evidence_dir
    if args.public_web:
        os.environ.setdefault("SIGNAL_LEDGER_ALLOW_ANY_HOST", "1")
        if not args.casefile.is_file() and not args.new_case:
            args.demo = True
    if args.demo:
        import beta_demo
        if not evidence_dir.exists() or beta_demo.is_demo_directory(evidence_dir):
            beta_demo.seed_beta_demo(evidence_dir)
        else:
            workspace = PROJECT_ROOT / "beta-workspace"
            evidence_dir = workspace / "evidence"
            beta_demo.seed_beta_demo(evidence_dir)
            for name in ("source_registry.json", "targets.txt", "casefile.example.json"):
                link = workspace / name
                if not link.exists():
                    link.symlink_to(PROJECT_ROOT / name)
            os.chdir(workspace)
        args.casefile = evidence_dir / "casefile.json"
        args.database = evidence_dir / "signal-ledger.sqlite"
        print(f"Loaded synthetic beta demo workspace at {evidence_dir}")
    if args.new_case:
        if args.casefile.exists():
            parser.error(f"{args.casefile} already exists; refusing to overwrite it.")
        new_case(args.casefile, args.new_case.strip(), [p.strip() for p in args.places.split(",") if p.strip()])
        print(f"Created {args.casefile}")
    if not args.casefile.is_file():
        parser.error(
            f"Casefile not found: {args.casefile}. Create one with: "
            "python3 run_local.py --new-case \"My case title\" --places \"Town, County, State\"  "
            "(do not use the example casefile as real evidence)."
        )
    args.database.parent.mkdir(parents=True, exist_ok=True)
    import_case(args.database, args.casefile)
    port = int(os.environ.get("PORT", "")) if (args.public_web and os.environ.get("PORT", "").isdigit()) else available_port(args.port)
    bind_host = "0.0.0.0" if args.public_web else "127.0.0.1"
    SignalLedgerHandler.database = args.database
    SignalLedgerHandler.port = port
    SignalLedgerHandler.evidence_dir = evidence_dir
    SignalLedgerHandler.registry = PROJECT_ROOT / "source_registry.json"
    SignalLedgerHandler.search_database = evidence_dir / "search.sqlite"
    SignalLedgerHandler.targets = PROJECT_ROOT / "targets.txt"
    SignalLedgerHandler.visible_levels = (
        web_security.PUBLIC_LEVELS if (args.public_web or not args.allow_protected) else web_security.ALL_LEVELS
    )
    SignalLedgerHandler.runtime_mode = "demo" if args.demo else ("hosted-public-web" if args.public_web else "local")
    handler = partial(SignalLedgerHandler, directory=str(PROJECT_ROOT))
    server = ThreadingHTTPServer((bind_host, port), handler)
    url = f"http://{bind_host}:{port}/start.html"
    print(f"Signal Ledger running at {url}")
    if args.public_web:
        print("Public-web mode: serving public records only.")
    else:
        print("Access is limited to this computer. Do not expose this server to the network.")
    if args.allow_protected:
        print("Restricted and counsel-protected evidence is visible in this session.")
    else:
        print("Protected evidence is hidden. Restart with --allow-protected to review it.")
    print("Press Ctrl-C to stop.")
    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
