"""FastAPI application for CyberSentinel AI (demo persistence: in-memory store).

Run:  uvicorn app.main:app --reload --app-dir apps/api
Interactive docs: http://localhost:8000/docs
"""

from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import __version__
from .core.config import Settings
from .services.ingestion import ingest_rows
from .state import Store

settings = Settings()


def create_app() -> FastAPI:
    app = FastAPI(
        title="CyberSentinel AI",
        version=__version__,
        description=(
            "Campaign-aware agentic cyber intelligence. All outputs are investigative leads "
            "for authorised human review. Rule scores are triage signals, not probabilities of fraud."
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.store = Store.load_demo(settings)

    def store(request: Request) -> Store:
        return request.app.state.store

    # ------------------------------------------------------------------ models
    class ReviewIn(BaseModel):
        decision: Literal["approved", "rejected"]
        actor: str = Field(default="analyst", min_length=1, max_length=80)
        note: str = ""

    class IngestIn(BaseModel):
        rows: list[dict]
        actor: str = "analyst"
        source: str = "upload"

    class AlertActionIn(BaseModel):
        actor: str = "analyst"
        note: str = ""

    # ------------------------------------------------------------------- meta
    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "mode": "deterministic-core"}

    @app.get("/api/v1/overview")
    def overview(request: Request) -> dict:
        s = store(request)
        items = list(s.complaints.values())
        by_priority: dict[str, int] = {"low": 0, "medium": 0, "high": 0}
        for item in items:
            by_priority[item.risk.review_priority] += 1
        return {
            "complaints": len(items),
            "domains": len({i.value for it in items for i in it.indicators if i.type == "domain"}),
            "campaigns": len(s.campaigns),
            "proposed_links": sum(1 for c in s.correlations if c.status == "proposed"),
            "approved_links": sum(1 for c in s.correlations if c.status == "approved"),
            "open_alerts": sum(1 for a in s.alerts if a.status == "open"),
            "by_priority": by_priority,
            "rules_version": s.rules.get("version", "unknown"),
        }

    # -------------------------------------------------------------- complaints
    @app.get("/api/v1/complaints")
    def list_complaints(request: Request) -> list[dict]:
        s = store(request)
        rows = []
        for cid, item in s.complaints.items():
            d = item.as_dict()
            d["campaign_id"] = next((c.id for c in s.campaigns.values() if cid in c.members), None)
            rows.append(d)
        rows.sort(key=lambda r: (-(r["risk"] or {}).get("rule_score", 0), r["complaint_id"]))
        return rows

    @app.post("/api/v1/complaints/import")
    def import_complaints(body: IngestIn, request: Request) -> dict:
        s = store(request)
        report = ingest_rows(body.rows, source=body.source)
        accepted = s.ingest(report.accepted, actor=body.actor, note="CSV import")
        return {
            **report.summary(),
            "imported_ids": accepted,
            "row_errors": [e.__dict__ for e in report.errors],
        }

    # ------------------------------------------------------------- correlations
    @app.get("/api/v1/correlations")
    def list_correlations(request: Request, status: str | None = None) -> list[dict]:
        s = store(request)
        rows = [c.as_dict() for c in s.correlations]
        if status:
            rows = [r for r in rows if r["status"] == status]
        return rows

    @app.post("/api/v1/correlations/{a}/{b}/review")
    def review_correlation(a: str, b: str, body: ReviewIn, request: Request) -> dict:
        try:
            updated = store(request).review_correlation(a, b, body.decision, body.actor, body.note)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if updated is None:
            raise HTTPException(status_code=404, detail="correlation not found")
        return updated.as_dict()

    # ---------------------------------------------------------------- campaigns
    @app.get("/api/v1/campaigns")
    def list_campaigns(request: Request) -> list[dict]:
        return [c.as_dict() for c in store(request).campaigns.values()]

    @app.get("/api/v1/campaigns/{campaign_id}")
    def get_campaign(campaign_id: str, request: Request) -> dict:
        s = store(request)
        c = s.campaigns.get(campaign_id)
        if not c:
            raise HTTPException(status_code=404, detail="campaign not found")
        return {**c.as_dict(), "watch_patterns": c.watch_patterns()}

    # ------------------------------------------------------------------ monitor
    @app.post("/api/v1/monitor/simulate-successor")
    def simulate_successor(request: Request) -> dict:
        alerts = store(request).simulate_successor(actor="monitor:demo")
        return {"alerts_raised": [a.__dict__ for a in alerts]}

    @app.get("/api/v1/alerts")
    def list_alerts(request: Request) -> list[dict]:
        return [a.__dict__ for a in store(request).alerts]

    @app.post("/api/v1/alerts/{alert_id}/dismiss")
    def dismiss_alert(alert_id: str, body: AlertActionIn, request: Request) -> dict:
        ok = store(request).dismiss_alert(alert_id, body.actor, body.note)
        if not ok:
            raise HTTPException(status_code=404, detail="alert not found")
        return {"status": "dismissed", "alert_id": alert_id}

    # -------------------------------------------------------------------- audit
    @app.get("/api/v1/audit")
    def list_audit(request: Request) -> list[dict]:
        return store(request).audit

    return app


app = create_app()
