# CyberSentinel AI

**Agentic cyber patrolling, digital intelligence and scam campaign tracking for Cyber Crime Wing investigators.**

CyberSentinel turns isolated cyber complaints into connected scam-campaign intelligence. It ingests NCRP complaint exports, extracts and normalises indicators, correlates them across complaints, passively inspects suspicious websites, fingerprints page templates, scores investigative risk with versioned rules, and tracks campaigns — including successor domains — until a human analyst decides what happens next.

> **Scope and safety.** This system produces investigative *leads*, not verdicts. It does not verify account ownership, attribute criminal responsibility, bypass access controls, contact suspects, or issue legal notices. Every action that leaves the platform requires authorised human approval. All processing is local-first; complaint data does not leave the deployment.

## Status

Working today (deterministic core, 60 passing tests, no model downloads needed):

- Complaint ingestion from CSV with row validation, dedupe and language profile
- Indicator extraction with source spans; UPI/email disambiguation; normalisation
- Correlation with link strength (`exact`, `strong`, `weak`, `unverified`)
- Versioned risk rules → rule score, evidence confidence, review priority, fired rules
- DOM-skeleton, SimHash and dHash fingerprints; evidence SHA-256 manifests
- Campaign grouping from approved links, watch patterns, successor alerts
- FastAPI surface (in-memory store) with review, monitoring and audit endpoints
- React dashboard scaffold that builds and talks to those endpoints
- Offline end-to-end demo: `scripts/demo_run.py`

Planned next: PostgreSQL persistence and migrations, LangGraph orchestration with
human-in-the-loop checkpoints, local LLM nodes (summaries, adjudication, draft
notices), RAG corpus + Case Copilot, sandboxed Playwright inspection live fetcher,
PDF/XLSX exports. See [`docs/requirements.md`](docs/requirements.md).

See [`docs/architecture.md`](docs/architecture.md) for the target design and [`docs/requirements.md`](docs/requirements.md) for scope.

## Quick start (no GPU, no model downloads)

The deterministic core needs only Python 3.11+ and the standard library.

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -e apps/api
python -m unittest discover -s apps/api/tests -v
python scripts/demo_run.py
```

`scripts/demo_run.py` runs the synthetic complaint set end to end and prints detected campaigns.

API:

```bash
pip install -e "apps/api[api]"
uvicorn app.main:app --reload --app-dir apps/api      # http://localhost:8000/docs
```

Dashboard (second terminal):

```bash
cd apps/web
npm install
npm run dev                                          # http://localhost:5173, proxies /api to :8000
```

Full stack with local models (Postgres + Ollama; LLM/RAG nodes are not wired yet):

```bash
docker compose up -d postgres ollama
docker compose run --rm --profile jobs ollama-pull
docker compose up api web
```

## Repository layout

| Path | Purpose |
| --- | --- |
| `docs/` | Architecture, requirements, data model, model/RAG design, safety, evaluation |
| `apps/api/app/core/` | Deterministic extraction, correlation, risk, fingerprinting, evidence, campaigns |
| `apps/api/app/api/` | FastAPI routes |
| `apps/api/tests/` | Unit tests for the deterministic core |
| `apps/web/` | React + Vite + Tailwind dashboard (scaffold) |
| `data/synthetic/` | Synthetic complaints and expected campaign links |
| `data/rules/` | Versioned risk rules |
| `data/knowledge/` | Seed corpus for RAG (public sources only) |
| `infra/` | Compose stack, Dockerfiles, Ollama Modelfile |
| `scripts/` | Demo runner, seeding, index building, successor simulation |

## Design principles

1. **Evidence first.** Every extracted indicator carries its source span, extractor and confidence. Every derived record stores the model or rule version that produced it.
2. **Deterministic where it matters.** Correlation and scoring are reproducible code and versioned rules, not LLM judgement. The LLM writes and explains; it never decides a score or a link.
3. **Human authority.** Campaign approval, notice drafting and any external action are gated.
4. **Local by default.** Quantised local LLM, local embeddings, local vector store, local evidence.
5. **Passive only.** Website inspection records what a normal visitor sees. CAPTCHAs, logins and blocks are recorded as observations, never circumvented.

## Licence

Proprietary / hackathon use. See `LICENSE`.
