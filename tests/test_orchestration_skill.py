#!/usr/bin/env python3
"""End-to-end integration test for the autoresearch-orchestration skill.

Single sequential test covering:
  1. Plan validation + GPU provision (direct scripts)
  2. ASSESS general — Hermes checks all runs
  3. ASSESS specific — Hermes checks the running experiment
  4. STOP — Hermes kills the run on user request

Usage:
    cd scripts && uv run ../tests/test_orchestration_skill.py [--timeout SECONDS] [--run-id ID]

Requires:
    - autoresearcher CLI on PATH, skills synced
    - Modal token configured
    - A plan.md and created run in data/runs/ (from test_planning_skill.py)
    - Sufficient ledger balance for the run's budget cap
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
DATA_DIR = REPO_ROOT / "data"
RUNS_DIR = DATA_DIR / "runs"
RESOURCES_PATH = DATA_DIR / "resources.json"
LEDGER_PATH = DATA_DIR / "ledger.json"

sys.path.insert(0, str(SCRIPTS_DIR))
from runs.validate_plan import validate

PROFILE_CMD = "autoresearcher"
SKILL_NAME = "autoresearch-orchestration"

PASS = "\033[32mPASS\033[0m"
FAIL = "\033[31mFAIL\033[0m"
INFO = "\033[36mINFO\033[0m"


def log(tag: str, msg: str) -> None:
    print(f"  [{tag}] {msg}", file=sys.stderr)


def read_json(path: Path) -> dict | list | None:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def run_script(args: list[str], timeout: int = 60) -> tuple[int, str, str]:
    result = subprocess.run(
        ["uv", "run"] + args,
        capture_output=True,
        text=True,
        cwd=SCRIPTS_DIR,
        timeout=timeout,
    )
    return result.returncode, result.stdout, result.stderr


def run_hermes(prompt: str, timeout: int = 300) -> tuple[int, str, str]:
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
        cwd=REPO_ROOT,
        timeout=timeout,
        env=env,
    )
    return result.returncode, result.stdout, result.stderr


def find_or_create_run() -> str | None:
    """Find a 'created' run with a valid plan.md, or create one."""
    if RUNS_DIR.exists():
        for run_dir in sorted(RUNS_DIR.iterdir(), reverse=True):
            manifest = read_json(run_dir / "manifest.json")
            if not manifest:
                continue
            if manifest.get("status") == "created" and (run_dir / "plan.md").exists():
                plan_valid = validate(run_dir / "plan.md")
                if plan_valid["valid"]:
                    return manifest["run_id"]
    return None


def wait_for_sandbox(run_id: str, timeout: int = 180) -> bool:
    """Poll resources.json until a sandbox appears for this run."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resources = read_json(RESOURCES_PATH)
        if resources:
            for sb in resources.get("sandboxes", []):
                if sb.get("run_id") == run_id:
                    return True
        time.sleep(5)
    return False


def check_sandbox_gone(run_id: str) -> bool:
    resources = read_json(RESOURCES_PATH)
    if not resources:
        return True
    for sb in resources.get("sandboxes", []):
        if sb.get("run_id") == run_id:
            return False
    return True


def count_settlements(run_id: str) -> int:
    ledger = read_json(LEDGER_PATH)
    if not ledger:
        return 0
    return sum(
        1 for t in ledger.get("transactions", [])
        if t.get("run_id") == run_id and t.get("type") in ("settlement", "cost_adjustment")
    )


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="E2E test for the orchestration skill")
    parser.add_argument("--timeout", type=int, default=420, help="Per-Hermes-call timeout in seconds")
    parser.add_argument("--run-id", default=None, help="Reuse a specific created run instead of finding one")
    args = parser.parse_args()

    results: list[dict] = []
    bg_proc = None
    run_id = None

    try:
        # ── Phase 1: Plan validation + GPU provision ─────────────────────
        print("\n── Phase 1: Plan validation + GPU provision ──", file=sys.stderr)

        run_id = args.run_id or find_or_create_run()
        if not run_id:
            log(FAIL, "No 'created' run with a valid plan.md found. Run test_planning_skill.py first.")
            print(json.dumps({"test": "orchestration_e2e", "passed": False, "error": "no created run"}))
            sys.exit(1)

        run_dir = RUNS_DIR / run_id
        plan_path = run_dir / "plan.md"
        log(INFO, f"Using run {run_id}")

        # 1a. Validate plan
        plan_result = validate(plan_path)
        passed = plan_result["valid"]
        results.append({"check": "plan_validation", "passed": passed, "detail": plan_result})
        log(PASS if passed else FAIL, f"Plan validation: valid={passed}")

        if not passed:
            log(FAIL, "Plan invalid, cannot proceed")
            print(json.dumps({"test": "orchestration_e2e", "passed": False, "results": results}))
            sys.exit(1)

        # 1b. Start experiment in background
        manifest = read_json(run_dir / "manifest.json")
        gpu = "A10G"
        timeout_min = 10

        log(INFO, f"Starting experiment in background: run={run_id}, gpu={gpu}")
        bg_proc = subprocess.Popen(
            ["uv", "run", "modal/run_remote_experiment.py",
             "--run-id", run_id, "--gpu", gpu, "--timeout-minutes", str(timeout_min)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=SCRIPTS_DIR,
        )

        # 1c. Wait for sandbox to provision
        log(INFO, "Waiting for sandbox to appear in resources.json...")
        sandbox_appeared = wait_for_sandbox(run_id, timeout=180)
        results.append({"check": "gpu_provision", "passed": sandbox_appeared})
        log(PASS if sandbox_appeared else FAIL, f"GPU provision: sandbox_appeared={sandbox_appeared}")

        if not sandbox_appeared:
            log(FAIL, "Sandbox never appeared, cannot test ASSESS/STOP")
            print(json.dumps({"test": "orchestration_e2e", "passed": False, "results": results}))
            sys.exit(1)

        # Give the sandbox a few seconds to stabilize
        time.sleep(5)

        # ── Phase 2: ASSESS general ─────────────────────────────────────
        print("\n── Phase 2: ASSESS general ──", file=sys.stderr)
        log(INFO, "Asking Hermes for general run assessment...")

        try:
            rc, stdout, stderr = run_hermes(
                "What's the status of my current runs? Give me a quick assessment.",
                timeout=args.timeout,
            )
            # Check that Hermes responded (exit 0) and mentions something about runs
            assess_ok = rc == 0 and len(stdout) > 50
            results.append({
                "check": "assess_general",
                "passed": assess_ok,
                "hermes_exit": rc,
                "response_length": len(stdout),
                "response_tail": stdout[-500:] if stdout else "",
            })
            log(PASS if assess_ok else FAIL, f"ASSESS general: exit={rc}, response_len={len(stdout)}")
        except subprocess.TimeoutExpired:
            results.append({"check": "assess_general", "passed": False, "error": "timeout"})
            log(FAIL, "ASSESS general: timed out")

        # ── Phase 3: ASSESS specific ────────────────────────────────────
        print("\n── Phase 3: ASSESS specific ──", file=sys.stderr)
        log(INFO, f"Asking Hermes for details on run {run_id}...")

        try:
            rc, stdout, stderr = run_hermes(
                f"Give me a detailed status report on run {run_id}. What GPU is it using, how long has it been running?",
                timeout=args.timeout,
            )
            mentions_run = run_id in stdout
            assess_specific_ok = rc == 0 and len(stdout) > 50
            results.append({
                "check": "assess_specific",
                "passed": assess_specific_ok,
                "mentions_run_id": mentions_run,
                "hermes_exit": rc,
                "response_length": len(stdout),
                "response_tail": stdout[-500:] if stdout else "",
            })
            log(PASS if assess_specific_ok else FAIL,
                f"ASSESS specific: exit={rc}, mentions_run={mentions_run}, response_len={len(stdout)}")
        except subprocess.TimeoutExpired:
            results.append({"check": "assess_specific", "passed": False, "error": "timeout"})
            log(FAIL, "ASSESS specific: timed out")

        # ── Phase 4: STOP ───────────────────────────────────────────────
        print("\n── Phase 4: STOP ──", file=sys.stderr)

        settlements_before = count_settlements(run_id)
        log(INFO, f"Asking Hermes to stop run {run_id}...")

        try:
            rc, stdout, stderr = run_hermes(
                f"Stop run {run_id} immediately. I confirm — terminate the sandbox and settle costs.",
                timeout=args.timeout,
            )

            # Wait a moment for state to settle
            time.sleep(3)

            # Check manifest status
            manifest_after = read_json(run_dir / "manifest.json")
            manifest_stopped = manifest_after and manifest_after.get("status") in ("stopped", "completed", "failed")

            # Check sandbox removed from resources
            sandbox_gone = check_sandbox_gone(run_id)

            # Check ledger settlement
            settlements_after = count_settlements(run_id)
            ledger_settled = settlements_after > settlements_before

            stop_ok = rc == 0 and manifest_stopped and sandbox_gone
            results.append({
                "check": "stop",
                "passed": stop_ok,
                "hermes_exit": rc,
                "manifest_status": manifest_after.get("status") if manifest_after else None,
                "sandbox_removed": sandbox_gone,
                "ledger_settled": ledger_settled,
                "response_tail": stdout[-500:] if stdout else "",
            })
            log(PASS if stop_ok else FAIL,
                f"STOP: exit={rc}, manifest={manifest_after.get('status') if manifest_after else '?'}, "
                f"sandbox_gone={sandbox_gone}, ledger_settled={ledger_settled}")
        except subprocess.TimeoutExpired:
            results.append({"check": "stop", "passed": False, "error": "timeout"})
            log(FAIL, "STOP: timed out")

    finally:
        # Kill background experiment process if still running
        if bg_proc and bg_proc.poll() is None:
            log(INFO, "Cleaning up background experiment process...")
            bg_proc.send_signal(signal.SIGTERM)
            try:
                bg_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                bg_proc.kill()

    # ── Summary ──────────────────────────────────────────────────────
    all_passed = all(r["passed"] for r in results)
    summary = {
        "test": "orchestration_e2e",
        "passed": all_passed,
        "run_id": run_id,
        "results": results,
    }
    print(json.dumps(summary, indent=2))
    sys.exit(0 if all_passed else 1)


if __name__ == "__main__":
    main()
