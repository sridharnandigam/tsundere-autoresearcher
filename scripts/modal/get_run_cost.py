#!/usr/bin/env python3
"""Query Modal billing for a run's actual cost and update manifest + ledger.

Run after the billing data has propagated (typically 1+ hours after a run).
Safe to run multiple times — replaces the previous cost entry.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (
    DATA_DIR,
    RUNS_DIR,
    append_transaction,
    emit,
    fail,
    load_ledger,
    now_iso,
    read_json,
    write_json,
)

import argparse

from run_remote_experiment import query_run_cost


def main() -> None:
    parser = argparse.ArgumentParser(description="Query actual cost for a completed Modal run")
    parser.add_argument("--run-id", required=True, help="Run identifier")
    parser.add_argument("--update-ledger", action="store_true", help="Adjust ledger with actual cost")
    args = parser.parse_args()

    run_dir = RUNS_DIR / args.run_id
    manifest_path = run_dir / "manifest.json"
    manifest = read_json(manifest_path)
    if not manifest:
        fail(f"Run '{args.run_id}' not found")

    provider_path = run_dir / "provider.json"
    provider = read_json(provider_path)
    if not provider:
        fail(f"No provider.json for run '{args.run_id}'")

    started = provider.get("started_at")
    finished = provider.get("finished_at")
    if not started or not finished:
        fail("Run has no start/finish timestamps — may still be running")

    try:
        import modal
    except ImportError:
        fail("modal package not installed. Run: cd scripts && uv sync")

    cost_info = query_run_cost(modal, started, finished)

    if cost_info["total_usd"] == 0.0:
        emit({
            "run_id": args.run_id,
            "warning": "No cost data yet — billing may not have propagated. Try again later.",
            "started_at": started,
            "finished_at": finished,
        })
        return

    old_cost = manifest.get("cost_usd", 0.0)
    provider["cost_usd"] = cost_info["total_usd"]
    provider["cost_breakdown"] = cost_info["breakdown"]
    manifest["cost_usd"] = cost_info["total_usd"]
    manifest["updated_at"] = now_iso()

    write_json(provider_path, provider)
    write_json(manifest_path, manifest)

    if args.update_ledger and cost_info["total_usd"] != old_cost:
        adjustment = old_cost - cost_info["total_usd"]
        if abs(adjustment) > 0.0001:
            ledger = load_ledger()
            ledger = append_transaction(ledger, {
                "type": "cost_adjustment",
                "amount_usd": adjustment,
                "run_id": args.run_id,
                "note": f"billing update: was ${old_cost:.4f}, now ${cost_info['total_usd']:.4f}",
            })
            write_json(DATA_DIR / "ledger.json", ledger)

    emit({
        "run_id": args.run_id,
        "cost_usd": cost_info["total_usd"],
        "breakdown": cost_info["breakdown"],
        "previous_cost_usd": old_cost,
        "ledger_updated": args.update_ledger,
    })


if __name__ == "__main__":
    main()
