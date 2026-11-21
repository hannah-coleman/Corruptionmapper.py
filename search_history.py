"""Read recent local API search attempts without inventing legacy provenance."""
from collections import deque
import json
from pathlib import Path


def recent_searches(path: Path, limit: int = 100) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        lines = deque(handle, maxlen=limit)
    entries = []
    for line in reversed(lines):
        entry = json.loads(line)
        if not isinstance(entry, dict):
            raise ValueError("Search history entry is not an object.")
        entries.append(entry)
    return entries
