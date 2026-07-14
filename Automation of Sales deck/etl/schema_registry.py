"""
schema_registry.py
-------------------
Stores the "known-good" profile of each sheet so the next upload can be diffed
against it. The registry is what makes the pipeline *self*-healing: it remembers
what the workbook looked like last time, learns approved fixes, and gets smarter
each run.

JSON-backed here for the proof. The same tiny interface (has / get / put / save)
maps cleanly onto an `etl_schema_registry` Postgres table in the full build —
swap the file read/write for a SELECT/UPSERT and nothing else changes.
"""

from __future__ import annotations

import json
import os
from typing import Optional

from drift_profiler import SheetProfile

_DEFAULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema_registry.json")


class SchemaRegistry:
    def __init__(self, path: str = _DEFAULT_PATH):
        self.path = path
        self._data: dict[str, dict] = {}
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                self._data = json.load(f)

    def has(self, sheet_id: str) -> bool:
        return sheet_id in self._data

    def get(self, sheet_id: str) -> Optional[SheetProfile]:
        d = self._data.get(sheet_id)
        return SheetProfile.from_dict(d) if d else None

    def put(self, profile: SheetProfile) -> None:
        """Register (or replace) the baseline for a sheet."""
        self._data[profile.sheet_id] = profile.to_dict()

    def sheet_ids(self) -> list[str]:
        return list(self._data.keys())

    def is_empty(self) -> bool:
        return not self._data

    def save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2)
