#!/usr/bin/env python3
"""Sunday Autoresearcher — demo server.

Thin HTTP server that proxies chat to Hermes (autoresearcher profile) and
serves a dashboard from the V2 data layer. Uses only Python stdlib.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


REPO_ROOT = Path(__file__).resolve().parents[2]
WEB_ROOT = REPO_ROOT / "web"
DATA_DIR = REPO_ROOT / "data"
RUNS_DIR = DATA_DIR / "runs"
LEDGER_PATH = DATA_DIR / "ledger.json"
RESOURCES_PATH = DATA_DIR / "resources.json"
SCRIPTS_DIR = REPO_ROOT / "scripts"

PROFILE_CMD = "autoresearcher"
SKILLS = "autoresearch-experiment-planning,autoresearch-orchestration"

# Strip ANSI escape codes from Hermes output
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# Session state — first call creates a new session, subsequent calls resume it
_session_id: str | None = None
_session_lock = threading.Lock()

# Mood detection keywords (checked against lowercased response)
MOOD_PATTERNS: list[tuple[str, list[str]]] = [
    ("annoyed", ["annoyed", "seriously?", "are you kidding", "vague", "that's not", "not a plan",
                  "not enough", "you can't just", "try again"]),
    ("hmph", ["hmph", "budget", "expensive", "overspend", "waste", "reckless", "insufficient"]),
    ("thinking", ["checking", "looking into", "let me check", "analyzing", "querying",
                   "reading", "pulling"]),
    ("smile", []),  # default fallback
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def detect_mood(text: str) -> str:
    lower = text.lower()
    for mood, keywords in MOOD_PATTERNS:
        if any(kw in lower for kw in keywords):
            return mood
    return "smile"


def chat_hermes(message: str) -> dict[str, Any]:
    """Send a message to Hermes and return the response with mood."""
    global _session_id

    cmd = [
        PROFILE_CMD, "chat",
        "-q", message,
        "-Q",
        "-s", SKILLS,
        "-t", "terminal",
        "--accept-hooks",
        "--yolo",
    ]

    with _session_lock:
        if _session_id:
            cmd.extend(["--resume", _session_id])

    env = os.environ.copy()
    env["HERMES_ACCEPT_HOOKS"] = "1"

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
            timeout=420,
            env=env,
        )
        raw = result.stdout.strip()
        text = ANSI_RE.sub("", raw)

        # Extract session_id from quiet-mode output (first line: "session_id: <id>")
        if text.startswith("session_id:"):
            first_nl = text.find("\n")
            sid_line = text[:first_nl] if first_nl != -1 else text
            sid = sid_line.split(":", 1)[1].strip()
            with _session_lock:
                if not _session_id:
                    _session_id = sid
            text = text[first_nl + 1:].strip() if first_nl != -1 else ""

        if not text and result.returncode != 0:
            stderr_tail = (result.stderr or "")[-200:]
            text = f"Something went wrong on my end. Error: {stderr_tail}"
            return {"response": text, "mood": "annoyed"}

        return {"response": text, "mood": detect_mood(text)}

    except subprocess.TimeoutExpired:
        return {
            "response": "That took too long even for me. Try again, maybe with a simpler question.",
            "mood": "annoyed",
        }
    except FileNotFoundError:
        return {
            "response": f"I can't find the '{PROFILE_CMD}' command. Is Hermes installed?",
            "mood": "annoyed",
        }


def get_dashboard_data() -> dict[str, Any]:
    """Read V2 data layer for the dashboard."""
    # Balance from ledger
    ledger = read_json(LEDGER_PATH)
    balance = 0.0
    transactions = []
    if ledger:
        transactions = ledger.get("transactions", [])
        balance = sum(t.get("amount_usd", 0) for t in transactions)

    # Runs from data/runs/*/manifest.json
    runs = []
    if RUNS_DIR.exists():
        for run_dir in sorted(RUNS_DIR.iterdir(), reverse=True):
            manifest = read_json(run_dir / "manifest.json")
            if not manifest:
                continue
            has_plan = (run_dir / "plan.md").exists()
            plan_text = None
            if has_plan:
                try:
                    plan_text = (run_dir / "plan.md").read_text()
                except OSError:
                    pass
            runs.append({
                "run_id": manifest.get("run_id", run_dir.name),
                "loop": manifest.get("loop", ""),
                "status": manifest.get("status", "unknown"),
                "objective": manifest.get("objective", ""),
                "budget_cap_usd": manifest.get("budget_cap_usd", 0),
                "cost_usd": manifest.get("cost_usd", 0),
                "metrics": manifest.get("metrics", {}),
                "created_at": manifest.get("created_at", ""),
                "updated_at": manifest.get("updated_at", ""),
                "current_stage": manifest.get("current_stage", ""),
                "has_plan": has_plan,
                "plan": plan_text,
            })

    # Active resources
    resources = read_json(RESOURCES_PATH) or {"volumes": [], "sandboxes": []}

    return {
        "balance_usd": round(balance, 2),
        "transaction_count": len(transactions),
        "runs": runs,
        "resources": resources,
    }


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        parsed = urlparse(path)
        clean = parsed.path.lstrip("/") or "index.html"
        return str(WEB_ROOT / clean)

    def send_json(self, payload: Any, status: int = 200) -> None:
        body = json.dumps(payload, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def read_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode())

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/dashboard":
            self.send_json(get_dashboard_data())
        else:
            super().do_GET()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            payload = self.read_body()
            if path == "/api/chat":
                message = str(payload.get("message", "")).strip()
                if not message:
                    self.send_json({"error": "Empty message"}, 400)
                    return
                result = chat_hermes(message)
                self.send_json(result)
            else:
                self.send_json({"error": "not found"}, 404)
        except Exception as exc:
            self.send_json({"error": str(exc)}, 500)

    def log_message(self, format: str, *args: Any) -> None:
        # Quieter logging — skip static file requests
        path = args[0] if args else ""
        if isinstance(path, str) and path.startswith("GET /api"):
            return
        super().log_message(format, *args)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sunday Autoresearcher demo server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=int(os.environ.get("PORT", "8765")), type=int)
    args = parser.parse_args()

    if not shutil.which(PROFILE_CMD):
        print(f"Warning: '{PROFILE_CMD}' not found on PATH. Chat will not work.")

    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Sunday Autoresearcher running at http://{args.host}:{args.port}")
    print(f"  Hermes profile: {PROFILE_CMD}")
    print(f"  Session: new (will resume after first message)")
    print(f"  Data: {DATA_DIR}")
    server.serve_forever()


if __name__ == "__main__":
    main()
