#!/usr/bin/env python3
"""Pull artifacts from a Modal Volume for a completed run."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import RUNS_DIR, emit, fail, read_json

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="Pull artifacts from Modal Volume")
    parser.add_argument("--run-id", required=True, help="Run identifier")
    args = parser.parse_args()

    run_dir = RUNS_DIR / args.run_id
    provider_path = run_dir / "provider.json"
    provider = read_json(provider_path)
    if not provider:
        fail(f"No provider.json for run '{args.run_id}'")

    volume_name = provider.get("volume_name")
    if not volume_name:
        fail("No volume_name in provider.json — nothing to pull")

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
    artifacts_dir.mkdir(exist_ok=True)
    pulled = []

    try:
        for entry in volume.listdir("/experiment"):
            if entry.path.startswith("."):
                continue
            try:
                content = b""
                for chunk in volume.read_file(f"/experiment/{entry.path}"):
                    content += chunk
                out_path = artifacts_dir / Path(entry.path).name
                out_path.write_bytes(content)
                pulled.append(str(out_path.relative_to(run_dir)))
            except Exception:
                continue
    except Exception as exc:
        fail(f"Failed to list volume contents: {exc}")

    emit({
        "run_id": args.run_id,
        "volume_name": volume_name,
        "artifacts_pulled": pulled,
        "count": len(pulled),
    })


if __name__ == "__main__":
    main()
