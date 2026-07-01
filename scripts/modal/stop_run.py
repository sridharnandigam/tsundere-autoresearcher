#!/usr/bin/env python3
"""Stop a running experiment on Modal.

Terminates the sandbox, pulls partial artifacts from the output volume,
queries billing for actual cost, and settles the ledger.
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
    unregister_resource,
    write_json,
)

import argparse

from run_remote_experiment import pull_artifacts_from_volume, query_run_cost


def main() -> None:
    parser = argparse.ArgumentParser(description="Stop a running experiment on Modal")
    parser.add_argument("--run-id", required=True, help="Run identifier")
    args = parser.parse_args()

    run_dir = RUNS_DIR / args.run_id
    manifest_path = run_dir / "manifest.json"
    manifest = read_json(manifest_path)
    if not manifest:
        fail(f"Run '{args.run_id}' not found")

    if manifest["status"] != "running":
        fail(f"Run is in status '{manifest['status']}', expected 'running'")

    provider_path = run_dir / "provider.json"
    provider = read_json(provider_path)
    if not provider:
        fail(f"No provider.json for run '{args.run_id}'")

    try:
        import modal
    except ImportError:
        fail("modal package not installed. Run: cd scripts && uv sync")

    sandbox_id = provider.get("sandbox_id")
    if sandbox_id:
        try:
            sandbox = modal.Sandbox.from_id(sandbox_id)
            sandbox.terminate()
            print(f"Terminated sandbox {sandbox_id}", file=sys.stderr)
        except Exception as exc:
            print(f"Sandbox termination warning: {exc}", file=sys.stderr)
        unregister_resource("sandboxes", sandbox_id)

    provider["finished_at"] = now_iso()

    # Pull partial artifacts from output volume
    artifacts_pulled = 0
    output_volume_name = provider.get("output_volume")
    if output_volume_name:
        try:
            volume = modal.Volume.from_name(output_volume_name)
            artifacts_dir = run_dir / "artifacts"
            artifacts_pulled = pull_artifacts_from_volume(volume, artifacts_dir)
            print(f"Pulled {artifacts_pulled} partial artifacts", file=sys.stderr)
        except Exception as exc:
            print(f"Artifact pull warning: {exc}", file=sys.stderr)

    # Query actual cost
    actual_cost = 0.0
    if provider.get("started_at") and provider.get("finished_at"):
        try:
            cost_info = query_run_cost(modal, provider["started_at"], provider["finished_at"])
            actual_cost = cost_info["total_usd"]
            provider["cost_breakdown"] = cost_info["breakdown"]
        except Exception as exc:
            print(f"Cost query warning: {exc}", file=sys.stderr)

    provider["cost_usd"] = actual_cost
    manifest["status"] = "stopped"
    manifest["current_stage"] = "stopped"
    manifest["cost_usd"] = actual_cost
    manifest["updated_at"] = now_iso()

    write_json(manifest_path, manifest)
    write_json(provider_path, provider)

    # Settle ledger
    budget = manifest.get("budget_cap_usd", 0.0)
    refund = budget - actual_cost
    ledger = load_ledger()
    ledger = append_transaction(ledger, {
        "type": "settlement",
        "amount_usd": refund,
        "run_id": args.run_id,
        "note": f"stopped: actual ${actual_cost:.4f}, reserved ${budget:.2f}, refund ${refund:.4f}",
    })
    write_json(DATA_DIR / "ledger.json", ledger)

    # Clean up code volume if it still exists
    code_volume_name = provider.get("code_volume")
    if code_volume_name:
        try:
            modal.Volume.from_name(code_volume_name)._instance_delete()
        except Exception:
            pass
        unregister_resource("volumes", code_volume_name)

    emit({
        "run_id": args.run_id,
        "status": "stopped",
        "cost_usd": actual_cost,
        "artifacts_pulled": artifacts_pulled,
    })


if __name__ == "__main__":
    main()
