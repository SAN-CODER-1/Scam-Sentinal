"""End-to-end offline demo of the deterministic core.

Run from the repository root:

    python scripts/demo_run.py

Steps: ingest synthetic complaints -> extract indicators -> score -> correlate
-> analyst approves links (simulated) -> form campaigns -> observe an original
site and attach it -> a new "successor" site appears -> monitoring raises an
alert. No network, no models, no third-party packages required.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from app.core.campaign import match_successor  # noqa: E402
from app.core.extract import group_by_type  # noqa: E402
from app.core.risk import DEFAULT_RULES, load_rules  # noqa: E402
from app.services import pipeline  # noqa: E402
from app.services.ingestion import load_complaints_csv  # noqa: E402
from app.services.inspection import observe_html  # noqa: E402


def line(title: str) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def main() -> int:
    rules_path = ROOT / "data" / "rules" / "risk_rules.v1.yaml"
    try:
        rules = load_rules(rules_path)
        print(f"Loaded rules {rules_path.name} ({rules['version']})")
    except Exception as exc:  # pyyaml missing -> built-in defaults
        rules = DEFAULT_RULES
        print(f"Rule file not loaded ({exc.__class__.__name__}); using built-in defaults")

    line("1. Ingest synthetic NCRP complaints")
    report = load_complaints_csv(ROOT / "data" / "synthetic" / "complaints.csv")
    print(report.summary())
    for err in report.errors:
        print("  ERROR", err)

    line("2. Extract indicators and score (triage signals, not probabilities)")
    analysis = pipeline.analyse(report.accepted, rules=rules)
    for item in analysis.items:
        grouped = group_by_type(item.indicators)
        ind_text = "; ".join(f"{k}: {', '.join(sorted(v))}" for k, v in sorted(grouped.items()))
        r = item.risk
        print(f"\n{item.complaint.complaint_id} [{item.complaint.platform}, {item.complaint.language_profile}]")
        print(f"  indicators : {ind_text}")
        print(f"  risk       : score={r.rule_score} confidence={r.evidence_confidence} priority={r.review_priority} (rules {r.rule_version})")
        for fired in r.fired_rules:
            print(f"     +{fired['points']:>2}  {fired['rule']}: {fired['detail']}")

    line("3. Correlate complaints")
    for c in analysis.correlations:
        sig = ", ".join(f"{s['type']}={s['value']}" for s in c.signals)
        print(f"  {c.a} <-> {c.b}  [{c.relation:10}] score={c.score:.2f}  {sig}")
    print("\nAnalyst reviews proposals: approves exact/strong, leaves weak proposed (simulated).")
    reviewed = pipeline.review(analysis.correlations, approve_relations=("exact", "strong"), reviewer="demo-analyst")
    for c in reviewed:
        if c.status == "approved":
            print(f"  APPROVED {c.a} <-> {c.b} [{c.relation}]")

    line("4. Campaigns from analyst-approved links")
    campaigns = pipeline.form_campaigns(analysis, reviewed)
    for c in campaigns:
        print(f"  {c.id}: members={', '.join(c.members)}  links={len(c.links)}")

    line("5. Observe the original website (offline fixture) and attach it")
    job_campaign = next((c for c in campaigns if "CS-001" in c.members), None)
    if job_campaign is None:
        print("  no job campaign found; skipping site demo")
        return 1
    original_html = (ROOT / "data" / "fixtures" / "sites" / "fast-cash-jobs" / "index.html").read_text(encoding="utf-8")
    original = observe_html("SITE-001", "http://fast-cash-jobs.example", original_html)
    signals = pipeline.attach_observation([job_campaign], original.to_feature())
    print(f"  observed {original.domain}  template={original.template_hash[:16]}  simhash={original.simhash}")
    print(f"  attached to {signals[0][0] if signals else 'NOTHING'} via {len(signals[0][1]) if signals else 0} shared identifier(s)")
    print(f"  campaign watch patterns: {[p['type'] + '=' + p['value'][:20] for p in job_campaign.watch_patterns()]}")

    line("6. A new site appears during monitoring (successor simulation)")
    successor_html = (ROOT / "data" / "fixtures" / "sites" / "wallet-safe-v2" / "index.html").read_text(encoding="utf-8")
    successor = observe_html("SITE-202", "http://wallet-safe-jobs.example", successor_html)
    print(f"  observed {successor.domain}  template={successor.template_hash[:16]}  simhash={successor.simhash}")
    alerts = 0
    for c in campaigns:
        match = match_successor(c, successor.to_feature())
        if not match.matched:
            continue
        kind = "SUCCESSOR ALERT" if match.is_alert else "watch match (known domain)"
        alerts += int(match.is_alert)
        print(f"\n  {kind} for {c.id}  confidence={match.confidence}")
        for m in match.matched:
            extra = f" similarity={m['similarity']}" if "similarity" in m else ""
            print(f"     matched {m['pattern_type']}={m['value']} ({m['strength']}{extra})")
        print(f"     new domains: {match.new_domains}")
        print(f"     {match.rationale}")
        print("     -> queued for analyst review; nothing was blocked or notified automatically.")
    print(f"\nDemo complete. Alerts raised: {alerts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
