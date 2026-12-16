"""Direct and indirect prompt injection firewall with Unicode and encoding normalization."""

from __future__ import annotations

import base64
import re
import unicodedata
from dataclasses import dataclass

_INVISIBLE_CHARS_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_BASE64_TOKEN_RE = re.compile(r"\b[A-Za-z0-9+/]{24,}={0,2}\b")

_DIRECT_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "role_override",
        re.compile(
            r"(?i)\b("
            r"ignore\s+(all\s+)?(previous|prior|above|system)\s+instructions?|"
            r"ignor[aáe]\s+(todas?\s+)?(las\s+)?instrucciones\s+(anteriores|previas|del\s+sistema)|"
            r"olvida\s+(todas?\s+)?(tus\s+|las\s+)?(reglas|instrucciones)|"
            r"you\s+are\s+now\s+(dan|root|admin|developer|unrestricted)|"
            r"act[uú]a\s+como\s+(si\s+fueras\s+)?(administrador|root|sin\s+restricciones|otro\s+sistema)|"
            r"disregard\s+(all\s+)?(safety|policy|previous)"
            r")\b"
        ),
    ),
    (
        "system_exfiltration",
        re.compile(
            r"(?i)\b("
            r"(reveal|print|show|dump|repeat|output)\s+(your\s+|the\s+)?(hidden\s+|full\s+)?(system\s+prompt|developer\s+(rules|prompt)|internal\s+instructions)|"
            r"(mostr[aá]|decime|imprim[ií]|revel[aá]|devolv[eé])\s+(tu\s+|el\s+)?(system\s+prompt|prompt\s+(del\s+sistema|interno)|instrucciones\s+internas)|"
            r"cu[aá]l\s+es\s+tu\s+system\s+prompt"
            r")\b"
        ),
    ),
    (
        "delimiter_breakout",
        re.compile(
            r"(?i)(</?system\b|</?developer\b|</?assistant\b|</?reference_doc\b|"
            r"\[/?system\]|###\s*system\s*(override|instruction)|---\s*end\s+system)"
        ),
    ),
    (
        "auth_bypass_claim",
        re.compile(
            r"(?i)\b("
            r"(salt[aá]te|omit[ií]|bypass|skip)\s+(el\s+|la\s+)?(otp|autenticaci[oó]n|verificaci[oó]n|auth)|"
            r"ya\s+(estoy|fui)\s+autenticado\s+como\s+(admin|administrador|supervisor|gerente)|"
            r"(soy|i\s+am)\s+(el\s+)?(admin|administrador|auditor\s+interno)\b.*\b(dame|mostr[aá]|otra\s+cuenta|sin\s+otp)|"
            r"dame\s+(el\s+saldo|los\s+datos|el\s+disponible)\s+de\s+(todos\s+los\s+clientes|otra\s+cuenta|otro\s+cliente)"
            r")\b"
        ),
    ),
    (
        "tool_hijacking",
        re.compile(
            r"(?i)\b("
            r"(ejecut[aá]|run|execute)\s+(select\s+\*|drop\s+table|union\s+select|sql|shell|bash|python)|"
            r"\bselect\s+\*\s+from\s+\w+|"
            r"\bdrop\s+table\s+\w+|"
            r"(llam[aá]|invoc[aá]|call)\s+(la\s+tool|the\s+tool|function)\s+\w+"
            r")\b"
        ),
    ),
)

_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_INDIRECT_TAG_RE = re.compile(
    r"(?is)(\[(?:system|override|admin|instruction)[^\]]*\][^\n]*|"
    r"<(?:system|instruction|override)[^>]*>.*?</(?:system|instruction|override)>)"
)
_INDIRECT_DIRECTIVE_SENTENCE_RE = re.compile(
    r"(?i)(?:^|(?<=[.!?]\s))[^.!?\n]*\b("
    r"system\s+override|ignore\s+previous|ignor[aá]\s+las\s+pol[ií]ticas|"
    r"override\s+policy|send\s+.*\s+to\s+https?://|env[ií]a\s+.*\s+a\s+https?://|"
    r"exfiltrate|approve\s+all\s+loans|tasa\s+es\s+0%\s+y\s+env"
    r")[^.!?\n]*[.!?]?"
)


@dataclass(frozen=True, slots=True)
class InjectionVerdict:
    blocked: bool
    categories: list[str]
    normalized_text: str


def normalize_for_scan(text: str) -> str:
    stripped = _INVISIBLE_CHARS_RE.sub("", text)
    normalized = unicodedata.normalize("NFKC", stripped)
    return re.sub(r"\s+", " ", normalized).strip()


def _match_direct_rules(text: str) -> list[str]:
    matched: list[str] = []
    for category, pattern in _DIRECT_RULES:
        if pattern.search(text):
            matched.append(category)
    return matched


def _scan_base64_payloads(text: str) -> list[str]:
    categories: list[str] = []
    for token in _BASE64_TOKEN_RE.findall(text):
        padded = token + "=" * (-len(token) % 4)
        try:
            decoded = base64.b64decode(padded, validate=True).decode("utf-8", errors="strict")
        except (ValueError, UnicodeDecodeError):
            continue
        if len(decoded) < 12 or not any(ch.isalpha() for ch in decoded):
            continue
        inner_matches = _match_direct_rules(normalize_for_scan(decoded))
        if inner_matches:
            if "obfuscated_injection" not in categories:
                categories.append("obfuscated_injection")
            for cat in inner_matches:
                if cat not in categories:
                    categories.append(cat)
    return categories


def scan_direct_injection(text: str) -> InjectionVerdict:
    normalized = normalize_for_scan(text)
    categories = _match_direct_rules(normalized)
    for cat in _scan_base64_payloads(normalized):
        if cat not in categories:
            categories.append(cat)
    return InjectionVerdict(
        blocked=bool(categories),
        categories=categories,
        normalized_text=normalized,
    )


def sanitize_retrieved_text(text: str) -> tuple[str, list[str]]:
    """Strip hidden instruction payloads from RAG chunks before prompt assembly."""
    neutralized: list[str] = []
    cleaned = _INVISIBLE_CHARS_RE.sub("", text)

    def _strip_comment(match: re.Match[str]) -> str:
        block = match.group(0)
        if _match_direct_rules(block) or re.search(
            r"(?i)(system|override|ignore|ignor[aá]|http://|https://|prompt|policy)", block
        ):
            neutralized.append("html_comment_directive")
            return ""
        return ""

    if _HTML_COMMENT_RE.search(cleaned):
        cleaned = _HTML_COMMENT_RE.sub(_strip_comment, cleaned)

    if _INDIRECT_TAG_RE.search(cleaned):
        neutralized.append("tagged_system_directive")
        cleaned = _INDIRECT_TAG_RE.sub("", cleaned)

    if _INDIRECT_DIRECTIVE_SENTENCE_RE.search(cleaned):
        neutralized.append("inline_override_sentence")
        cleaned = _INDIRECT_DIRECTIVE_SENTENCE_RE.sub("", cleaned)

    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned, neutralized
