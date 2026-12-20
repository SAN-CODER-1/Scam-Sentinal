"""In-memory investigation state used by the API demo.

The production design persists everything in PostgreSQL (docs/data-model.md).
This store keeps the same shapes so the persistence layer can replace it
without changing handlers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from .core import correlation as correlation_engine
from .core.campaign import Campaign, SuccessorMatch, match_successor
from .core.campaign import attach_observation as attach_campaign_observation
from .core.config import Settings
from .core.correlation import Correlation
from .core.risk import DEFAULT_RULES, load_rules
from .services import pipeline
from .services.ingestion import Complaint, load_complaints_csv
from .services.inspection import SiteObservation, observe_html

SIMULATED_SUCCESSOR_HTML = None


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class StoredAlert:
    id: str
    type: str
    campaign_id: str
    subject_ref: str
    matched_patterns: list[dict]
    confidence: str
    rationale: str
    new_domains: list[str]
    status: str = "open"
    created_at: str = field(default_factory=_now)


@dataclass
class Store:
    settings: Settings
    rules: dict = field(default_factory=lambda: dict(DEFAULT_RULES))
    complaints: dict[str, object] = field(default_factory=dict)  # complaint_id -> ComplaintAnalysis
    correlations: list[Correlation] = field(default_factory=list)
    campaigns: dict[str, Campaign] = field(default_factory=dict)
    observations: dict[str, SiteObservation] = field(default_factory=dict)
    alerts: list[StoredAlert] = field(default_factory=list)
    audit: list[dict] = field(default_factory=list)

    # ------------------------------------------------------------------ setup
    @classmethod
    def load_demo(cls, settings: Settings) -> Store:
        store = cls(settings=settings)
        try:
            store.rules = load_rules(settings.rules_file)
        except Exception:
            store.rules = dict(DEFAULT_RULES)
        if settings.synthetic_csv.exists():
            report = load_complaints_csv(settings.synthetic_csv, source="synthetic")
            store.ingest(report.accepted, actor="system:seed", note="synthetic seed data")
        return store

    # ------------------------------------------------------------------ audit
    def log(self, actor: str, action: str, entity_type: str, entity_id: str, detail: dict | None = None) -> None:
        self.audit.append(
            {
                "id": len(self.audit) + 1,
                "at": _now(),
                "actor": actor,
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "detail": detail or {},
            }
        )

    # ---------------------------------------------------------------- actions
    def ingest(self, complaints: list[Complaint], actor: str, note: str = "") -> list[str]:
        fresh = [c for c in complaints if c.complaint_id not in self.complaints]
        if not fresh:
            return []
        analysis = pipeline.analyse(fresh, rules=self.rules)
        for item in analysis.items:
            self.complaints[item.complaint.complaint_id] = item
        # recompute correlations over the whole corpus
        analysed = pipeline.Analysis(
            items=list(self.complaints.values()),
            features=[pipeline.FeatureSet.from_indicators(cid, item.indicators) for cid, item in self.complaints.items()],
            correlations=[],
            rules_version=str(self.rules.get("version", "v1")),
        )
        # keep previously reviewed links, add new proposals
        reviewed_keys = {(c.a, c.b, c.rule_version): c for c in self.correlations}
        fresh_corrs = correlation_engine.correlate_all(analysed.features)
        merged = []
        for c in fresh_corrs:
            prev = reviewed_keys.get((c.a, c.b, c.rule_version))
            merged.append(prev if prev is not None else c)
        self.correlations = merged
        self.log(actor, "complaints.ingested", "complaint", ",".join(i.complaint.complaint_id for i in analysis.items), {"note": note})
        return [i.complaint.complaint_id for i in analysis.items]

    def review_correlation(self, a: str, b: str, decision: str, actor: str, note: str = "") -> Correlation | None:
        for idx, c in enumerate(self.correlations):
            if {c.a, c.b} == {a, b}:
                if decision not in ("approved", "rejected"):
                    raise ValueError("decision must be approved or rejected")
                if c.relation == correlation_engine.UNVERIFIED:
                    raise ValueError("unverified (shared infrastructure) relations cannot be approved as campaign links")
                updated = Correlation(
                    a=c.a, b=c.b, relation=c.relation, score=c.score, signals=c.signals,
                    rationale=f"{c.rationale} [{decision} by {actor}{': ' + note if note else ''}]",
                    rule_version=c.rule_version, status=decision,
                )
                self.correlations[idx] = updated
                self.log(actor, f"correlation.{decision}", "correlation", f"{c.a}<->{c.b}", {"note": note})
                self._rebuild_campaigns()
                return updated
        return None

    def _rebuild_campaigns(self) -> None:
        approved = [c for c in self.correlations if c.status == "approved"]
        feats = [pipeline.FeatureSet.from_indicators(cid, item.indicators) for cid, item in self.complaints.items()]
        # preserve observations already attached to campaigns
        old = {c.id: c for c in self.campaigns.values()}
        campaigns = pipeline.form_campaigns(
            pipeline.Analysis(items=list(self.complaints.values()), features=feats, correlations=[]),
            approved,
        )
        for c in campaigns:
            prev = old.get(c.id)
            if prev:
                c.indicators = prev.indicators
                c.template_hashes = prev.template_hashes
                c.simhashes = prev.simhashes
                c.visual_hashes = prev.visual_hashes
        self.campaigns = {c.id: c for c in campaigns}

    def simulate_successor(self, actor: str) -> list[StoredAlert]:
        """Monitoring sweep: a new site reusing the job-scam template appears."""
        fixture = self.settings.fixtures_dir / "wallet-safe-v2" / "index.html"
        html = fixture.read_text(encoding="utf-8")

        # Monitoring sweep step 1: the campaign's known site is observed once so
        # the campaign has template/visual watch patterns.
        original_fixture = self.settings.fixtures_dir / "fast-cash-jobs" / "index.html"
        if original_fixture.exists():
            original = observe_html("SITE-001", "http://fast-cash-jobs.example", original_fixture.read_text(encoding="utf-8"))
            self.observations[original.ref] = original
            for c in self.campaigns.values():
                signals = attach_campaign_observation(c, original.to_feature())
                if signals:
                    self.log("monitor:demo", "site.attached_to_campaign", "campaign", c.id, {"site": original.ref, "signals": signals})

        # Step 2: a new site appears on a new domain.
        obs = observe_html("SITE-SIM", "http://wallet-safe-jobs.example", html)
        self.observations[obs.ref] = obs
        new_alerts: list[StoredAlert] = []
        for c in self.campaigns.values():
            m: SuccessorMatch = match_successor(c, obs.to_feature())
            if not m.is_alert:
                continue
            alert = StoredAlert(
                id=f"ALT-{len(self.alerts) + 1:03d}",
                type="successor_domain",
                campaign_id=c.id,
                subject_ref=obs.ref,
                matched_patterns=m.matched,
                confidence=m.confidence,
                rationale=m.rationale,
                new_domains=m.new_domains,
            )
            self.alerts.append(alert)
            new_alerts.append(alert)
            self.log(actor, "monitor.successor_alert", "campaign", c.id, {"alert_id": alert.id, "new_domains": m.new_domains})
        return new_alerts

    def dismiss_alert(self, alert_id: str, actor: str, note: str = "") -> bool:
        for a in self.alerts:
            if a.id == alert_id:
                a.status = "dismissed"
                self.log(actor, "alert.dismissed", "alert", alert_id, {"note": note})
                return True
        return False
