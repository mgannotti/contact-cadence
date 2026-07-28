"""Tests for contact-cadence."""

from __future__ import annotations

import json

import pytest

import contact_cadence as ct
from scoutkit.io import EvidenceError

TODAY = "2026-07-27"


def analyze(contacts, tmp_path, as_of=TODAY):
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"contacts": contacts}), encoding="utf-8")
    return ct.analyze(ct.argparse.Namespace(input=str(path), as_of=as_of))


def codes(report) -> set[str]:
    return {f.code for f in report.findings}


def status_of(report, name: str) -> str:
    return next(r["status"] for r in report.sections["contacts"] if r["contact"] == name)


class TestRhythm:
    def test_a_contact_in_rhythm_is_not_flagged(self, tmp_path):
        report = analyze([{"name": "Avery", "cadence": "every 2 weeks", "last_contact": "2026-07-24"}], tmp_path)
        assert not codes(report)
        assert status_of(report, "Avery") == "in rhythm"

    def test_an_overdue_contact_is_flagged(self, tmp_path):
        report = analyze([{"name": "Sam", "cadence": "every month", "last_contact": "2026-05-20"}], tmp_path)
        assert "CT001" in codes(report)
        assert status_of(report, "Sam") == "overdue"

    def test_a_long_gap_becomes_gone_quiet(self, tmp_path):
        report = analyze([{"name": "Jordan", "cadence": "every month",
                           "last_contact": "2026-01-02"}], tmp_path)
        assert "CT002" in codes(report)
        assert status_of(report, "Jordan") == "gone quiet"

    def test_importance_raises_severity(self, tmp_path):
        high = analyze([{"name": "A", "cadence": "every month", "last_contact": "2026-01-02",
                         "importance": "high"}], tmp_path)
        low = analyze([{"name": "A", "cadence": "every month", "last_contact": "2026-01-02",
                        "importance": "low"}], tmp_path)
        assert any(f.severity == "high" for f in high.findings)
        assert all(f.severity != "high" for f in low.findings)

    def test_one_missed_interval_is_not_reported(self, tmp_path):
        report = analyze([{"name": "A", "cadence": "every 2 weeks", "last_contact": "2026-07-15"}], tmp_path)
        assert "CT001" not in codes(report)


class TestMissingData:
    def test_no_cadence_is_reported(self, tmp_path):
        report = analyze([{"name": "Casey", "last_contact": "2026-07-01"}], tmp_path)
        assert "CT004" in codes(report)
        assert status_of(report, "Casey") == "no cadence"

    def test_never_contacted_is_reported(self, tmp_path):
        report = analyze([{"name": "Riley", "cadence": "quarterly"}], tmp_path)
        assert "CT003" in codes(report)
        assert status_of(report, "Riley") == "never recorded"

    def test_an_unreadable_cadence_is_not_guessed_at(self, tmp_path):
        report = analyze([{"name": "R", "cadence": "now and then", "last_contact": "2026-01-01"}], tmp_path)
        assert "CT004" in codes(report)
        assert "CT001" not in codes(report)


class TestLoading:
    def test_a_bare_list_is_accepted(self, tmp_path):
        path = tmp_path / "c.json"
        path.write_text(json.dumps([{"name": "A", "cadence": "every month",
                                     "last_contact": "2026-07-20"}]), encoding="utf-8")
        report = ct.analyze(ct.argparse.Namespace(input=str(path), as_of=TODAY))
        assert report.summary["contacts"] == 1

    def test_an_empty_list_is_an_evidence_error(self, tmp_path):
        path = tmp_path / "c.json"
        path.write_text(json.dumps({"contacts": []}), encoding="utf-8")
        with pytest.raises(EvidenceError):
            ct.load_contacts(str(path))

    def test_missing_file_is_an_evidence_error(self, tmp_path):
        with pytest.raises(EvidenceError):
            ct.load_contacts(str(tmp_path / "absent.json"))

    def test_a_bad_as_of_is_an_evidence_error(self, tmp_path):
        with pytest.raises(EvidenceError):
            analyze([{"name": "A", "cadence": "every month"}], tmp_path, as_of="nope")

    def test_date_only_values_are_not_timezone_shifted(self, tmp_path):
        report = analyze([{"name": "A", "cadence": "every month", "last_contact": TODAY}], tmp_path)
        assert next(r["days_since"] for r in report.sections["contacts"]) == 0


class TestReportContract:
    def test_important_contacts_sort_first(self, tmp_path):
        report = analyze([
            {"name": "low", "cadence": "every month", "last_contact": "2026-01-01", "importance": "low"},
            {"name": "high", "cadence": "every month", "last_contact": "2026-07-20", "importance": "high"},
        ], tmp_path)
        assert report.sections["contacts"][0]["contact"] == "high"

    def test_summary_counts_add_up(self, tmp_path):
        report = analyze([
            {"name": "a", "cadence": "every month", "last_contact": "2026-07-20"},
            {"name": "b", "cadence": "every month", "last_contact": "2026-05-20"},
        ], tmp_path)
        assert report.summary["contacts"] == 2
        assert report.summary["in_rhythm"] == 1
        assert report.summary["overdue"] == 1

    def test_it_never_claims_to_send(self, tmp_path):
        report = analyze([{"name": "A", "cadence": "every month", "last_contact": "2026-07-20"}], tmp_path)
        assert any("Nothing is sent" in n for n in report.notes)


class TestBundledExample:
    def test_the_example_surfaces_its_planted_defects(self, template):
        path = template("contact-cadence", "contacts.example.json")
        report = ct.analyze(ct.argparse.Namespace(input=str(path), as_of=TODAY))
        assert {"CT002", "CT003", "CT004"} <= codes(report)
