#!/usr/bin/env python3
"""Show current Stripe account info."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import emit, fail


def main() -> None:
    parser = argparse.ArgumentParser(description="Show current Stripe account info")
    parser.parse_args()

    key = os.environ.get("STRIPE_SECRET_KEY", "").strip()
    if not key:
        fail(
            "STRIPE_SECRET_KEY not set. "
            "Export it or add it to .env before running this script."
        )

    import stripe
    stripe.api_key = key

    try:
        account = stripe.Account.retrieve()
    except Exception as exc:
        fail(f"Failed to retrieve Stripe account: {exc}")

    bp = account.business_profile
    emit({
        "id": account.id,
        "business_name": bp.name if bp else None,
        "business_url": bp.url if bp else None,
        "charges_enabled": account.charges_enabled,
        "country": account.country,
        "default_currency": account.default_currency,
        "email": account.email,
        "livemode": not key.startswith("sk_test_"),
        "testmode": key.startswith("sk_test_"),
    })


if __name__ == "__main__":
    main()
