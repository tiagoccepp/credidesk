"""Automated secret hygiene gate ensuring zero credentials exist in the repository."""

from __future__ import annotations

from scripts.check_secrets import scan_repository


def test_repository_contains_no_leaked_secrets():
    findings = scan_repository()
    assert findings == [], f"Unexpected secret findings: {findings}"
