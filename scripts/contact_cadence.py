#!/usr/bin/env python3
"""contact-cadence — find the relationships that have gone quiet without anyone deciding.

Relationships lapse by omission. Nobody chooses to stop talking to someone; the gap
just widens until reaching out feels awkward. This compares an intended rhythm per
contact against when you last actually spoke, and names the ones that slipped.

Offline. Read-only. Never sends anything.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

from scoutkit import Finding, Report, Severity, read_json  # noqa: E402
from scoutkit.automation import cadence_days, describe_schedule, overdue_after  # noqa: E402
from scoutkit.cli import run  # noqa: E402
from scoutkit.io import EvidenceError  # noqa: E402

SKILL = "contact-cadence"
TITLE = "Contact Cadence — relationships that have gone quiet"

NAME_KEYS = ("name", "contact", "person", "id")
CADENCE_KEYS = ("cadence", "frequency", "every", "schedule")
LAST_KEYS = ("last_contact", "lastContact", "last_observed", "last", "lastInteraction")
IMPORTANCE = {"high": 3, "medium": 2, "low": 1}


def _parse_date(value: Any) -> date | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            return datetime.strptime(text[:10], "%Y-%m-%d").date()
        except ValueError:
            return None
    return parsed.astimezone(timezone.utc).date() if parsed.tzinfo else parsed.date()


def _first(record: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
    return None


def load_contacts(path: str) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        raise EvidenceError(f"no such path: {p}")
    payload = read_json(p)
    if isinstance(payload, dict):
        for key in ("contacts", "people", "items"):
            if key in payload:
                payload = payload[key]
                break
        else:
            payload = [payload]
    if not isinstance(payload, list):
        raise EvidenceError("contacts must be a list of objects")

    contacts: list[dict[str, Any]] = []
    for index, item in enumerate(payload, start=1):
        if not isinstance(item, dict):
            raise EvidenceError("each contact must be a JSON object")
        raw = _first(item, CADENCE_KEYS)
        contacts.append({
            "name": str(_first(item, NAME_KEYS) or f"contact-{index}"),
            "cadence": describe_schedule(raw),
            "expected_days": cadence_days(raw),
            "last": _parse_date(_first(item, LAST_KEYS)),
            "importance": str(item.get("importance") or "medium").lower(),
            "context": str(item.get("context") or item.get("note") or "").strip(),
        })
    if not contacts:
        raise EvidenceError(f"no contacts found in {p}")
    return contacts


def analyze(args: argparse.Namespace) -> Report:
    contacts = load_contacts(args.input)
    supplied = getattr(args, "as_of", None)
    as_of = _parse_date(supplied)
    if supplied and as_of is None:
        raise EvidenceError(f"--as-of is not a date: {supplied}")
    today = as_of or datetime.now(timezone.utc).date()

    report = Report(skill=SKILL, subject=str(Path(args.input).name))

    def add(code: str, severity: str, title: str, detail: str, locator: str, fix: str) -> None:
        report.add(Finding(code=code, severity=severity, title=title,
                           detail=detail, locator=locator, recommendation=fix))

    ledger: list[dict[str, Any]] = []
    for contact in contacts:
        name, expected, last = contact["name"], contact["expected_days"], contact["last"]
        age = (today - last).days if last else None
        weight = IMPORTANCE.get(contact["importance"], 2)
        status = "unknown"

        if expected is None:
            status = "no cadence"
            add("CT004", Severity.LOW, "No intended rhythm declared",
                f"'{name}' has no cadence, so there is nothing to have slipped from. Contacts "
                f"without an intended rhythm are the ones that quietly lapse.",
                name, "State a rhythm you would actually keep, even 'every 3 months'.")
        elif last is None:
            status = "never recorded"
            add("CT003", Severity.MEDIUM, "No contact ever recorded",
                f"'{name}' has an intended rhythm of {contact['cadence']} but no record of a "
                f"conversation ever happening.",
                name, "Either log the last real contact or drop them from the list.")
        else:
            limit = overdue_after(expected)
            if age > limit * 2:
                status = "gone quiet"
                add("CT002", Severity.HIGH if weight == 3 else Severity.MEDIUM,
                    "Relationship has gone quiet",
                    f"'{name}' was meant to be {contact['cadence']} (about every "
                    f"{expected:.0f} days) and it has been {age} days — more than four intervals.",
                    name, "Reach out or retire the intention. Leaving it in the list keeps the "
                          "guilt without the relationship.")
            elif age > limit:
                status = "overdue"
                add("CT001", Severity.MEDIUM if weight == 3 else Severity.LOW,
                    "Contact is overdue",
                    f"'{name}' was meant to be {contact['cadence']} (about every "
                    f"{expected:.0f} days) and it has been {age} days.",
                    name, "Send something short. Overdue is cheap to fix; quiet is not.")
            else:
                status = "in rhythm"

        ledger.append({
            "contact": name, "cadence": contact["cadence"], "expected_days": expected,
            "last_contact": last.isoformat() if last else None, "days_since": age,
            "importance": contact["importance"], "status": status, "context": contact["context"] or None,
        })

    counts: dict[str, int] = {}
    for row in ledger:
        counts[row["status"]] = counts.get(row["status"], 0) + 1

    def sort_key(row: dict[str, Any]) -> tuple:
        return (-IMPORTANCE.get(row["importance"], 2), row["days_since"] is None, -(row["days_since"] or 0))

    report.sections["contacts"] = sorted(ledger, key=sort_key)
    report.summary = {
        "contacts": len(ledger),
        "in_rhythm": counts.get("in rhythm", 0),
        "overdue": counts.get("overdue", 0),
        "gone_quiet": counts.get("gone quiet", 0),
        "statuses": counts,
    }
    report.note("Only what you logged is visible. A conversation that happened and was never "
                "recorded looks identical to one that never happened.")
    report.note("Nothing is sent. This names people; reaching out stays a human act.")
    report.decide_verdict()
    return report


def _extend(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--as-of", help="treat this ISO date as today, for reproducible runs")


def main(argv: list[str] | None = None) -> int:
    return run(
        argv, skill=SKILL, title=TITLE,
        description="Compare intended contact rhythm against when you last actually spoke.",
        analyze=analyze, extend=_extend,
    )


if __name__ == "__main__":
    raise SystemExit(main())
