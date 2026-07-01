#!/usr/bin/env python3
"""Run an autoresearch experiment on Modal via Sandbox.

Flow:
1. Read run manifest for loop name, objective, budget
2. Check ledger balance, reserve budget
3. Upload loop repo to a Modal Volume
4. Create Sandbox with GPU, mount volumes, run experiment
5. Pull artifacts from output volume
6. Settle cost in ledger
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (
    DATA_DIR,
    RUNS_DIR,
    append_transaction,
    compute_balance,
    emit,
    fail,
    find_loop,
    load_ledger,
    now_iso,
    read_json,
    register_resource,
    unregister_resource,
    write_json,
)

import argparse
from datetime import datetime, timezone

SKIP_PATTERNS = {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache"}
DATA_CACHE_DIR = Path.home() / ".cache" / "autoresearch"
DATA_VOLUME_NAME = "autoresearch-shared-data"
ARTIFACT_EXTS = (".csv", ".tsv", ".log", ".json", ".md", ".pt", ".bin", ".png")
FILE_TYPE = 1


def upload_loop_to_volume(volume, loop_path: Path) -> int:
    """Upload loop repo files to the volume root. Returns file count."""
    count = 0
    with volume.batch_upload(force=True) as batch:
        for path in loop_path.rglob("*"):
            if any(part in SKIP_PATTERNS for part in path.parts):
                continue
            if not path.is_file():
                continue
            rel = path.relative_to(loop_path)
            batch.put_file(str(path), f"/{rel}")
            count += 1
    return count


def ensure_data_volume(modal) -> "modal.Volume":
    """Create or reuse the shared data volume and upload cache if needed."""
    volume = modal.Volume.from_name(DATA_VOLUME_NAME, create_if_missing=True)

    try:
        entries = list(volume.listdir("/"))
        if any(e.path == "tokenizer" for e in entries):
            print("Shared data volume already populated", file=sys.stderr)
            return volume
    except Exception:
        pass

    if not DATA_CACHE_DIR.exists():
        fail(
            f"Local data cache not found at {DATA_CACHE_DIR}. "
            "Run `uv run prepare.py` in the nanogpt loop first."
        )

    print("Uploading data cache to shared volume (one-time)...", file=sys.stderr)
    count = 0
    with volume.batch_upload(force=True) as batch:
        for path in DATA_CACHE_DIR.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(DATA_CACHE_DIR)
            batch.put_file(str(path), f"/{rel}")
            count += 1
    print(f"Uploaded {count} data files to shared volume", file=sys.stderr)
    return volume


def query_run_cost(modal, started_at: str, finished_at: str, app_name: str = "autoresearch-worker") -> dict:
    """Query Modal billing API for the cost of a run based on its time window.

    Returns {"total_usd": float, "breakdown": {resource: float}}.
    """
    start = datetime.fromisoformat(started_at).replace(tzinfo=timezone.utc)
    end = datetime.fromisoformat(finished_at).replace(tzinfo=timezone.utc)

    ws = modal.Workspace.from_context()
    ws.hydrate()
    items = ws.billing.report(start=start, end=end, resolution="h")

    total = 0.0
    breakdown = {}
    for item in items:
        if item.description != app_name:
            continue
        total += float(item.cost)
        for resource, cost in item.cost_by_resource.items():
            breakdown[resource] = breakdown.get(resource, 0.0) + float(cost)

    return {"total_usd": round(total, 6), "breakdown": breakdown}


def pull_artifacts_from_volume(volume, local_dir: Path) -> int:
    """Pull artifact files from a Modal Volume to a local directory. Returns file count."""
    local_dir.mkdir(exist_ok=True)
    count = 0
    entries = list(volume.listdir("/", recursive=True))
    for entry in entries:
        if entry.type != FILE_TYPE:
            continue
        basename = Path(entry.path).name
        if not basename.endswith(ARTIFACT_EXTS):
            continue
        content = b""
        for chunk in volume.read_file(f"/{entry.path}"):
            content += chunk
        (local_dir / basename).write_bytes(content)
        count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Run experiment on Modal")
    parser.add_argument("--run-id", required=True, help="Run identifier")
    parser.add_argument("--gpu", default="T4", help="GPU type (T4, A10G, A100, etc.)")
    parser.add_argument("--timeout-minutes", type=int, default=30, help="Max runtime in minutes")
    args = parser.parse_args()

    manifest_path = RUNS_DIR / args.run_id / "manifest.json"
    manifest = read_json(manifest_path)
    if not manifest:
        fail(f"Run '{args.run_id}' not found")

    if manifest["status"] not in ("created", "failed"):
        fail(f"Run is in status '{manifest['status']}', expected 'created' or 'failed'")

    loop = find_loop(manifest["loop"])
    if not loop:
        fail(f"Loop '{manifest['loop']}' not found in catalog")

    loop_path = Path(manifest["loop_path"])
    if not loop_path.is_absolute():
        loop_path = DATA_DIR.parent / loop_path
    if not loop_path.exists():
        fail(f"Loop path does not exist: {loop_path}")

    ledger = load_ledger()
    balance = compute_balance(ledger)
    budget = manifest["budget_cap_usd"]
    if balance < budget:
        fail(f"Insufficient budget: ${balance:.2f} available, ${budget:.2f} required")

    try:
        import modal
    except ImportError:
        fail("modal package not installed. Run: cd scripts && uv sync")

    try:
        modal.Client.from_env()
    except modal.exception.AuthError:
        fail("Modal token not configured. Run: modal token set")

    # Reserve budget
    ledger = append_transaction(ledger, {
        "type": "reservation",
        "amount_usd": -budget,
        "run_id": args.run_id,
    })
    write_json(DATA_DIR / "ledger.json", ledger)

    manifest["status"] = "running"
    manifest["current_stage"] = "provisioning"
    manifest["updated_at"] = now_iso()
    write_json(manifest_path, manifest)

    run_dir = RUNS_DIR / args.run_id
    log_path = run_dir / "logs" / "experiment.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    code_volume_name = f"autoresearch-{args.run_id}"
    output_volume_name = f"autoresearch-output-{args.run_id}"

    provider_info = {
        "provider": "modal",
        "gpu": args.gpu,
        "timeout_minutes": args.timeout_minutes,
        "sandbox_id": None,
        "code_volume": code_volume_name,
        "output_volume": output_volume_name,
        "started_at": now_iso(),
        "finished_at": None,
        "cost_usd": 0.0,
    }

    try:
        # Create volumes and register them
        code_volume = modal.Volume.from_name(code_volume_name, create_if_missing=True)
        output_volume = modal.Volume.from_name(output_volume_name, create_if_missing=True)
        register_resource("volumes", {
            "name": code_volume_name, "provider": "modal",
            "type": "run-code", "run_id": args.run_id,
        })
        register_resource("volumes", {
            "name": output_volume_name, "provider": "modal",
            "type": "run-output", "run_id": args.run_id,
        })

        manifest["current_stage"] = "uploading"
        manifest["updated_at"] = now_iso()
        write_json(manifest_path, manifest)

        file_count = upload_loop_to_volume(code_volume, loop_path)
        print(f"Uploaded {file_count} files to volume {code_volume_name}", file=sys.stderr)

        data_volume = ensure_data_volume(modal)

        image = (
            modal.Image.debian_slim(python_version="3.11")
            .apt_install("git", "curl")
            .pip_install("nvidia-ml-py")
            .run_commands(
                "curl -LsSf https://astral.sh/uv/install.sh | sh",
                "ln -sf /root/.local/bin/uv /usr/local/bin/uv",
                "ln -sf /root/.local/bin/uvx /usr/local/bin/uvx",
            )
        )

        entrypoint = loop.get("entrypoints", {}).get("smoke", "uv run train.py")

        app = modal.App.lookup("autoresearch-worker", create_if_missing=True)

        # Copy results/* and key files to /output after experiment finishes
        sandbox_cmd = (
            "cd /experiment && "
            "git config --global user.email 'autoresearch@modal' && "
            "git config --global user.name 'autoresearch' && "
            "git init -q && git add -A && git commit -q -m 'remote run' && "
            "uv sync 2>&1 && "
            "uv pip install nvidia-ml-py 2>&1 && "
            f"{entrypoint} ; "
            "cp -r /experiment/results/* /output/ 2>/dev/null ; "
            "cp /experiment/run.log /output/ 2>/dev/null ; "
            "cp /experiment/results.tsv /output/ 2>/dev/null ; "
            "echo done"
        )

        sandbox = modal.Sandbox.create(
            "bash", "-c", sandbox_cmd,
            image=image,
            gpu=args.gpu,
            volumes={
                "/experiment": code_volume,
                "/output": output_volume,
                "/root/.cache/autoresearch": data_volume,
            },
            timeout=args.timeout_minutes * 60,
            workdir="/experiment",
            app=app,
        )
        provider_info["sandbox_id"] = sandbox.object_id
        register_resource("sandboxes", {
            "name": sandbox.object_id, "provider": "modal",
            "gpu": args.gpu, "run_id": args.run_id,
            "status": "running",
        })

        manifest["current_stage"] = "running"
        manifest["updated_at"] = now_iso()
        write_json(manifest_path, manifest)

        # Collect stdout/stderr (blocks until process exits)
        log_lines = []
        for line in sandbox.stdout:
            log_lines.append(line)
        for line in sandbox.stderr:
            log_lines.append(f"[stderr] {line}")

        log_path.write_text("".join(log_lines))

        sandbox.wait()
        provider_info["finished_at"] = now_iso()
        unregister_resource("sandboxes", sandbox.object_id)

        # Pull artifacts from the output volume (persists after sandbox dies)
        artifacts_dir = run_dir / "artifacts"
        try:
            pulled = pull_artifacts_from_volume(output_volume, artifacts_dir)
            print(f"Pulled {pulled} artifacts to {artifacts_dir}", file=sys.stderr)
        except Exception as exc:
            print(f"Artifact pull warning: {exc}", file=sys.stderr)

        exit_code = sandbox.returncode
        if exit_code == 0:
            manifest["status"] = "completed"
            manifest["current_stage"] = "done"
        else:
            manifest["status"] = "failed"
            manifest["current_stage"] = "failed"

        # Parse metrics from log
        log_text = log_path.read_text() if log_path.exists() else ""
        metrics = {}
        for line in log_text.splitlines():
            for key in ("val_bpb", "peak_vram_mb", "training_seconds", "total_seconds",
                         "mfu_percent", "total_tokens_M", "num_steps", "num_params_M"):
                if line.startswith(f"{key}:"):
                    try:
                        metrics[key] = float(line.split(":", 1)[1].strip())
                    except ValueError:
                        pass
        manifest["metrics"] = metrics

    except Exception as exc:
        manifest["status"] = "failed"
        manifest["current_stage"] = "error"
        provider_info["error"] = str(exc)
        provider_info["finished_at"] = now_iso()
        log_path.write_text(f"Error: {exc}\n")

    # Query actual cost from Modal billing
    actual_cost = 0.0
    if provider_info.get("started_at") and provider_info.get("finished_at"):
        try:
            cost_info = query_run_cost(modal, provider_info["started_at"], provider_info["finished_at"])
            actual_cost = cost_info["total_usd"]
            provider_info["cost_breakdown"] = cost_info["breakdown"]
            print(f"Modal cost: ${actual_cost:.4f} ({cost_info['breakdown']})", file=sys.stderr)
        except Exception as exc:
            print(f"Cost query warning: {exc}", file=sys.stderr)
    provider_info["cost_usd"] = actual_cost

    # Check if stop_run.py already handled this run before we overwrite anything
    fresh_manifest = read_json(manifest_path)
    if fresh_manifest and fresh_manifest.get("status") == "stopped":
        print("Run was stopped externally, skipping settlement and manifest update", file=sys.stderr)
    else:
        manifest["cost_usd"] = actual_cost
        manifest["updated_at"] = now_iso()
        write_json(manifest_path, manifest)
        write_json(run_dir / "provider.json", provider_info)

        ledger = load_ledger()
        refund = budget - actual_cost
        ledger = append_transaction(ledger, {
            "type": "settlement",
            "amount_usd": refund,
            "run_id": args.run_id,
            "note": f"actual ${actual_cost:.4f}, reserved ${budget:.2f}, refund ${refund:.4f}",
        })
        write_json(DATA_DIR / "ledger.json", ledger)

    # Clean up code volume (output volume kept for artifact access)
    try:
        modal.Volume.from_name(code_volume_name)._instance_delete()
    except Exception:
        pass
    unregister_resource("volumes", code_volume_name)

    emit({
        "run_id": args.run_id,
        "status": manifest["status"],
        "gpu": args.gpu,
        "metrics": manifest.get("metrics", {}),
        "cost_usd": actual_cost,
        "provider": provider_info,
    })


if __name__ == "__main__":
    main()
