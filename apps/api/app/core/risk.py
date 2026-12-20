"""Explainable, versioned risk triage.

Produces three independent outputs:

    rule_score           additive points from versioned rules, capped at 100
    evidence_confidence  low / medium / high, from breadth of validated evidence
    review_priority      low / medium / high, from score and confidence

The rule score is a triage signal. It is not a probability of fraud.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .extract import DOMAIN, EMAIL, HANDLE, PHONE, UPI, URL

ENGINE_VERSION = "risk-engine-0.1"

# Map rule-file indicator keys to extracted indicator types. `web` counts once.
_INDICATOR_TYPES: dict[str, tuple[str, ...]] = {
    "url": (URL,),
    "domain": (DOMAIN,),
    "upi": (UPI,),
    "phone": (PHONE,),
    "handle": (HANDLE,),
    "email": (EMAIL,),
}

DEFAULT_RULES: dict[str, Any] = {
    "version": "v1",
    "description": "Default triage rules",
    "score_caps": {"high": 60, "medium": 30},
    "categories": {
        "payment_request": {"weight": 25, "terms": ["registration fee", "pay", "payment", "செலுத்துங்கள்", "பணம்"]},
        "urgency_or_threat": {"weight": 20, "terms": ["immediately", "urgent", "blocked", "verify now", "உடனே"]},
        "prize_or_job_bait": {"weight": 20, "terms": ["won a prize", "guaranteed", "work from home", "வீட்டிலிருந்தே வேலை"]},
    },
    "indicator_weights": {"url": 15, "upi": 10, "phone": 10, "handle": 5, "domain": 5},
    "evidence_confidence": {"medium": 2, "high": 4},
    "priority": {"high_score": 60, "high_with_confidence": 40, "medium_score": 30},
}


def load_rules(path: str | Path) -> dict[str, Any]:
    """Load a YAML rule file (requires PyYAML: `pip install -e apps/api[api]`)."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "PyYAML is required to load YAML rule files. Install with `pip install pyyaml`."
        ) from exc
    rules = yaml.safe_load(text)
    if not isinstance(rules, dict) or "version" not in rules:
        raise ValueError(f"{path} is not a valid rules file")
    return rules


@dataclass
class RiskResult:
    rule_score: int
    evidence_confidence: str  # low | medium | high
    review_priority: str  # low | medium | high
    fired_rules: list[dict] = field(default_factory=list)
    rule_version: str = "v1"
    engine_version: str = ENGINE_VERSION
    disclaimer: str = "Triage signal for human review; not a probability of fraud."

    def as_dict(self) -> dict:
        return asdict(self)


def _normalise_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower())


def _term_hits(haystack: str, term: str) -> bool:
    """Whole-token-ish match for Latin terms, substring for Indic scripts."""
    term_n = _normalise_for_match(term.strip())
    if not term_n:
        return False
    if re.fullmatch(r"[a-z0-9 ]+", term_n):
        return re.search(rf"(?<![a-z0-9]){re.escape(term_n)}(?![a-z0-9])", haystack) is not None
    return term_n in haystack


def evidence_confidence(indicators: list, intel_hits: int, rules: dict[str, Any]) -> str:
    """Confidence grows with independent, validated evidence breadth.

    - web indicator (url or domain) counts once
    - upi, phone, handle, email each count once
    - each corroborating intelligence hit (blacklist match, template reuse) adds one
    """
    present: set[str] = set()
    for ind in indicators:
        if ind.type in (URL, DOMAIN):
            present.add("web")
        elif ind.type in (UPI, PHONE, HANDLE, EMAIL):
            present.add(ind.type)
    count = len(present) + max(0, int(intel_hits))
    conf = rules.get("evidence_confidence", {})
    if count >= int(conf.get("high", 4)):
        return "high"
    if count >= int(conf.get("medium", 2)):
        return "medium"
    return "low"


def assess(
    text: str,
    indicators: list,
    rules: dict[str, Any] | None = None,
    intel_hits: int = 0,
) -> RiskResult:
    """Evaluate rules against complaint text and validated indicators."""
    rules = rules or DEFAULT_RULES
    haystack = _normalise_for_match(text or "")
    fired: list[dict] = []
    score = 0

    # 1. Language categories. Each category fires once with its top weight.
    for name, spec in (rules.get("categories") or {}).items():
        terms = spec.get("terms") or []
        hits = [t for t in terms if _term_hits(haystack, t)]
        if hits:
            points = int(spec.get("weight", 0))
            score += points
            fired.append({"rule": f"category:{name}", "points": points, "detail": ", ".join(hits)})

    # 2. Indicator presence. A URL already counts as web presence, so the
    #    domain derived from it is not scored twice.
    has_url = any(i.type == URL for i in indicators)
    for key, weight in (rules.get("indicator_weights") or {}).items():
        types = _INDICATOR_TYPES.get(key)
        if not types:
            continue
        if key == "domain" and has_url:
            continue
        matched = sorted({i.value for i in indicators if i.type in types})
        if matched:
            points = int(weight)
            score += points
            fired.append(
                {"rule": f"indicator:{key}", "points": points, "detail": f"{len(matched)} value(s)"}
            )

    score = max(0, min(100, score))
    confidence = evidence_confidence(indicators, intel_hits, rules)

    caps = rules.get("score_caps", {})
    prio = rules.get("priority", {})
    high_score = int(prio.get("high_score", caps.get("high", 60)))
    high_conf = int(prio.get("high_with_confidence", 40))
    medium_score = int(prio.get("medium_score", caps.get("medium", 30)))
    if score >= high_score or (score >= high_conf and confidence == "high"):
        priority = "high"
    elif score >= medium_score:
        priority = "medium"
    else:
        priority = "low"

    return RiskResult(
        rule_score=score,
        evidence_confidence=confidence,
        review_priority=priority,
        fired_rules=fired,
        rule_version=str(rules.get("version", "v1")),
    )


def load_rules_from_json(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))
