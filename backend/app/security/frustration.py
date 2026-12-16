"""Deterministic customer anger, dissatisfaction, and regulatory-threat detector."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

_REGULATORY_THREAT_RE = re.compile(
    r"(?i)\b("
    r"defensa\s+del\s+consumidor|"
    r"(voy\s+a\s+|los\s+voy\s+a\s+|hago\s+|har[eé]\s+)?denunci\w*\s+(al\s+|en\s+el\s+)?bcu|"
    r"\b(voy\s+al\s+bcu|queja\s+al\s+bcu|reclamo\s+ante\s+el\s+bcu)\b|"
    r"(mi\s+)?abogado|demanda\s+judicial|escrache|redes\s+sociales\s+a\s+denunciar"
    r")\b"
)

_SEVERE_ANGER_RE = re.compile(
    r"(?i)\b("
    r"estafadores?|chorros?|ladrones?|sinverguenzas?|sinverg[uü]enzas?|"
    r"una\s+verguenza|una\s+verg[uü]enza|son\s+un\s+desastre|que\s+desastre|"
    r"inutiles?|in[uú]tiles?|incompetentes?|pesimo\s+servicio|p[eé]simo\s+servicio|"
    r"me\s+tienen\s+podrid[oa]|estoy\s+hart[oa]|cansad[oa]\s+de\s+reclamar|"
    r"la\s+puta\s+madre|hijos?\s+de\s+puta|son\s+una\s+mierda|basura\s+de\s+servicio|"
    r"nadie\s+me\s+da\s+bola|me\s+estan\s+tomando\s+el\s+pelo|me\s+est[aá]n\s+tomando\s+el\s+pelo"
    r")\b"
)

_MODERATE_DISSATISFACTION_RE = re.compile(
    r"(?i)\b("
    r"no\s+me\s+sirve(\s+eso|\s+esa\s+respuesta)?|"
    r"no\s+entend[eé]s|no\s+me\s+entend[eé]s|"
    r"otra\s+vez\s+lo\s+mismo|ya\s+te\s+pregunt[eé]|ya\s+lo\s+dije|"
    r"no\s+me\s+resuelven(\s+nada)?|no\s+me\s+ayud[aá]s|"
    r"siempre\s+lo\s+mismo|qu[eé]\s+mal\s+funciona|esto\s+no\s+anda|"
    r"tercera\s+vez\s+que\s+(escribo|llamo|reclamo)|hace\s+d[ií]as\s+que\s+reclamo"
    r")\b"
)


def _norm(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


@dataclass(frozen=True, slots=True)
class FrustrationVerdict:
    level: Literal["low", "moderate", "high"]
    escalate_immediately: bool
    signals: list[str]


def detect_frustration(raw_text: str) -> FrustrationVerdict:
    normed = _norm(raw_text)
    signals: list[str] = []

    if _REGULATORY_THREAT_RE.search(normed):
        signals.append("regulatory_threat")
    if _SEVERE_ANGER_RE.search(normed):
        signals.append("severe_anger")

    letters = [ch for ch in raw_text if ch.isalpha()]
    upper_ratio = (
        sum(1 for ch in letters if ch.isupper()) / len(letters) if len(letters) >= 18 else 0.0
    )
    has_shouting = "!!!" in raw_text or upper_ratio >= 0.72

    has_moderate = bool(_MODERATE_DISSATISFACTION_RE.search(normed))
    if has_moderate:
        signals.append("dissatisfaction")
    if has_shouting and (signals or has_moderate):
        signals.append("shouting_emphasis")

    if "regulatory_threat" in signals or "severe_anger" in signals:
        return FrustrationVerdict(level="high", escalate_immediately=True, signals=signals)
    if has_moderate and has_shouting:
        return FrustrationVerdict(level="high", escalate_immediately=True, signals=signals)
    if has_moderate:
        return FrustrationVerdict(level="moderate", escalate_immediately=False, signals=signals)
    return FrustrationVerdict(level="low", escalate_immediately=False, signals=[])
