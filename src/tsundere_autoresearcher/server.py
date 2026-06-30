#!/usr/bin/env python3
"""Tiny demo server for the Tsundere Autoresearcher MVP.

The implementation intentionally uses only the Python standard library so the
hackathon demo can run without dependency installation.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


REPO_ROOT = Path(__file__).resolve().parents[2]
WEB_ROOT = REPO_ROOT / "web"
WORKSPACE = REPO_ROOT / "workspace"
RUNS_DIR = WORKSPACE / "runs"
REGISTRY_PATH = WORKSPACE / "registry.json"
LOOP_NAME = "nanogpt-smoke"

RUN_STAGES = [
    ("intake", "Clarified objective and rejected the vague parts. You're welcome."),
    ("hypothesis", "Formed a testable hypothesis with success and failure criteria."),
    ("budget_gate", "Estimated local smoke cost at $0.00 and cloud escalation cap at $5.00."),
    ("local_smoke", "Ran deterministic local smoke test and collected placeholder metrics."),
    ("cloud_quote", "Prepared E2B/Runloop sandbox quote through Stripe Projects."),
    ("memo", "Generated research memo with next-step recommendation."),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default
    except json.JSONDecodeError:
        return default


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n")


def load_registry() -> dict[str, Any]:
    registry = read_json(REGISTRY_PATH, {})
    registry.setdefault("runs", [])
    registry.setdefault("budget", {"authorized_usd": 25.0, "spent_usd": 0.0})
    registry.setdefault("cloud", {"provider": "mock", "status": "not_requested"})
    return registry


def save_registry(registry: dict[str, Any]) -> None:
    write_json(REGISTRY_PATH, registry)


def run_dir(run_id: str) -> Path:
    return RUNS_DIR / run_id


def run_path(run_id: str) -> Path:
    return run_dir(run_id) / "run.json"


def list_runs() -> list[dict[str, Any]]:
    registry = load_registry()
    runs: list[dict[str, Any]] = []
    for run_id in registry.get("runs", []):
        run = read_json(run_path(run_id), None)
        if run:
            runs.append(run)
    return sorted(runs, key=lambda item: item.get("created_at", ""), reverse=True)


def append_log(run_id: str, line: str) -> None:
    path = run_dir(run_id) / "logs" / "events.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as handle:
        handle.write(f"{now_iso()} {line}\n")


def write_memo(run: dict[str, Any]) -> None:
    memo = f"""# Research memo: {run["title"]}

## Decision

Run the cheap validation first. Escalate to cloud only if the local smoke signal is positive.

## Hypothesis

{run["hypothesis"]}

## Current result

- Status: {run["status"]}
- Completed stages: {len(run["completed_stages"])}/{len(RUN_STAGES)}
- Estimated local cost: $0.00
- Cloud cap: ${run["budget_cap_usd"]:.2f}

## Tsundere note

This is barely enough evidence to be smug about. Still, it is enough to avoid
lighting GPU money on fire before a smoke test passes.
"""
    (run_dir(run["id"]) / "research_memo.md").write_text(memo)


def advance_run(run_id: str) -> None:
    for stage, message in RUN_STAGES:
        time.sleep(2.2)
        run = read_json(run_path(run_id), None)
        if not run or run.get("status") in {"cancelled", "failed", "completed"}:
            return
        run["status"] = "running"
        run["current_stage"] = stage
        run["completed_stages"].append(
            {"stage": stage, "message": message, "completed_at": now_iso()}
        )
        run["updated_at"] = now_iso()
        if stage == "local_smoke":
            run["metrics"] = {
                "loss_before": 4.22,
                "loss_after": 3.91,
                "tokens_processed": 4096,
                "runtime_seconds": 8,
            }
        append_log(run_id, f"{stage}: {message}")
        write_json(run_path(run_id), run)

    run = read_json(run_path(run_id), None)
    if run:
        run["status"] = "completed"
        run["current_stage"] = "done"
        run["updated_at"] = now_iso()
        write_json(run_path(run_id), run)
        write_memo(run)
        append_log(run_id, "completed: memo written")


def create_run(objective: str, budget_cap_usd: float = 5.0) -> dict[str, Any]:
    safe_objective = objective.strip() or "Run a nanoGPT smoke-test autoresearch loop"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    run_id = f"{stamp}-{LOOP_NAME}"
    hypothesis = (
        "A tiny local nanoGPT-style smoke test can validate the experiment wiring "
        "before spending on cloud compute."
    )
    run = {
        "id": run_id,
        "title": safe_objective,
        "loop": LOOP_NAME,
        "status": "queued",
        "current_stage": "queued",
        "objective": safe_objective,
        "hypothesis": hypothesis,
        "budget_cap_usd": float(budget_cap_usd),
        "provider_target": "e2b/hobby + e2b/sandbox",
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "completed_stages": [],
        "metrics": {},
    }
    write_json(run_path(run_id), run)
    append_log(run_id, "queued: run created from UI/API")
    registry = load_registry()
    registry["runs"].append(run_id)
    save_registry(registry)
    threading.Thread(target=advance_run, args=(run_id,), daemon=True).start()
    return run


def stripe_status() -> dict[str, Any]:
    cmd = ["stripe", "projects", "status"]
    try:
        result = subprocess.run(
            cmd,
            cwd=REPO_ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=20,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return {
            "available": False,
            "status": "unavailable",
            "summary": str(exc),
            "recommended": ["e2b/hobby", "e2b/sandbox"],
        }

    output = result.stdout.strip()
    providers_linked = "No providers linked" not in output
    services_added = "No services added" not in output
    return {
        "available": result.returncode == 0,
        "status": "ready" if providers_linked else "provider_link_required",
        "providers_linked": providers_linked,
        "services_added": services_added,
        "summary": output[-1600:],
        "recommended": ["e2b/hobby", "e2b/sandbox", "runloop/basic", "runloop/sandbox"],
    }


def provision_cloud(provider: str = "mock") -> dict[str, Any]:
    registry = load_registry()
    status = stripe_status()
    if provider == "mock" or status.get("status") != "ready":
        cloud = {
            "provider": "mock-e2b",
            "status": "mock_provisioned",
            "stripe_gate": status,
            "sandbox_id": f"demo-sandbox-{int(time.time())}",
            "spend_cap_usd": 5.0,
            "message": (
                "Mock sandbox launched. Stripe Projects is initialized, but a real "
                "provider link is required before live provisioning."
            ),
            "updated_at": now_iso(),
        }
    else:
        cloud = {
            "provider": provider,
            "status": "ready_for_real_provisioning",
            "stripe_gate": status,
            "recommended_commands": [
                "stripe projects add e2b/hobby --non-interactive --yes",
                "stripe projects add e2b/sandbox --name research-sandbox --non-interactive --yes",
            ],
            "updated_at": now_iso(),
        }
    registry["cloud"] = cloud
    save_registry(registry)
    return cloud


def tsundere_reply(message: str) -> dict[str, Any]:
    lower = message.lower()
    registry = load_registry()
    if any(word in lower for word in ("start", "launch", "run", "experiment")):
        run = create_run(message)
        text = (
            "Fine, I started the autoresearch loop. It is doing the cheap smoke "
            "test first because apparently I have to protect your budget from your ambition."
        )
        return {"mood": "annoyed", "text": text, "run": run}
    if any(word in lower for word in ("cloud", "provision", "stripe", "gpu")):
        cloud = provision_cloud("mock")
        text = (
            "I checked the Stripe provisioning gate. Real cloud needs a linked provider; "
            "for the demo I launched a bounded mock sandbox so the workflow keeps moving."
        )
        return {"mood": "hmph", "text": text, "cloud": cloud}
    if any(word in lower for word in ("budget", "cost", "money")):
        budget = registry["budget"]
        remaining = budget["authorized_usd"] - budget["spent_usd"]
        text = (
            f"Budget: ${budget['authorized_usd']:.2f} authorized, "
            f"${budget['spent_usd']:.2f} spent, ${remaining:.2f} remaining. "
            "Try not to interpret that as permission to be reckless."
        )
        return {"mood": "smile", "text": text, "budget": budget}
    return {
        "mood": "smile",
        "text": (
            "Give me an experiment objective and a budget cap. I will make it staged, "
            "cheap-first, and only slightly judgmental."
        ),
    }


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        parsed = urlparse(path)
        if parsed.path.startswith("/demo/"):
            return str(REPO_ROOT / parsed.path.lstrip("/"))
        clean = parsed.path.lstrip("/") or "index.html"
        return str(WEB_ROOT / clean)

    def send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode())

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/status":
            registry = load_registry()
            self.send_json(
                {
                    "ok": True,
                    "profile": "autoresearcher",
                    "loop": LOOP_NAME,
                    "budget": registry["budget"],
                    "cloud": registry["cloud"],
                    "runs": list_runs(),
                }
            )
        elif path == "/api/runs":
            self.send_json({"runs": list_runs()})
        elif path == "/api/stripe":
            self.send_json(stripe_status())
        else:
            super().do_GET()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            payload = self.read_body()
            if path == "/api/runs":
                run = create_run(
                    str(payload.get("objective", "")),
                    float(payload.get("budget_cap_usd", 5.0)),
                )
                self.send_json(run, 201)
            elif path == "/api/provision":
                self.send_json(provision_cloud(str(payload.get("provider", "mock"))), 201)
            elif path == "/api/chat":
                self.send_json(tsundere_reply(str(payload.get("message", ""))))
            else:
                self.send_json({"error": "not found"}, 404)
        except Exception as exc:  # Keep the demo server from dying on bad input.
            self.send_json({"error": str(exc)}, 400)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=int(os.environ.get("PORT", "8765")), type=int)
    args = parser.parse_args()

    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    if not REGISTRY_PATH.exists():
        save_registry(load_registry())

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Tsundere Autoresearcher running at http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
