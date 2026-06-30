#!/usr/bin/env python3
"""Create a new autoresearch run."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (
    RUNS_DIR,
    compute_balance,
    emit,
    fail,
    find_loop,
    load_ledger,
    now_iso,
    timestamp_id,
    write_json,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Create a new autoresearch run")
    parser.add_argument("--loop", required=True, help="Loop name from catalog.json")
    parser.add_argument("--objective", required=True, help="Research objective")
    parser.add_argument("--budget", required=True, type=float, help="Max budget in USD")
    parser.add_argument(
        "--provider",
        default="modal",
        choices=["modal", "local", "mock"],
        help="Compute provider",
    )
    args = parser.parse_args()

    loop = find_loop(args.loop)
    if not loop:
        fail(f"Loop '{args.loop}' not found in catalog.json")

    if args.budget <= 0:
        fail("Budget must be positive")

    ledger = load_ledger()
    balance = compute_balance(ledger)
    if args.provider != "local" and balance < args.budget:
        fail(
            f"Insufficient budget: ${balance:.2f} available, "
            f"${args.budget:.2f} requested. Add credits via Stripe first."
        )

    run_id = f"{timestamp_id()}-{args.loop}"
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "run_id": run_id,
        "loop": args.loop,
        "loop_path": loop["path"],
        "objective": args.objective,
        "budget_cap_usd": args.budget,
        "provider": args.provider,
        "status": "created",
        "current_stage": None,
        "stages_completed": [],
        "metrics": {},
        "cost_usd": 0.0,
        "created_at": now_iso(),
        "updated_at": now_iso(),
    }
    write_json(run_dir / "manifest.json", manifest)

    task_md = f"# Research Task\n\n{args.objective}\n"
    (run_dir / "task.md").write_text(task_md)

    (run_dir / "logs").mkdir(exist_ok=True)
    (run_dir / "artifacts").mkdir(exist_ok=True)
    (run_dir / "reports").mkdir(exist_ok=True)

    emit({
        "run_id": run_id,
        "loop": args.loop,
        "objective": args.objective,
        "budget_cap_usd": args.budget,
        "provider": args.provider,
        "status": "created",
        "created_at": manifest["created_at"],
    })


if __name__ == "__main__":
    main()
