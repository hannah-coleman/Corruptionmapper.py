"""Centralized configuration and environment overrides for Signal Ledger.

Allows clean local execution, custom workspace directories, and environment-based configuration
without hardcoded path assumptions.
"""
from __future__ import annotations

import os
import socket
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_PORT = 8000


def available_port(start: int = DEFAULT_PORT) -> int:
    """Return the first available loopback port in [start, start + 20)."""
    for port in range(start, start + 20):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise OSError("No available local port found in the requested range.")


@dataclass(frozen=True)
class WorkspaceConfig:
    host: str
    port: int
    evidence_dir: Path
    casefile: Path
    database: Path
    search_database: Path
    ledger_database: Path
    registry: Path
    targets: Path
    allow_protected: bool
    page_size: int


def load_config(
    *,
    port: int | None = None,
    evidence_dir: Path | str | None = None,
    casefile: Path | str | None = None,
    database: Path | str | None = None,
    allow_protected: bool | None = None,
) -> WorkspaceConfig:
    """Resolve configuration from explicit arguments, environment variables, or project-relative defaults."""
    env_ev = os.environ.get("SIGNAL_LEDGER_EVIDENCE_DIR", "").strip()
    resolved_ev = Path(evidence_dir) if evidence_dir else (Path(env_ev) if env_ev else PROJECT_ROOT / "evidence")

    env_case = os.environ.get("SIGNAL_LEDGER_CASEFILE", "").strip()
    resolved_case = Path(casefile) if casefile else (Path(env_case) if env_case else resolved_ev / "casefile.json")

    env_db = os.environ.get("SIGNAL_LEDGER_DB", "").strip()
    resolved_db = Path(database) if database else (Path(env_db) if env_db else resolved_ev / "signal-ledger.sqlite")

    env_port = os.environ.get("SIGNAL_LEDGER_PORT", "").strip()
    resolved_port = int(port) if port is not None else (int(env_port) if env_port.isdigit() else 8000)

    env_prot = os.environ.get("SIGNAL_LEDGER_ALLOW_PROTECTED", "").strip().lower() in {"1", "true", "yes"}
    resolved_prot = bool(allow_protected) if allow_protected is not None else env_prot

    env_page = os.environ.get("SIGNAL_LEDGER_PAGE_SIZE", "").strip()
    resolved_page = int(env_page) if env_page.isdigit() and 1 <= int(env_page) <= 200 else 40

    return WorkspaceConfig(
        host="127.0.0.1",
        port=resolved_port,
        evidence_dir=resolved_ev,
        casefile=resolved_case,
        database=resolved_db,
        search_database=resolved_ev / "search.sqlite",
        ledger_database=resolved_ev / "ledger.sqlite",
        registry=PROJECT_ROOT / "source_registry.json",
        targets=PROJECT_ROOT / "targets.txt",
        allow_protected=resolved_prot,
        page_size=resolved_page,
    )
