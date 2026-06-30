#!/usr/bin/env python3
"""Show current Modal workspace info, credits, and usage."""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import emit, fail


def main() -> None:
    try:
        import modal
    except ImportError:
        fail("modal package not installed. Run: cd scripts && uv sync")

    try:
        modal.Client.from_env()
    except modal.exception.AuthError:
        fail("Modal token not configured. Run: modal token set")

    try:
        ws = modal.Workspace.from_context()
        ws.hydrate()
    except Exception as exc:
        fail(f"Failed to load workspace: {exc}")

    result = {
        "workspace": ws.name,
        "modal_version": modal.__version__,
    }

    # Pull billing for last 30 days
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=30)
    try:
        report = ws.billing.report(start=start, end=now, resolution="d")
        total_cost = 0.0
        daily = []
        for item in report:
            entry = {}
            for attr in ("date", "cost", "gpu_seconds", "cpu_seconds", "memory_gib_seconds"):
                val = getattr(item, attr, None)
                if val is not None:
                    if isinstance(val, datetime):
                        entry[attr] = val.isoformat()
                    else:
                        entry[attr] = val
                        if attr == "cost":
                            total_cost += float(val)
            daily.append(entry)

        result["billing_period"] = {
            "start": start.strftime("%Y-%m-%d"),
            "end": now.strftime("%Y-%m-%d"),
        }
        result["total_cost_usd"] = round(total_cost, 4)
        result["daily_usage"] = daily
        if not daily:
            result["usage_note"] = "No usage recorded in the last 30 days"
    except Exception as exc:
        result["billing_error"] = str(exc)

    # List active apps/sandboxes
    try:
        sandboxes = list(modal.Sandbox.list())
        result["active_sandboxes"] = len(sandboxes)
    except Exception:
        result["active_sandboxes"] = "unknown"

    emit(result)


if __name__ == "__main__":
    main()
