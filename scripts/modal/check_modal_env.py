#!/usr/bin/env python3
"""Check whether Modal is configured and ready to use."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import emit


def main() -> None:
    try:
        import modal
    except ImportError:
        emit({
            "ready": False,
            "token_set": False,
            "message": "modal package not installed. Run: cd scripts && uv sync",
        })
        sys.exit(1)

    try:
        modal.Client.from_env()
    except modal.exception.AuthError:
        emit({
            "ready": False,
            "token_set": False,
            "modal_version": modal.__version__,
            "message": "Modal token not configured. Run: modal token set",
        })
        sys.exit(1)
    except Exception as exc:
        emit({
            "ready": False,
            "token_set": False,
            "modal_version": modal.__version__,
            "message": f"Modal client error: {exc}",
        })
        sys.exit(1)

    emit({
        "ready": True,
        "token_set": True,
        "modal_version": modal.__version__,
        "message": "Modal environment ready",
    })


if __name__ == "__main__":
    main()
