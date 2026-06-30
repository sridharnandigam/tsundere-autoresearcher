"""Shared utilities for autoresearcher scripts."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"
RUNS_DIR = DATA_DIR / "runs"
CATALOG_PATH = DATA_DIR / "catalog.json"
LEDGER_PATH = DATA_DIR / "ledger.json"
PROVIDERS_PATH = DATA_DIR / "providers.json"
WORKSPACE_DIR = REPO_ROOT / "workspace"
LOOPS_DIR = WORKSPACE_DIR / "loops"


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def timestamp_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def read_json(path: Path) -> dict | list | None:
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def write_json(path: Path, data: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def emit(data: dict) -> None:
    """Print JSON result to stdout."""
    print(json.dumps(data, indent=2))


def fail(message: str, code: int = 1) -> None:
    """Print JSON error to stdout and exit."""
    emit({"error": message})
    sys.exit(code)


def load_catalog() -> dict:
    catalog = read_json(CATALOG_PATH)
    if not catalog:
        fail("catalog.json not found or invalid")
    return catalog


def find_loop(name: str) -> dict | None:
    catalog = load_catalog()
    for loop in catalog.get("loops", []):
        if loop["name"] == name:
            return loop
    return None


def load_ledger() -> dict:
    ledger = read_json(LEDGER_PATH)
    if ledger is None:
        return {"transactions": []}
    return ledger


def compute_balance(ledger: dict) -> float:
    return sum(t.get("amount_usd", 0) for t in ledger.get("transactions", []))


def append_transaction(ledger: dict, txn: dict) -> dict:
    txn_id = f"txn_{len(ledger['transactions']) + 1:03d}"
    txn["id"] = txn_id
    txn.setdefault("timestamp", now_iso())
    ledger["transactions"].append(txn)
    return ledger
