#!/usr/bin/env python3
"""Pull artifacts from a Modal output volume for a completed run.

Can be run independently after an experiment — the output volume
persists until this script (or manual cleanup) deletes it.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import RUNS_DIR, emit, fail, read_json, unregister_resource

import argparse

from run_remote_experiment import ARTIFACT_EXTS, FILE_TYPE, pull_artifacts_from_volume


def main() -> None:
    parser = argparse.ArgumentParser(description="Pull artifacts from Modal output volume")
    parser.add_argument("--run-id", required=True, help="Run identifier")
    parser.add_argument("--cleanup", action="store_true", help="Delete the output volume after pulling")
    args = parser.parse_args()

    run_dir = RUNS_DIR / args.run_id
    provider_path = run_dir / "provider.json"
    provider = read_json(provider_path)
    if not provider:
        fail(f"No provider.json for run '{args.run_id}'")

    volume_name = provider.get("output_volume")
    if not volume_name:
        fail("No output_volume in provider.json — nothing to pull")

    try:
        import modal
    except ImportError:
        fail("modal package not installed. Run: cd scripts && uv sync")

    try:
        volume = modal.Volume.from_name(volume_name)
    except modal.exception.NotFoundError:
        fail(f"Volume '{volume_name}' not found — it may have been cleaned up already")
    except Exception as exc:
        fail(f"Failed to access volume: {exc}")

    artifacts_dir = run_dir / "artifacts"
    pulled = pull_artifacts_from_volume(volume, artifacts_dir)

    if args.cleanup:
        try:
            volume._instance_delete()
            print(f"Deleted volume {volume_name}", file=sys.stderr)
        except Exception:
            pass
        unregister_resource("volumes", volume_name)

    emit({
        "run_id": args.run_id,
        "output_volume": volume_name,
        "artifacts_pulled": pulled,
        "cleaned_up": args.cleanup,
    })


if __name__ == "__main__":
    main()
