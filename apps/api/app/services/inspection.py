"""Passive website observation (deterministic part).

The sandboxed Playwright fetcher (planned, see docs/architecture.md) hands back
the final URL, HTML and screenshot bytes. Everything here is pure and testable:
indicator extraction from the observed page, fingerprints and a FeatureSet the
correlation and campaign engines can consume.

Pages served from the local fixtures are for the offline demo. Live inspection
must go through the allowlist policy in the inspector sandbox.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.campaign import SuccessorMatch, match_successor
from ..core.correlation import FeatureSet
from ..core.extract import DOMAIN, URL, Indicator, extract_indicators, merge_proposals
from ..core.fingerprint import dhash64, dom_hash, simhash64, simhash_hex, visible_text
from ..core.normalize import normalize_domain, normalize_url


@dataclass
class SiteObservation:
    ref: str
    requested_url: str
    final_url: str
    domain: str
    indicators: list[Indicator] = field(default_factory=list)
    template_hash: str = ""
    simhash: str = ""
    visual_hash: str | None = None
    visible_text_excerpt: str = ""

    def to_feature(self) -> FeatureSet:
        fs = FeatureSet.from_indicators(self.ref, self.indicators)
        fs.template_hash = self.template_hash or None
        fs.simhash = self.simhash or None
        fs.visual_hash = self.visual_hash
        return fs


def observe_html(
    ref: str,
    url: str,
    html: str,
    screenshot_bytes: bytes | None = None,
    ner_proposals: list[dict] | None = None,
) -> SiteObservation:
    """Build an observation from fetched page HTML and optional screenshot."""
    final = normalize_url(url)
    domain = normalize_domain(url)
    text = visible_text(html)
    # Extract indicators from visible text only: never from scripts or markup.
    indicators = extract_indicators(text)
    if ner_proposals:
        indicators = merge_proposals(text, ner_proposals, existing=indicators)
    site_indicators = [
        Indicator(URL, final, final, 0, 0, extractor="inspection"),
        Indicator(DOMAIN, domain, domain, 0, 0, extractor="inspection"),
    ]
    visual = None
    if screenshot_bytes:
        bits = dhash64(screenshot_bytes)
        visual = f"{bits:016x}" if bits is not None else None
    return SiteObservation(
        ref=ref,
        requested_url=url,
        final_url=final,
        domain=domain,
        indicators=site_indicators + indicators,
        template_hash=dom_hash(html),
        simhash=simhash_hex(simhash64(html)),
        visual_hash=visual,
        visible_text_excerpt=text[:280],
    )


__all__ = ["SiteObservation", "SuccessorMatch", "match_successor", "observe_html"]
