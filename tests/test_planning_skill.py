#!/usr/bin/env python3
"""End-to-end integration test for the autoresearch-experiment-planning skill.

Invokes the autoresearcher profile with a canned user prompt, preloading the
planning skill, then validates the produced plan.md against the required schema.

Usage:
    cd scripts && uv run ../tests/test_planning_skill.py [--model MODEL] [--timeout SECONDS]

Requires:
    - autoresearcher CLI available on PATH (Hermes profile)
    - Skills synced to global profile (dev_scripts/sync_profile.sh)
    - At least one past run in data/runs/ (for the skill to reference)
    - Valid data/catalog.json and data/ledger.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"

sys.path.insert(0, str(SCRIPTS_DIR))
from runs.validate_plan import validate

PROFILE_CMD = "autoresearcher"
SKILL_NAME = "autoresearch-experiment-planning"

TEST_PROMPT = """\
I want to train nanoGPT with a lower learning rate to see if val_bpb drops below 1.15. \
My hypothesis is that the default 1e-3 is too aggressive and a gentler 3e-4 will let the \
model converge better on FineWeb-Edu. I'd consider it a success if val_bpb < 1.15, \
and a failure if it stays above 1.20. I'm willing to spend up to $1.00 on this. \
I need results within the hour. This matters because our baseline is stuck at ~1.204 \
and I want to know if the learning rate is the bottleneck before trying architectural changes. \
Please produce a plan.md for this experiment.
"""

PLAN_FILENAME = "plan.md"


def find_plan_in_output(output: str, work_dir: Path) -> Path | None:
    """Try to locate the plan.md that Hermes wrote."""
    candidates = [
        work_dir / PLAN_FILENAME,
        REPO_ROOT / PLAN_FILENAME,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate

    # Check data/runs/*/plan.md for any newly created plans
    runs_dir = REPO_ROOT / "data" / "runs"
    if runs_dir.exists():
        plans = sorted(runs_dir.glob("*/plan.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        if plans:
            return plans[0]

    # Try to extract a plan from the output text itself (Hermes might print it)
    plan_match = re.search(r"(# Experiment Plan\n.+)", output, re.DOTALL)
    if plan_match:
        extracted = work_dir / PLAN_FILENAME
        extracted.write_text(plan_match.group(1))
        return extracted

    return None


def run_hermes(prompt: str, work_dir: Path, timeout: int) -> tuple[int, str, str]:
    """Run autoresearcher chat in single-query quiet mode with the planning skill preloaded."""
    cmd = [
        PROFILE_CMD, "chat",
        "-q", prompt,
        "-Q",
        "-s", SKILL_NAME,
        "-t", "terminal",
        "--accept-hooks",
        "--yolo",
    ]

    env = os.environ.copy()
    env["HERMES_ACCEPT_HOOKS"] = "1"

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=work_dir,
        timeout=timeout,
        env=env,
    )
    return result.returncode, result.stdout, result.stderr


def main() -> None:
    parser = argparse.ArgumentParser(description="E2E test for the planning skill")
    parser.add_argument("--timeout", type=int, default=300, help="Hermes timeout in seconds (default: 300)")
    parser.add_argument("--keep-output", action="store_true", help="Keep the temp work directory on success")
    parser.add_argument("--work-dir", default=None, help="Use a specific work directory instead of a temp one")
    args = parser.parse_args()

    if not shutil.which(PROFILE_CMD):
        print(json.dumps({"test": "planning_skill_e2e", "passed": False, "error": f"{PROFILE_CMD} not found on PATH"}))
        sys.exit(1)

    if args.work_dir:
        work_dir = Path(args.work_dir)
        work_dir.mkdir(parents=True, exist_ok=True)
        cleanup = False
    else:
        work_dir = Path(tempfile.mkdtemp(prefix="autoresearch-test-"))
        cleanup = not args.keep_output

    print(f"Work directory: {work_dir}", file=sys.stderr)
    print(f"Running Hermes with planning skill...", file=sys.stderr)

    try:
        returncode, stdout, stderr = run_hermes(TEST_PROMPT, work_dir, args.timeout)
    except subprocess.TimeoutExpired:
        print(json.dumps({
            "test": "planning_skill_e2e",
            "passed": False,
            "error": f"Hermes timed out after {args.timeout}s",
        }))
        sys.exit(1)

    print(f"Hermes exit code: {returncode}", file=sys.stderr)
    if stderr:
        print(f"Hermes stderr (last 500 chars): ...{stderr[-500:]}", file=sys.stderr)

    plan_path = find_plan_in_output(stdout, work_dir)

    if plan_path is None:
        result = {
            "test": "planning_skill_e2e",
            "passed": False,
            "error": "No plan.md found in output or work directory",
            "hermes_exit_code": returncode,
            "hermes_stdout_length": len(stdout),
            "hermes_stdout_tail": stdout[-1000:] if stdout else "",
        }
        print(json.dumps(result, indent=2))
        sys.exit(1)

    print(f"Found plan at: {plan_path}", file=sys.stderr)
    validation = validate(plan_path)

    result = {
        "test": "planning_skill_e2e",
        "passed": validation["valid"],
        "plan_path": str(plan_path),
        "validation": validation,
        "hermes_exit_code": returncode,
    }

    if not validation["valid"]:
        result["plan_content"] = plan_path.read_text()

    print(json.dumps(result, indent=2))

    if cleanup and validation["valid"]:
        shutil.rmtree(work_dir, ignore_errors=True)

    sys.exit(0 if validation["valid"] else 1)


if __name__ == "__main__":
    main()
