#!/usr/bin/env python3
"""Get the status of an autoresearch run."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import RUNS_DIR, emit, fail, read_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Get run status")
    parser.add_argument("--run-id", required=True, help="Run identifier")
    args = parser.parse_args()

    manifest_path = RUNS_DIR / args.run_id / "manifest.json"
    manifest = read_json(manifest_path)
    if not manifest:
        fail(f"Run '{args.run_id}' not found")

    has_summary = (RUNS_DIR / args.run_id / "summary.md").exists()
    has_provider = (RUNS_DIR / args.run_id / "provider.json").exists()
    log_files = list((RUNS_DIR / args.run_id / "logs").glob("*")) if (RUNS_DIR / args.run_id / "logs").exists() else []
    artifact_files = list((RUNS_DIR / args.run_id / "artifacts").glob("*")) if (RUNS_DIR / args.run_id / "artifacts").exists() else []

    emit({
        **manifest,
        "has_summary": has_summary,
        "has_provider_info": has_provider,
        "log_count": len(log_files),
        "artifact_count": len(artifact_files),
    })


if __name__ == "__main__":
    main()
