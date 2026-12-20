"""In-memory investigation pipeline used by the demo, tests and the API.

This is the deterministic spine of the orchestrated graph in
docs/architecture.md. Persistence, the LLM nodes and website inspection plug
into the same inputs and outputs.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core import campaign as campaign_engine
from ..core import correlation as correlation_engine
from ..core import risk as risk_engine
from ..core.campaign import Campaign, SuccessorMatch
from ..core.correlation import STRONG, WEAK, Correlation, FeatureSet
from ..core.extract import Indicator, extract_indicators
from ..core.risk import RiskResult
from .ingestion import Complaint


@dataclass
class ComplaintAnalysis:
    complaint: Complaint
    indicators: list[Indicator] = field(default_factory=list)
    risk: RiskResult | None = None

    def as_dict(self) -> dict:
        return {
            "complaint_id": self.complaint.complaint_id,
            "platform": self.complaint.platform,
            "reported_date": self.complaint.reported_date,
            "language_profile": self.complaint.language_profile,
            "indicators": [i.as_dict() for i in self.indicators],
            "risk": self.risk.as_dict() if self.risk else None,
        }


@dataclass
class Analysis:
    items: list[ComplaintAnalysis]
    features: list[FeatureSet]
    correlations: list[Correlation]
    rules_version: str = "v1"

    def by_id(self) -> dict[str, ComplaintAnalysis]:
        return {a.complaint.complaint_id: a for a in self.items}


def analyse(
    complaints: list[Complaint],
    rules: dict | None = None,
    semantic_pairs: dict[tuple[str, str], float] | None = None,
    intel_hits: dict[str, int] | None = None,
) -> Analysis:
    """Extract, score and correlate a batch of complaints."""
    rules = rules or risk_engine.DEFAULT_RULES
    hits = intel_hits or {}
    items: list[ComplaintAnalysis] = []
    features: list[FeatureSet] = []
    for c in complaints:
        inds = extract_indicators(c.message)
        r = risk_engine.assess(c.message, inds, rules, intel_hits=hits.get(c.complaint_id, 0))
        items.append(ComplaintAnalysis(complaint=c, indicators=inds, risk=r))
        features.append(FeatureSet.from_indicators(c.complaint_id, inds))
    corrs = correlation_engine.correlate_all(features, semantic_pairs=semantic_pairs)
    return Analysis(items=items, features=features, correlations=corrs, rules_version=str(rules.get("version", "v1")))


def review(
    correlations: list[Correlation],
    approve_relations: tuple[str, ...] = ("exact", "strong"),
    reviewer: str = "analyst",
) -> list[Correlation]:
    """Simulate an analyst reviewing proposals.

    Used by the demo to stand in for the human gate. Approves proposals whose
    relation is in `approve_relations`; everything else stays `proposed`.
    """
    out: list[Correlation] = []
    for c in correlations:
        if c.status == "proposed" and c.relation in approve_relations:
            out.append(
                Correlation(
                    a=c.a, b=c.b, relation=c.relation, score=c.score, signals=c.signals,
                    rationale=f"{c.rationale} [approved by {reviewer}]",
                    rule_version=c.rule_version, status="approved",
                )
            )
        else:
            out.append(c)
    return out


def form_campaigns(analysis: Analysis, reviewed: list[Correlation]) -> list[Campaign]:
    return campaign_engine.build_campaigns(analysis.features, reviewed)


def detect_successors(campaigns: list[Campaign], candidate: FeatureSet) -> list[tuple[Campaign, SuccessorMatch]]:
    results = []
    for c in campaigns:
        m = campaign_engine.match_successor(c, candidate)
        if m.matched:
            results.append((c, m))
    return results


def attach_observation(campaigns: list[Campaign], observation: FeatureSet) -> list[tuple[str, list[dict]]]:
    """Attach an observed site to every campaign it shares identifiers with."""
    attached = []
    for c in campaigns:
        signals = campaign_engine.attach_observation(c, observation)
        if signals:
            attached.append((c.id, signals))
    return attached


def build_candidate_feature(
    ref: str,
    indicators: list[Indicator],
    template_hash: str | None = None,
    simhash: str | None = None,
    visual_hash: str | None = None,
) -> FeatureSet:
    """Feature set for a monitored record (e.g. a newly inspected site)."""
    fs = FeatureSet.from_indicators(ref, indicators)
    fs.template_hash = template_hash
    fs.simhash = simhash
    fs.visual_hash = visual_hash
    return fs


__all__ = [
    "Analysis",
    "ComplaintAnalysis",
    "STRONG",
    "WEAK",
    "analyse",
    "build_candidate_feature",
    "detect_successors",
    "form_campaigns",
    "review",
]
