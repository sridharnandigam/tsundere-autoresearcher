#!/usr/bin/env python3
"""List all autoresearch runs."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import RUNS_DIR, emit, read_json


def main() -> None:
    parser = argparse.ArgumentParser(description="List autoresearch runs")
    parser.add_argument(
        "--status",
        default="all",
        choices=["running", "completed", "failed", "created", "all"],
        help="Filter by status",
    )
    args = parser.parse_args()

    if not RUNS_DIR.exists():
        emit({"runs": [], "count": 0})
        return

    runs = []
    for run_dir in sorted(RUNS_DIR.iterdir(), reverse=True):
        if not run_dir.is_dir():
            continue
        manifest = read_json(run_dir / "manifest.json")
        if not manifest:
            continue
        if args.status != "all" and manifest.get("status") != args.status:
            continue
        runs.append({
            "run_id": manifest.get("run_id", run_dir.name),
            "loop": manifest.get("loop"),
            "status": manifest.get("status"),
            "provider": manifest.get("provider"),
            "budget_cap_usd": manifest.get("budget_cap_usd"),
            "cost_usd": manifest.get("cost_usd", 0.0),
            "created_at": manifest.get("created_at"),
            "objective": manifest.get("objective", "")[:120],
        })

    emit({"runs": runs, "count": len(runs)})


if __name__ == "__main__":
    main()
