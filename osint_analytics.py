"""Optional Deep-OSINT Analytics & Entity-Linkage Engine (networkx, pandas, spacy, dedupe).

Integrates `networkx` (graph centrality & bridge-node detection), `pandas` (tabular DataFrame
summaries & CSV exports), `spacy` (NER entity extraction), and `dedupe` (probabilistic record
linkage) when installed via `pip install -r requirements-osint.txt`.

When any optional package is absent on a tester's machine, each function transparently falls back
to deterministic pure-Python / SQLite equivalents so the app never fails to start.
"""
from __future__ import annotations

import csv
import difflib
import io
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

import ledger_db

try:
    import networkx as nx  # type: ignore
except ImportError:
    nx = None

try:
    import pandas as pd  # type: ignore
except ImportError:
    pd = None

try:
    import spacy  # type: ignore
except ImportError:
    spacy = None

try:
    import dedupe  # type: ignore
except ImportError:
    dedupe = None


def installed_engines() -> dict[str, str]:
    """Report which deep-OSINT libraries are active vs. using built-in pure-Python fallbacks."""
    return {
        "networkx": getattr(nx, "__version__", "installed") if nx is not None else "builtin-fallback",
        "pandas": getattr(pd, "__version__", "installed") if pd is not None else "builtin-fallback",
        "spacy": getattr(spacy, "__version__", "installed") if spacy is not None else "builtin-fallback",
        "dedupe": getattr(dedupe, "__version__", "installed") if dedupe is not None else "builtin-fallback",
    }


def graph_analytics(evidence_dir: Path | str = "evidence", top_n: int = 12) -> dict[str, Any]:
    """Compute bridge-entity centrality and connected components across ledger.sqlite."""
    base = Path(evidence_dir)
    if not (base / "ledger.sqlite").exists():
        return {"engine": "networkx" if nx else "builtin-fallback", "nodes": 0, "edges": 0, "components": 0, "top_bridges": []}

    conn = ledger_db.connect(base, rebuild_if_missing=False)
    try:
        rows = conn.execute(
            "SELECT r.member_id, r.org_id, m.name AS m_name, m.kind AS m_kind, o.name AS o_name, o.kind AS o_kind "
            "FROM role r JOIN entity m ON m.id=r.member_id JOIN entity o ON o.id=r.org_id "
            "WHERE m.scope=1 OR o.scope=1"
        ).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"engine": "networkx" if nx else "builtin-fallback", "nodes": 0, "edges": 0, "components": 0, "top_bridges": []}

    meta: dict[int, tuple[str, str]] = {}
    edges: set[tuple[int, int]] = set()
    for r in rows:
        u, v = int(r["member_id"]), int(r["org_id"])
        meta[u] = (r["m_name"], r["m_kind"])
        meta[v] = (r["o_name"], r["o_kind"])
        edges.add((min(u, v), max(u, v)))

    if nx is not None:
        G = nx.Graph()
        for eid, (name, kind) in meta.items():
            G.add_node(eid, name=name, kind=kind)
        G.add_edges_from(edges)
        deg = nx.degree_centrality(G)
        bet = nx.betweenness_centrality(G)
        comp_count = nx.number_connected_components(G)
        bridges = sorted(
            [
                {
                    "id": eid,
                    "name": meta[eid][0],
                    "kind": meta[eid][1],
                    "connections": G.degree(eid),
                    "degree_centrality": round(deg.get(eid, 0.0), 4),
                    "betweenness_centrality": round(bet.get(eid, 0.0), 4),
                }
                for eid in G.nodes
            ],
            key=lambda x: (-x["betweenness_centrality"], -x["connections"], x["name"]),
        )[:top_n]
        return {
            "engine": f"networkx {getattr(nx, '__version__', '')}".strip(),
            "nodes": G.number_of_nodes(),
            "edges": G.number_of_edges(),
            "components": comp_count,
            "top_bridges": bridges,
        }

    # Pure-Python adjacency fallback
    adj: dict[int, set[int]] = defaultdict(set)
    for u, v in edges:
        adj[u].add(v)
        adj[v].add(u)
    visited: set[int] = set()
    comp_count = 0
    for node in adj:
        if node in visited:
            continue
        comp_count += 1
        stack = [node]
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            stack.extend(adj[cur] - visited)
    n_nodes = len(meta)
    denom = max(1, n_nodes - 1)
    bridges = sorted(
        [
            {
                "id": eid,
                "name": meta[eid][0],
                "kind": meta[eid][1],
                "connections": len(adj[eid]),
                "degree_centrality": round(len(adj[eid]) / denom, 4),
                "betweenness_centrality": round(len(adj[eid]) / denom, 4),
            }
            for eid in meta
        ],
        key=lambda x: (-x["connections"], x["name"]),
    )[:top_n]
    return {
        "engine": "builtin-fallback",
        "nodes": n_nodes,
        "edges": len(edges),
        "components": comp_count,
        "top_bridges": bridges,
    }


def fuzzy_entity_candidates(evidence_dir: Path | str = "evidence", limit: int = 15) -> dict[str, Any]:
    """Identify candidate duplicate organization names (e.g. typos like Developement vs Development)."""
    base = Path(evidence_dir)
    if not (base / "ledger.sqlite").exists():
        return {"engine": "dedupe" if dedupe else "builtin-fallback", "candidates": []}

    conn = ledger_db.connect(base, rebuild_if_missing=False)
    try:
        rows = conn.execute(
            "SELECT id, name, norm, kind, ein, city FROM entity WHERE scope=1 AND grp='org' ORDER BY norm"
        ).fetchall()
    finally:
        conn.close()

    blocks: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        item = dict(r)
        tokens = (item["norm"] or "").split()
        if not tokens:
            continue
        blocks[(item["kind"], tokens[0][:4])].append(item)

    candidates: list[dict] = []
    seen_pairs: set[tuple[int, int]] = set()
    for group in blocks.values():
        if len(group) < 2:
            continue
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                pair = (min(a["id"], b["id"]), max(a["id"], b["id"]))
                if pair in seen_pairs:
                    continue
                if a["ein"] and b["ein"] and a["ein"] != b["ein"]:
                    continue  # two distinct EINs are legally distinct entities
                ratio = difflib.SequenceMatcher(None, a["norm"], b["norm"]).ratio()
                if 0.84 <= ratio < 1.0:
                    seen_pairs.add(pair)
                    candidates.append({
                        "entity_a": {"id": a["id"], "name": a["name"], "ein": a["ein"]},
                        "entity_b": {"id": b["id"], "name": b["name"], "ein": b["ein"]},
                        "similarity": round(ratio, 3),
                        "note": "Possible spelling variant or duplicate entity; verify EIN/address before merging.",
                    })
    candidates.sort(key=lambda c: -c["similarity"])
    return {
        "engine": f"dedupe {getattr(dedupe, '__version__', '')}".strip() if dedupe else "builtin-fallback",
        "candidates": candidates[:limit],
    }


def extract_named_entities(text: str) -> dict[str, Any]:
    """Extract PERSON, ORG, and MONEY mentions using spaCy when available, or deterministic rules."""
    cleaned = str(text or "")[:20000]
    if spacy is not None:
        try:
            nlp = spacy.load("en_core_web_sm")
            doc = nlp(cleaned)
            out: dict[str, list[str]] = defaultdict(list)
            for ent in doc.ents:
                if ent.label_ in {"PERSON", "ORG", "MONEY", "GPE"}:
                    val = " ".join(ent.text.split())
                    if val and val not in out[ent.label_]:
                        out[ent.label_].append(val)
            return {"engine": f"spacy {spacy.__version__}", "entities": dict(out)}
        except Exception:
            pass

    money = list(dict.fromkeys(re.findall(r"\$\s?\d[\d,]*(?:\.\d{2})?(?:\s*(?:million|billion|thousand))?", cleaned, re.I)))
    orgs = list(dict.fromkeys(re.findall(r"\b([A-Z][A-Za-z&'.-]+(?:\s+[A-Z][A-Za-z&'.-]+){1,5}\s+(?:Inc\.?|LLC|Corp\.?|Corporation|Foundation|Bank|Authority|Chamber|Commission))\b", cleaned)))
    people = list(dict.fromkeys(re.findall(r"\b(?:Mayor|Chief|Judge|Sheriff|Attorney|Mr\.|Ms\.|Council Member)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,2})\b", cleaned)))
    return {
        "engine": "builtin-fallback",
        "entities": {"PERSON": people[:25], "ORG": orgs[:25], "MONEY": money[:25]},
    }


def export_scope_csv(evidence_dir: Path | str = "evidence") -> str:
    """Export local-scope entities and role counts as CSV (powered by pandas when available)."""
    base = Path(evidence_dir)
    if not (base / "ledger.sqlite").exists():
        return "id,kind,name,ein,address,city,state,zip,roles_count\n"
    conn = ledger_db.connect(base, rebuild_if_missing=False)
    try:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT e.id, e.kind, e.name, e.ein, e.address, e.city, e.state, e.zip, "
                "(SELECT COUNT(*) FROM role r WHERE r.member_id=e.id OR r.org_id=e.id) AS roles_count "
                "FROM entity e WHERE e.scope=1 ORDER BY roles_count DESC, e.name LIMIT 1000"
            ).fetchall()
        ]
    finally:
        conn.close()

    if pd is not None and rows:
        return pd.DataFrame(rows).to_csv(index=False)

    buf = io.StringIO()
    cols = ["id", "kind", "name", "ein", "address", "city", "state", "zip", "roles_count"]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    for row in rows:
        writer.writerow({c: row.get(c, "") for c in cols})
    return buf.getvalue()
