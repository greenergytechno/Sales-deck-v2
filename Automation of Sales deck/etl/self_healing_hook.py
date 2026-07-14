"""
self_healing_hook.py
---------------------
Glue that runs the self-healing layer (profiler + registry + detector + healer)
inside the live ETL — so drift is handled automatically on every upload, not
just in the demo.

Two entry points are used by etl_engine:

  setup_self_healing(config, sh_cfg)
      Resolve paths, open the schema registry, and merge any previously-learned
      aliases (the overlay) on top of the YAML config so past learnings apply to
      this run. Returns (registry, state_dir, overlay_path).

  apply_self_healing(ws, sheet_cfg, ...)
      For one sheet: profile it, diff against the registry, heal (learn aliases /
      emit migrations / quarantine), apply any just-learned alias to *this* run's
      column config, and re-register the accepted shape. Returns a small summary.

Everything here is best-effort: etl_engine wraps the calls in try/except so a
self-healing hiccup can never break a normal load.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Optional

from drift_profiler import profile_sheet
from schema_registry import SchemaRegistry
from drift_detector import detect_drift
from drift_healer import heal

logger = logging.getLogger(__name__)

_BASE = os.path.dirname(os.path.abspath(__file__))


def _load_json(path: str, default):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def _table_for(sheet_cfg: dict) -> str:
    """The table a new column should be added to (header table for split sheets)."""
    target = sheet_cfg.get("target") or {}
    if target.get("table"):
        return target["table"]
    split = sheet_cfg.get("split_targets") or {}
    header = split.get("header") or {}
    return header.get("table") or sheet_cfg.get("id", "unknown")


def _merge_overlay_into_sheet(sheet_cfg: dict, overlay: dict) -> None:
    """Fold learned aliases for one sheet into its column/sheet alias lists."""
    o = overlay.get(sheet_cfg.get("id"))
    if not o:
        return
    for alias in o.get("sheet_aliases", []):
        existing = sheet_cfg.setdefault("sheet_name_aliases", [])
        if alias not in existing:
            existing.append(alias)
    col_aliases = o.get("column_aliases", {})
    for col in sheet_cfg.get("columns", []):
        extra = col_aliases.get(col.get("excel"))
        if not extra:
            continue
        al = col.setdefault("aliases", [])
        for a in extra:
            if a not in al:
                al.append(a)


def setup_self_healing(config: dict, sh_cfg: dict):
    """Prepare registry + paths and apply previously-learned aliases to config."""
    registry_path = sh_cfg.get("registry_path") or os.path.join(_BASE, "self_healing", "registry.json")
    state_dir = sh_cfg.get("state_dir") or os.path.join(_BASE, "self_healing", "state")
    overlay_path = os.path.join(state_dir, "learned_aliases.json")

    # Make sure the state directories exist so the registry/overlay can be saved.
    os.makedirs(os.path.dirname(registry_path), exist_ok=True)
    os.makedirs(state_dir, exist_ok=True)

    registry = SchemaRegistry(path=registry_path)

    overlay = _load_json(overlay_path, {})
    for sheet_cfg in config.get("sheets", []):
        _merge_overlay_into_sheet(sheet_cfg, overlay)

    if overlay:
        logger.info("Self-healing: applied learned aliases for %d sheet(s).", len(overlay))
    return registry, state_dir, overlay_path


def apply_self_healing(
    ws,
    sheet_cfg: dict,
    *,
    registry: SchemaRegistry,
    state_dir: str,
    overlay_path: str,
    db_url: Optional[str] = None,
) -> dict:
    """Run detect → heal for one sheet and adapt the current run in place."""
    hd = sheet_cfg.get("header_detection", {})
    profile = profile_sheet(
        ws,
        sheet_cfg["id"],
        sheet_cfg.get("sheet_name", ""),
        strategy=hd.get("strategy", "keyword"),
        keyword=hd.get("keyword"),
        fallback_row=hd.get("fallback_row", 0),
        search_rows=hd.get("search_rows", 15),
    )

    baseline = registry.get(sheet_cfg["id"])

    # First time we've ever seen this sheet → just remember it, no drift.
    if baseline is None:
        registry.put(profile)
        registry.save()
        return {"first_seen": True, "drift_count": 0,
                "aliases_learned": 0, "columns_added": 0, "quarantined": 0}

    drifts = detect_drift(baseline, profile)
    actions = {"aliases_learned": [], "columns_added": [], "quarantined": [], "noop": []}
    if drifts:
        actions = heal(sheet_cfg["id"], _table_for(sheet_cfg), drifts, state_dir, db_url=db_url)
        # Re-read the overlay (heal just wrote to it) and apply the newly-learned
        # aliases to THIS run's config so renamed columns resolve immediately.
        overlay = _load_json(overlay_path, {})
        _merge_overlay_into_sheet(sheet_cfg, overlay)

    # Accept the new shape as the baseline so the same drift is not re-flagged.
    registry.put(profile)
    registry.save()

    return {
        "first_seen": False,
        "drift_count": len(drifts),
        "aliases_learned": len(actions["aliases_learned"]),
        "columns_added": len(actions["columns_added"]),
        "quarantined": len(actions["quarantined"]),
    }
