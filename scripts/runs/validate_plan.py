#!/usr/bin/env python3
"""Validate an experiment plan.md against the required schema.

Returns JSON with pass/fail, found sections, and any missing fields.
Used by the orchestration skill before START, and by integration tests.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lib.common import emit, fail

REQUIRED_SECTIONS = [
    "Research Question",
    "Hypothesis",
    "Loop",
    "Resources",
    "Success Criteria",
    "Budget",
]

REQUIRED_LOOP_FIELDS = ["Name"]
REQUIRED_RESOURCES_FIELDS = ["GPU", "Timeout"]
REQUIRED_BUDGET_FIELDS = ["Cap"]


def parse_sections(text: str) -> dict[str, str]:
    """Split markdown into {heading: body} pairs."""
    sections: dict[str, str] = {}
    current = None
    lines: list[str] = []

    for line in text.splitlines():
        match = re.match(r"^##\s+(.+)$", line)
        if match:
            if current is not None:
                sections[current] = "\n".join(lines).strip()
            current = match.group(1).strip()
            lines = []
        else:
            lines.append(line)

    if current is not None:
        sections[current] = "\n".join(lines).strip()
    return sections


def find_bold_fields(body: str) -> list[str]:
    """Extract **Field** labels from a section body."""
    return re.findall(r"\*\*(\w[\w\s]*?)\*\*", body)


def validate(plan_path: Path) -> dict:
    if not plan_path.exists():
        return {"valid": False, "error": f"File not found: {plan_path}"}

    text = plan_path.read_text()
    if not text.strip():
        return {"valid": False, "error": "Plan file is empty"}

    sections = parse_sections(text)
    found = list(sections.keys())
    missing_sections = [s for s in REQUIRED_SECTIONS if s not in sections]

    missing_fields: dict[str, list[str]] = {}

    if "Loop" in sections:
        fields = find_bold_fields(sections["Loop"])
        missing = [f for f in REQUIRED_LOOP_FIELDS if f not in fields]
        if missing:
            missing_fields["Loop"] = missing

    if "Resources" in sections:
        fields = find_bold_fields(sections["Resources"])
        missing = [f for f in REQUIRED_RESOURCES_FIELDS if f not in fields]
        if missing:
            missing_fields["Resources"] = missing

    if "Budget" in sections:
        fields = find_bold_fields(sections["Budget"])
        missing = [f for f in REQUIRED_BUDGET_FIELDS if f not in fields]
        if missing:
            missing_fields["Budget"] = missing

    empty_sections = [s for s in REQUIRED_SECTIONS if s in sections and not sections[s]]

    valid = not missing_sections and not missing_fields and not empty_sections

    result: dict = {
        "valid": valid,
        "plan_path": str(plan_path),
        "sections_found": found,
    }
    if missing_sections:
        result["missing_sections"] = missing_sections
    if missing_fields:
        result["missing_fields"] = missing_fields
    if empty_sections:
        result["empty_sections"] = empty_sections

    return result


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Validate an experiment plan.md")
    parser.add_argument("plan_path", help="Path to plan.md file")
    parser.add_argument("--strict", action="store_true", help="Exit nonzero if invalid")
    args = parser.parse_args()

    result = validate(Path(args.plan_path))
    emit(result)

    if args.strict and not result["valid"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
