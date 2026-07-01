#!/usr/bin/env python3
"""Create a Stripe Checkout session and wait for payment.

On successful payment, appends a credit transaction to the ledger.
Prints the checkout URL to stderr so the user can open it in a browser.

For test mode, use card 4242 4242 4242 4242, any future expiry, any CVC.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import (
    LEDGER_PATH,
    append_transaction,
    compute_balance,
    emit,
    fail,
    load_ledger,
    write_json,
)

POLL_TIMEOUT_SECONDS = 600
POLL_INTERVAL_SECONDS = 4


def require_stripe_key() -> str:
    key = os.environ.get("STRIPE_SECRET_KEY", "").strip()
    if not key:
        fail(
            "STRIPE_SECRET_KEY not set. "
            "Export it or add it to .env before running this script."
        )
    return key


def create_session(amount: float, description: str):
    import stripe

    try:
        session = stripe.checkout.Session.create(
            mode="payment",
            line_items=[{
                "price_data": {
                    "currency": "usd",
                    "unit_amount": int(amount * 100),
                    "product_data": {"name": description},
                },
                "quantity": 1,
            }],
            success_url="https://example.com/success",
            cancel_url="https://example.com/cancel",
        )
    except Exception as exc:
        fail(f"Stripe session creation failed: {exc}")
    return session


def poll_session(session_id: str, timeout: int, interval: int):
    import stripe

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            session = stripe.checkout.Session.retrieve(session_id)
        except Exception as exc:
            fail(f"Stripe session retrieval failed: {exc}")

        if session.payment_status == "paid":
            return session

        if session.status == "expired":
            fail(
                f"Checkout session expired (id: {session_id}). "
                "Create a new session to try again."
            )

        time.sleep(interval)

    fail(
        f"Timed out after {timeout}s waiting for payment on session {session_id}. "
        "The checkout URL may still be valid — open it manually to complete payment, "
        "then manually add a credit transaction to the ledger."
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create Stripe Checkout session and record payment to ledger"
    )
    parser.add_argument("--amount", required=True, type=float, help="Amount in USD")
    parser.add_argument(
        "--description",
        default="Autoresearch Credits",
        help="Product description shown on checkout page",
    )
    args = parser.parse_args()

    if args.amount <= 0:
        fail("Amount must be positive")

    api_key = require_stripe_key()
    import stripe
    stripe.api_key = api_key

    ledger = load_ledger()
    balance = compute_balance(ledger)
    print(
        f"Current balance: ${balance:.2f}. "
        f"Creating checkout for ${args.amount:.2f}...",
        file=sys.stderr,
    )

    session = create_session(args.amount, args.description)
    print(f"\nCheckout URL: {session.url}", file=sys.stderr)
    print(
        "Open the URL above to complete payment.\n"
        "For test mode, use card 4242 4242 4242 4242, any future expiry, any CVC.\n"
        f"Waiting up to {POLL_TIMEOUT_SECONDS // 60} minutes...",
        file=sys.stderr,
    )

    paid_session = poll_session(session.id, POLL_TIMEOUT_SECONDS, POLL_INTERVAL_SECONDS)

    ledger = load_ledger()
    ledger = append_transaction(ledger, {
        "type": "credit",
        "amount_usd": args.amount,
        "source": "stripe_checkout",
        "stripe_session_id": paid_session.id,
        "stripe_payment_intent": paid_session.payment_intent,
        "stripe_payment_status": paid_session.payment_status,
        "description": args.description,
    })
    write_json(LEDGER_PATH, ledger)

    new_balance = compute_balance(ledger)
    print(f"\nPayment received! New balance: ${new_balance:.2f}", file=sys.stderr)

    emit({
        "status": "paid",
        "amount_usd": args.amount,
        "balance_usd": round(new_balance, 4),
        "previous_balance_usd": round(balance, 4),
        "stripe_session_id": paid_session.id,
        "stripe_payment_intent": paid_session.payment_intent,
    })


if __name__ == "__main__":
    main()
