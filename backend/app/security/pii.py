"""PII detection and redaction boundary before LLM calls or audit logging."""

from __future__ import annotations

import re
from dataclasses import dataclass

_PAN_CANDIDATE_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_CI_FORMATTED_RE = re.compile(r"\b(?:\d\.\d{3}\.\d{3}-\d|\d{7}-\d)\b")
_CI_LABELED_RE = re.compile(
    r"(?i)\b(c\.?i\.?|c[eé]dula|documento|dni)\s*([:#-]?)\s*(\d{1}\.?\d{3}\.?\d{3}-?\d|\d{7,8})\b"
)
_CVV_RE = re.compile(
    r"(?i)\b(cvv|cvc|c[oó]digo de seguridad|cod\.?\s*seguridad)\s*(?:es\s+|[:#=-]\s*)?(\d{3,4})\b"
)
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_UY_PHONE_RE = re.compile(r"(?:\+598[\s-]?|0)9\d[\s-]?\d{3}[\s-]?\d{3}\b")


@dataclass(frozen=True, slots=True)
class PIIMaskResult:
    masked_text: str
    detected_types: list[str]


def _luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    reverse = digits[::-1]
    for idx, ch in enumerate(reverse):
        n = ord(ch) - 48
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def mask_pii(text: str) -> PIIMaskResult:
    detected: list[str] = []

    def _mark(kind: str) -> None:
        if kind not in detected:
            detected.append(kind)

    def _replace_pan(match: re.Match[str]) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D", "", raw)
        if _luhn_valid(digits):
            _mark("pan")
            return "[PAN_REDACTED]"
        return raw

    out = _PAN_CANDIDATE_RE.sub(_replace_pan, text)

    if _EMAIL_RE.search(out):
        _mark("email")
        out = _EMAIL_RE.sub("[EMAIL_REDACTED]", out)

    if _UY_PHONE_RE.search(out):
        _mark("phone_uy")
        out = _UY_PHONE_RE.sub("[PHONE_REDACTED]", out)

    if _CI_FORMATTED_RE.search(out):
        _mark("ci_uy")
        out = _CI_FORMATTED_RE.sub("[CI_REDACTED]", out)

    def _replace_labeled_ci(match: re.Match[str]) -> str:
        _mark("ci_uy")
        sep = match.group(2)
        prefix = f"{match.group(1)}{sep} " if sep else f"{match.group(1)} "
        return f"{prefix}[CI_REDACTED]"

    out = _CI_LABELED_RE.sub(_replace_labeled_ci, out)

    def _replace_cvv(match: re.Match[str]) -> str:
        _mark("cvv")
        return f"{match.group(1)} [CVV_REDACTED]"

    out = _CVV_RE.sub(_replace_cvv, out)

    return PIIMaskResult(masked_text=out, detected_types=detected)


def contains_sensitive_pii(text: str) -> bool:
    """Check outbound text for raw PAN, Uruguayan CI, or CVV leakage."""
    result = mask_pii(text)
    return any(kind in {"pan", "ci_uy", "cvv"} for kind in result.detected_types)
