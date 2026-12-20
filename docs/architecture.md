# Architecture

## 1. Position

CyberSentinel AI is a **campaign-aware agentic cyber intelligence and investigation platform**. Its unit of work is the scam campaign, not the individual URL. Three pillars:

- **Campaign continuity** — related artefacts stay linked as domains rotate and websites reappear.
- **Evidence provenance** — every observation traces to its source and to the version of the model or rule that produced it.
- **Analyst-controlled investigation** — automation proposes; authorised humans approve.

## 2. System context

```mermaid
flowchart LR
    subgraph Inputs
        A[Daily NCRP complaint XLSX/CSV]
        B[Internal intelligence DB]
        C[Public enrichment: RDAP, DNS, TLS, blacklist]
        D[Curated knowledge corpus]
    end
    subgraph Core[CyberSentinel AI - local deployment]
        O[Investigation Orchestrator]
        AG[Specialised agents]
        R[Deterministic intelligence engines]
        V[(PostgreSQL + pgvector)]
        E[(Evidence store, SHA-256 addressed)]
    end
    subgraph Humans
        AN[Analyst]
        LC[Legal Cell]
    end
    A --> O
    B --> O
    D --> R
    O --> AG --> R
    R --> C
    AG --> V
    R --> V
    R --> E
    V --> AN
    AN -->|approve / reject| O
    AN -->|draft notice| LC
```

## 3. Logical layers

| Layer | Responsibility | Technology |
| --- | --- | --- |
| Experience | Analyst dashboard, review queues, copilot, exports | React, Vite, Tailwind, React Flow |
| API | Auth, RBAC, validation, audit, orchestration entry points | FastAPI |
| Orchestration | Agent state machine, retries, human-in-the-loop interrupts, checkpoints | LangGraph + Postgres checkpointer |
| Agents | Language and investigation tasks around a shared local LLM | Python, prompts, structured outputs |
| Deterministic engines | Extraction validation, normalisation, correlation, fingerprinting, risk, campaign grouping, successor detection | Pure Python (see `apps/api/app/core`) |
| Knowledge (RAG) | Hybrid retrieval over curated corpus and case records, citation validation | pgvector + Postgres full-text, multilingual-e5 |
| Scheduling | Daily ingestion, monitoring sweeps, watch expiry | APScheduler worker |
| Data | System of record, vectors, evidence files | PostgreSQL 16 + pgvector, local filesystem/object store |

## 4. Orchestration graph

```mermaid
flowchart TD
    I[ingest] --> X[extract]
    X --> S[summarise]
    S --> C[correlate]
    C --> P[propose campaign links]
    P --> G1{{HUMAN GATE: approve links}}
    G1 --> W{URL present and allowed?}
    W -- yes --> N[inspect website, passive]
    W -- no --> K[risk assess]
    N --> F[fingerprint and enrich]
    F --> K
    K --> M[evidence manifest]
    M --> R[report]
    R --> G2{{HUMAN GATE: accept assessment}}
```

Monitoring loop: scheduled `monitor` node pulls new complaints and re-inspects watched patterns; it re-enters at `correlate`. A match against an approved campaign's watch patterns raises a **successor alert** and queues it for an analyst.

### Agent responsibilities

| Agent | Graph node(s) | Uses LLM? | Decides anything? |
| --- | --- | --- | --- |
| Complaint Intelligence | `summarise` | Yes | No — summary and objectives only |
| Indicator Extraction | `extract` | Optional adjudication | No — regex + GLiNER propose, validators normalise |
| Intelligence Correlation | `correlate` | Optional explanation | No — relation classes from deterministic rules |
| Website Investigation | `inspect`, `enrich` | No | No — records observations |
| Risk Assessment | `risk` | No | No — versioned rule evaluation |
| Campaign Intelligence | `propose campaign links`, `monitor` | Optional narrative | No — patterns from approved state |

One local LLM service is shared by all agents. There are not six LLMs.

### Human gates

| Gate | Who | Effect of approval |
| --- | --- | --- |
| Campaign link | Analyst | Correlation status `proposed → approved`, campaign membership written |
| Inspection of unknown domain | Analyst | Enables passive inspection under policy |
| Risk assessment acceptance | Analyst | Assessment marked reviewed |
| Draft notice | Analyst then Legal Cell | Draft may be exported; nothing is sent by the platform |
| Successor alert triage | Analyst | Alert linked to campaign or dismissed with reason |

Every gate transition is written to `audit_log` with actor, timestamp, before/after state hash.

## 5. Link strength model

| Relation | Definition | Auto-links? |
| --- | --- | --- |
| `exact` | Same normalised high-specificity identifier (UPI ID, phone, handle) in both records | Proposes link |
| `strong` | Such an identifier **and** an independent signal (template, semantic, visual) | Proposes link |
| `weak` | Only template / content / semantic similarity | Proposes for review, never auto-groups |
| `unverified` | Only shared infrastructure (IP, ASN, hosting, registrar, nameserver) | Never links; needs analyst confirmation and is shown as infrastructure note |

Shared infrastructure is deliberately excluded from grouping: CDNs and shared hosting are common and carry no ownership signal.

## 6. Website inspection policy

- Runs in an isolated container (Playwright Chromium, non-root, no host mounts except an evidence output volume with no-exec).
- Passive GET navigation only: no form submission, no login, no CAPTCHA interaction, no credential use, no JS injection beyond normal page rendering.
- Per-domain rate limit, timeout and response-size caps.
- Non-public addresses are refused in production. Demo fixtures live on an explicit allowlist (`inspector.allowlist`) and are the only non-public targets.
- Blocked, challenged or empty pages are recorded as observations with a reason code, not as evidence of legitimacy or fraud.
- Page content is untrusted input: it is stored as text, never executed as instructions.

## 7. Deployment topology

```
docker compose
├─ postgres      pgvector/pgvector:pg16
├─ ollama        ollama/ollama + Qwen3 4B Q4_K_M (pulled by one-shot job)
├─ api           FastAPI (workers for LangGraph runs)
├─ worker        APScheduler monitoring + ingestion jobs
├─ inspector     Playwright sandbox, invoked per job over an internal queue
└─ web           Vite build served by nginx
```

### Hardware budget (16 GB RAM, CPU only)

| Component | Budget |
| --- | --- |
| Qwen3 4B Q4_K_M (Ollama, `num_ctx` 4096) | ~2.8 GB |
| GLiNER multi (ONNX if available) | ~0.6 GB |
| multilingual-e5-small | ~0.4 GB |
| PostgreSQL + pgvector | ~0.5 GB |
| API + worker + web | ~0.8 GB |
| Chromium (one instance, inspection only) | ~0.7 GB |
| OS + headroom | remainder |

Qwen3 8B Q4 is opt-in and documented as requiring the inspector to be idle during generation. See `docs/ai-models.md`.

## 8. Failure behaviour

- Ingestion is idempotent: a complaint is deduplicated on source + external reference + normalised text hash.
- External enrichment failure marks a field `unavailable` with an error reason; scoring rules treat missing data as unknown, never as reassuring.
- LLM unavailability degrades to templates; RAG answers return extracted passages without generated prose and are labelled as such.
- Inspection failure records the failure as the observation; it never retries aggressively against the target.
