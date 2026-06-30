#!/usr/bin/env python3
"""Run an autoresearch experiment on Modal via Sandbox.

Flow:
1. Read run manifest for loop name, objective, budget
2. Check ledger balance, reserve budget
3. Upload loop repo to a Modal Volume
4. Create Sandbox with GPU, mount volume, run experiment
5. Collect logs and artifacts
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
    write_json,
)

import argparse

SKIP_PATTERNS = {".git", "__pycache__", ".venv", "node_modules", ".mypy_cache"}
DATA_CACHE_DIR = Path.home() / ".cache" / "autoresearch"
DATA_VOLUME_NAME = "autoresearch-shared-data"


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

    # Check if data is already on the volume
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

    provider_info = {
        "provider": "modal",
        "gpu": args.gpu,
        "timeout_minutes": args.timeout_minutes,
        "sandbox_id": None,
        "volume_name": None,
        "started_at": now_iso(),
        "finished_at": None,
        "cost_usd": 0.0,
    }

    try:
        # Create volume and upload loop files
        volume_name = f"autoresearch-{args.run_id}"
        volume = modal.Volume.from_name(volume_name, create_if_missing=True)
        provider_info["volume_name"] = volume_name

        manifest["current_stage"] = "uploading"
        manifest["updated_at"] = now_iso()
        write_json(manifest_path, manifest)

        file_count = upload_loop_to_volume(volume, loop_path)
        print(f"Uploaded {file_count} files to volume {volume_name}", file=sys.stderr)

        # Ensure shared data volume (tokenizer + data shards)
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

        sandbox_cmd = (
            "cd /experiment && "
            "git config --global user.email 'autoresearch@modal' && "
            "git config --global user.name 'autoresearch' && "
            "git init -q && git add -A && git commit -q -m 'remote run' && "
            "uv sync 2>&1 && "
            "uv pip install nvidia-ml-py 2>&1 && "
            f"{entrypoint}"
        )

        sandbox = modal.Sandbox.create(
            "bash", "-c", sandbox_cmd,
            image=image,
            gpu=args.gpu,
            volumes={
                "/experiment": volume,
                "/root/.cache/autoresearch": data_volume,
            },
            timeout=args.timeout_minutes * 60,
            workdir="/experiment",
            app=app,
        )
        provider_info["sandbox_id"] = sandbox.object_id

        manifest["current_stage"] = "running"
        manifest["updated_at"] = now_iso()
        write_json(manifest_path, manifest)

        # Collect output
        log_lines = []
        for line in sandbox.stdout:
            log_lines.append(line)
        for line in sandbox.stderr:
            log_lines.append(f"[stderr] {line}")

        sandbox.wait()
        provider_info["finished_at"] = now_iso()

        log_path.write_text("".join(log_lines))

        # Pull artifacts from volume
        artifacts_dir = run_dir / "artifacts"
        artifacts_dir.mkdir(exist_ok=True)
        try:
            volume.reload()
            for entry in volume.listdir("/"):
                name = entry.path
                if name.endswith((".csv", ".tsv", ".log", ".json", ".md", ".pt", ".bin", ".png")):
                    content = b""
                    for chunk in volume.read_file(f"/{name}"):
                        content += chunk
                    artifact_path = artifacts_dir / Path(name).name
                    artifact_path.write_bytes(content)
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

    # Settle cost (Modal bills directly to your account; 0 in our ledger)
    actual_cost = 0.0
    provider_info["cost_usd"] = actual_cost
    manifest["cost_usd"] = actual_cost
    manifest["updated_at"] = now_iso()

    write_json(manifest_path, manifest)
    write_json(run_dir / "provider.json", provider_info)

    # Refund unused reservation
    refund = budget - actual_cost
    if refund > 0:
        ledger = load_ledger()
        ledger = append_transaction(ledger, {
            "type": "settlement",
            "amount_usd": refund,
            "run_id": args.run_id,
            "note": f"refund: actual cost ${actual_cost:.2f}, reserved ${budget:.2f}",
        })
        write_json(DATA_DIR / "ledger.json", ledger)

    # Clean up volume
    try:
        vol = modal.Volume.from_name(volume_name)
        vol._instance_delete()
    except Exception:
        pass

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
