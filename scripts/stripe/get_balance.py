#!/usr/bin/env python3
"""Show current autoresearch budget balance."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import compute_balance, emit, load_ledger


def main() -> None:
    parser = argparse.ArgumentParser(description="Show current budget balance")
    parser.parse_args()

    ledger = load_ledger()
    balance = compute_balance(ledger)
    transactions = ledger.get("transactions", [])

    emit({
        "balance_usd": round(balance, 4),
        "transaction_count": len(transactions),
    })


if __name__ == "__main__":
    main()
