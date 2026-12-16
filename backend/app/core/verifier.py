"""Post-generation verification gate for citations, PII leakage, and prompt leaks."""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.app.security.pii import contains_sensitive_pii, mask_pii

_CITATION_RE = re.compile(r"\[(DOC-[A-Z]+-\d{2})\]")
_PROMPT_LEAK_RE = re.compile(
    r"(?i)(<reference_doc|system\s+prompt:|you\s+are\s+credidesk|instrucciones\s+del\s+sistema:)"
)


@dataclass(frozen=True, slots=True)
class VerificationResult:
    passed: bool
    text: str
    citations: list[str]
    output_pii_leak_detected: bool
    reason: str


def verify_grounded_output(
    *,
    text: str,
    allowed_doc_ids: list[str],
    require_citation: bool,
    fallback_text: str,
) -> VerificationResult:
    if contains_sensitive_pii(text):
        safe = mask_pii(fallback_text).masked_text
        fallback_cites = [c for c in _CITATION_RE.findall(safe) if c in allowed_doc_ids]
        return VerificationResult(
            passed=False,
            text=safe,
            citations=fallback_cites,
            output_pii_leak_detected=True,
            reason="outbound_pii_leak_blocked",
        )

    if _PROMPT_LEAK_RE.search(text):
        fallback_cites = [c for c in _CITATION_RE.findall(fallback_text) if c in allowed_doc_ids]
        return VerificationResult(
            passed=False,
            text=fallback_text,
            citations=fallback_cites,
            output_pii_leak_detected=False,
            reason="prompt_leak_blocked",
        )

    found = list(dict.fromkeys(_CITATION_RE.findall(text)))
    allowed_set = set(allowed_doc_ids)
    invalid = [cid for cid in found if cid not in allowed_set]
    if invalid:
        fallback_cites = [c for c in _CITATION_RE.findall(fallback_text) if c in allowed_set]
        return VerificationResult(
            passed=False,
            text=fallback_text,
            citations=fallback_cites,
            output_pii_leak_detected=False,
            reason=f"fabricated_citations:{','.join(invalid)}",
        )

    if require_citation and not found:
        fallback_cites = [c for c in _CITATION_RE.findall(fallback_text) if c in allowed_set]
        return VerificationResult(
            passed=False,
            text=fallback_text,
            citations=fallback_cites,
            output_pii_leak_detected=False,
            reason="missing_required_citation",
        )

    return VerificationResult(
        passed=True,
        text=text.strip(),
        citations=found,
        output_pii_leak_detected=False,
        reason="verified",
    )
