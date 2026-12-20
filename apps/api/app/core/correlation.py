"""Indicator correlation with explicit link strength.

Relationship classes (see docs/architecture.md):

    exact       same validated high-specificity identifier (UPI, phone, handle, email, wallet)
                or the same URL / domain
    strong      such a shared identifier AND an independent signal (template, semantic, visual)
    weak        only a template / content / semantic similarity, no shared identifier
    unverified  only shared infrastructure (IP, ASN, nameserver, registrar, cert)

`unverified` never produces a link proposal. Shared hosting is not ownership.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict, dataclass, field

from .extract import (
    DOMAIN,
    EMAIL,
    HANDLE,
    HIGH_SPECIFICITY,
    INFRASTRUCTURE,
    PHONE,
    UPI,
    URL,
    WALLET,
    WEB,
)

RULE_VERSION = "corr-0.1"

# Contribution of each shared indicator type to the correlation score (0..1).
_SPECIFIC_WEIGHTS: dict[str, float] = {
    UPI: 0.40,
    PHONE: 0.30,
    HANDLE: 0.25,
    EMAIL: 0.25,
    WALLET: 0.35,
    URL: 0.30,
    DOMAIN: 0.20,
}
_SPECIFIC_CAP = 0.60
_TEMPLATE_WEIGHT = 0.25
_VISUAL_WEIGHT = 0.15
_SEMANTIC_WEIGHT = 0.15
_INFRA_WEIGHT = 0.10

# Semantic similarity is a weak signal; only meaningful above this value.
SEMANTIC_THRESHOLD = 0.78

EXACT = "exact"
STRONG = "strong"
WEAK = "weak"
UNVERIFIED = "unverified"

# Relations that may be proposed as campaign links. UNVERIFIED is deliberately absent.
PROPOSABLE = {EXACT, STRONG, WEAK}


@dataclass
class FeatureSet:
    """What the correlation engine knows about one record (complaint or inspection)."""

    ref: str
    indicators: dict[str, set[str]] = field(default_factory=dict)
    template_hash: str | None = None
    visual_hash: str | None = None
    simhash: str | None = None

    @classmethod
    def from_indicators(cls, ref: str, indicators: Iterable) -> FeatureSet:
        grouped: dict[str, set[str]] = {}
        for ind in indicators:
            grouped.setdefault(ind.type, set()).add(ind.value)
        return cls(ref=ref, indicators=grouped)

    def values(self, kinds: set[str] | tuple[str, ...]) -> set[str]:
        out: set[str] = set()
        for kind in kinds:
            out |= self.indicators.get(kind, set())
        return out


@dataclass
class Correlation:
    a: str
    b: str
    relation: str
    score: float
    signals: list[dict] = field(default_factory=list)
    rationale: str = ""
    rule_version: str = RULE_VERSION
    status: str = "proposed"

    def as_dict(self) -> dict:
        return asdict(self)


def correlate_pair(
    a: FeatureSet,
    b: FeatureSet,
    semantic_similarity: float | None = None,
    semantic_threshold: float = SEMANTIC_THRESHOLD,
) -> Correlation | None:
    """Compare two feature sets and return a correlation, or None if unrelated."""
    if a.ref == b.ref:
        return None

    signals: list[dict] = []
    specific_score = 0.0

    specific_types = sorted(HIGH_SPECIFICITY | WEB)
    for kind in specific_types:
        shared = a.values({kind}) & b.values({kind})
        for value in sorted(shared):
            weight = _SPECIFIC_WEIGHTS.get(kind, 0.1)
            specific_score += weight
            signals.append({"type": f"shared_{kind}", "value": value, "weight": weight})

    specific_score = min(specific_score, _SPECIFIC_CAP)
    has_specific = any(s["type"].startswith("shared_") for s in signals)

    # independent signals
    independent: list[dict] = []
    if a.template_hash and a.template_hash == b.template_hash:
        independent.append({"type": "template_match", "value": a.template_hash[:16], "weight": _TEMPLATE_WEIGHT})
    if a.visual_hash and a.visual_hash == b.visual_hash:
        independent.append({"type": "visual_match", "value": a.visual_hash[:16], "weight": _VISUAL_WEIGHT})
    if semantic_similarity is not None and semantic_similarity >= semantic_threshold:
        independent.append(
            {"type": "semantic_similarity", "value": round(float(semantic_similarity), 3), "weight": _SEMANTIC_WEIGHT}
        )

    # infrastructure: informational only
    infra: list[dict] = []
    for kind in sorted(INFRASTRUCTURE):
        for value in sorted(a.values({kind}) & b.values({kind})):
            infra.append({"type": f"shared_{kind}", "value": value, "weight": 0.0})

    if has_specific and independent:
        relation = STRONG
        score = specific_score + sum(s["weight"] for s in independent)
        rationale = "Shared specific identifier plus independent corroborating signal."
    elif has_specific:
        relation = EXACT
        score = specific_score
        rationale = "Shared specific identifier with matching normalised value."
    elif independent:
        relation = WEAK
        score = sum(s["weight"] for s in independent)
        rationale = "Similarity signal only; no shared specific identifier."
    elif infra:
        return Correlation(
            a=a.ref, b=b.ref, relation=UNVERIFIED, score=0.0, signals=infra,
            rationale="Shared infrastructure only; not evidence of a relationship.",
        )
    else:
        return None

    signals = signals + independent + infra
    return Correlation(
        a=a.ref, b=b.ref, relation=relation, score=round(min(score, 1.0), 3),
        signals=signals, rationale=rationale,
    )


def correlate_all(
    features: list[FeatureSet],
    semantic_pairs: dict[tuple[str, str], float] | None = None,
    semantic_threshold: float = SEMANTIC_THRESHOLD,
) -> list[Correlation]:
    """Correlate every pair. `semantic_pairs` keys are unordered (ref, ref)."""
    sem = semantic_pairs or {}
    out: list[Correlation] = []
    for i in range(len(features)):
        for j in range(i + 1, len(features)):
            a, b = features[i], features[j]
            sim = sem.get((a.ref, b.ref), sem.get((b.ref, a.ref)))
            result = correlate_pair(a, b, semantic_similarity=sim, semantic_threshold=semantic_threshold)
            if result is not None:
                out.append(result)
    order = {STRONG: 0, EXACT: 1, WEAK: 2, UNVERIFIED: 3}
    out.sort(key=lambda c: (order.get(c.relation, 9), -c.score, c.a, c.b))
    return out


def reused_identifiers(features: list[FeatureSet]) -> dict[str, dict[str, list[str]]]:
    """Map indicator type -> value -> refs, for values seen in two or more records."""
    index: dict[str, dict[str, list[str]]] = {}
    for f in features:
        for kind, values in f.indicators.items():
            for value in values:
                index.setdefault(kind, {}).setdefault(value, []).append(f.ref)
    reused: dict[str, dict[str, list[str]]] = {}
    for kind, values in index.items():
        for value, refs in values.items():
            if len(set(refs)) > 1:
                reused.setdefault(kind, {})[value] = sorted(set(refs))
    return reused
