#!/usr/bin/env python3
"""Check whether the current balance covers a requested amount."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import compute_balance, emit, load_ledger


def main() -> None:
    parser = argparse.ArgumentParser(description="Check budget for a requested amount")
    parser.add_argument("--amount", required=True, type=float, help="Requested amount in USD")
    args = parser.parse_args()

    ledger = load_ledger()
    balance = compute_balance(ledger)
    shortfall = max(0.0, args.amount - balance)

    emit({
        "approved": balance >= args.amount,
        "balance_usd": round(balance, 4),
        "requested_usd": args.amount,
        "shortfall_usd": round(shortfall, 4),
    })


if __name__ == "__main__":
    main()
