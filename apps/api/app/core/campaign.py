"""Campaign grouping and successor detection.

A campaign is formed ONLY from analyst-approved correlations. Its watch
patterns are derived from approved members and used by the monitoring loop to
raise successor alerts when related indicators reappear on a new domain.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field

from .correlation import PROPOSABLE, Correlation, FeatureSet
from .extract import DOMAIN, EMAIL, HANDLE, PHONE, UPI, URL, WALLET
from .fingerprint import hamming64, simhash_similarity

RULE_VERSION = "campaign-0.1"
WATCH_TYPES = (UPI, PHONE, HANDLE, EMAIL, WALLET, URL, DOMAIN)
SIMHASH_MATCH_THRESHOLD = 0.80


class _UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {i: i for i in items}

    def find(self, x: str) -> str:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[max(ra, rb)] = min(ra, rb)


def campaign_id(members: list[str]) -> str:
    digest = hashlib.sha1("|".join(sorted(members)).encode("utf-8")).hexdigest()[:8]
    return f"CMP-{digest}"


@dataclass
class Campaign:
    id: str
    members: list[str]
    indicators: dict[str, list[str]] = field(default_factory=dict)
    template_hashes: list[str] = field(default_factory=list)
    simhashes: list[str] = field(default_factory=list)
    visual_hashes: list[str] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    status: str = "active"
    rule_version: str = RULE_VERSION

    def as_dict(self) -> dict:
        return asdict(self)

    def watch_patterns(self) -> list[dict]:
        patterns = [{"type": t, "value": v} for t in WATCH_TYPES for v in self.indicators.get(t, [])]
        patterns += [{"type": "template_hash", "value": h} for h in self.template_hashes]
        patterns += [{"type": "simhash", "value": h, "threshold": SIMHASH_MATCH_THRESHOLD} for h in self.simhashes]
        patterns += [{"type": "visual_hash", "value": h} for h in self.visual_hashes]
        return patterns


def build_campaigns(
    features: list[FeatureSet],
    reviewed: list[Correlation],
) -> list[Campaign]:
    """Group records linked by approved correlations into campaigns.

    Only correlations with `status == "approved"` and a proposable relation are
    used. `unverified` links (shared infrastructure) are never used, even if
    marked approved: they require separate analyst handling.
    """
    by_ref = {f.ref: f for f in features}
    uf = _UnionFind(list(by_ref))
    usable: list[Correlation] = []
    for corr in reviewed:
        if corr.status != "approved":
            continue
        if corr.a not in by_ref or corr.b not in by_ref:
            continue
        if corr.relation not in PROPOSABLE:
            continue
        uf.union(corr.a, corr.b)
        usable.append(corr)

    groups: dict[str, list[str]] = {}
    for ref in by_ref:
        groups.setdefault(uf.find(ref), []).append(ref)

    campaigns: list[Campaign] = []
    for members in sorted(groups.values(), key=lambda m: sorted(m)):
        if len(members) < 2:
            continue
        members = sorted(members)
        indicators: dict[str, set[str]] = {}
        templates: set[str] = set()
        simhashes: set[str] = set()
        visuals: set[str] = set()
        for ref in members:
            f = by_ref[ref]
            for kind, values in f.indicators.items():
                indicators.setdefault(kind, set()).update(values)
            if f.template_hash:
                templates.add(f.template_hash)
            if f.simhash:
                simhashes.add(f.simhash)
            if f.visual_hash:
                visuals.add(f.visual_hash)
        member_set = set(members)
        links = [
            {"a": c.a, "b": c.b, "relation": c.relation, "score": c.score, "signals": c.signals}
            for c in usable
            if c.a in member_set and c.b in member_set
        ]
        cid = campaign_id(members)
        campaigns.append(
            Campaign(
                id=cid,
                members=members,
                indicators={k: sorted(v) for k, v in sorted(indicators.items())},
                template_hashes=sorted(templates),
                simhashes=sorted(simhashes),
                visual_hashes=sorted(visuals),
                links=links,
            )
        )
    return campaigns


def attach_observation(campaign: Campaign, observation: FeatureSet) -> list[dict]:
    """Fold a passively observed website into a campaign's watch patterns.

    Attaching requires at least one shared specific identifier with the
    campaign's existing members. The site's domain, URL and fingerprints are
    then added as watch patterns so later lookalikes raise successor alerts.
    Returns the identifier signals that justified attaching (empty = not attached).
    """
    signals: list[dict] = []
    # `campaign.indicators` maps kind -> sorted list; `observation` exposes sets.
    for kind in (UPI, PHONE, HANDLE, EMAIL, WALLET):
        for value in sorted(set(campaign.indicators.get(kind, [])) & observation.values({kind})):
            signals.append({"type": f"shared_{kind}", "value": value})
    if not signals:
        return []

    def _merge(kind: str, values: set[str]) -> None:
        merged = set(campaign.indicators.get(kind, [])) | {v for v in values if v}
        if merged:
            campaign.indicators[kind] = sorted(merged)

    for kind in WATCH_TYPES:
        _merge(kind, observation.values({kind}))
    if observation.template_hash and observation.template_hash not in campaign.template_hashes:
        campaign.template_hashes = sorted(campaign.template_hashes + [observation.template_hash])
    if observation.simhash and observation.simhash not in campaign.simhashes:
        campaign.simhashes = sorted(campaign.simhashes + [observation.simhash])
    if observation.visual_hash and observation.visual_hash not in campaign.visual_hashes:
        campaign.visual_hashes = sorted(campaign.visual_hashes + [observation.visual_hash])
    return signals


@dataclass
class SuccessorMatch:
    matched: list[dict]
    new_domains: list[str]
    confidence: str
    is_alert: bool
    rationale: str

    def as_dict(self) -> dict:
        return asdict(self)


def match_successor(campaign: Campaign, candidate: FeatureSet) -> SuccessorMatch:
    """Compare a new record (complaint or inspected site) with campaign watch patterns."""
    matched: list[dict] = []
    for kind in WATCH_TYPES:
        shared = set(campaign.indicators.get(kind, [])) & candidate.values({kind})
        for value in sorted(shared):
            matched.append({"pattern_type": kind, "value": value, "strength": "strong" if kind in (UPI, PHONE, HANDLE, WALLET, EMAIL) else "medium"})

    if candidate.template_hash and candidate.template_hash in campaign.template_hashes:
        matched.append({"pattern_type": "template_hash", "value": candidate.template_hash[:16], "strength": "medium"})

    if candidate.visual_hash and candidate.visual_hash in campaign.visual_hashes:
        matched.append({"pattern_type": "visual_hash", "value": candidate.visual_hash[:16], "strength": "medium"})

    if candidate.simhash:
        try:
            cand_int = int(candidate.simhash, 16)
        except ValueError:
            cand_int = None
        if cand_int is not None:
            for ref_hash in campaign.simhashes:
                sim = simhash_similarity(cand_int, int(ref_hash, 16))
                if sim >= SIMHASH_MATCH_THRESHOLD:
                    matched.append(
                        {
                            "pattern_type": "simhash",
                            "value": f"{ref_hash[:16]} ~ {candidate.simhash[:16]}",
                            "strength": "weak",
                            "similarity": round(sim, 3),
                            "hamming_distance": hamming64(cand_int, int(ref_hash, 16)),
                        }
                    )

    # Domains on the candidate that the campaign has not already seen.
    known_domains = set(campaign.indicators.get(DOMAIN, []))
    candidate_domains = set(candidate.indicators.get(DOMAIN, []))
    for url in candidate.indicators.get(URL, set()):
        host = url.split("://", 1)[-1].split("/", 1)[0].split(":", 1)[0]
        if host.startswith("www."):
            host = host[4:]
        candidate_domains.add(host)
    new_domains = sorted(d for d in candidate_domains if d and d not in known_domains)

    has_strong = any(m["strength"] == "strong" for m in matched)
    has_medium = any(m["strength"] == "medium" for m in matched)
    has_weak = any(m["strength"] == "weak" for m in matched)

    if has_strong and (has_medium or has_weak):
        confidence = "high"
    elif has_strong or (has_medium and has_weak):
        confidence = "medium"
    elif matched:
        confidence = "low"
    else:
        confidence = "none"

    is_alert = bool(new_domains) and bool(matched)
    if is_alert:
        kinds = ", ".join(sorted({m["pattern_type"] for m in matched}))
        rationale = (
            "New domain shares campaign watch patterns "
            f"({kinds}). Establishing shared observables only, not common ownership."
        )
    elif matched:
        rationale = "Matched watch patterns on an already-known domain; no successor alert."
    else:
        rationale = "No campaign watch patterns matched."
    return SuccessorMatch(
        matched=matched, new_domains=new_domains, confidence=confidence,
        is_alert=is_alert, rationale=rationale,
    )
