# Requirements

Status labels: **done** = implemented in the deterministic core today, **scaffold** = interfaces exist, **planned** = specified for the next milestones.

## 1. Functional requirements

### FR-1 Ingestion

| ID | Requirement | Status |
| --- | --- | --- |
| FR-1.1 | Import complaint files from XLSX and CSV with schema validation | CSV done; XLSX planned, needed for real NCRP files |
| FR-1.2 | Reject rows with missing required fields, reporting row-level errors | done |
| FR-1.3 | Deduplicate complaints on source reference and normalised text hash; duplicates are recorded, not silently dropped | done (text hash); source reference planned with persistence |
| FR-1.4 | Preserve original complaint text unmodified alongside normalised copy | done |
| FR-1.5 | Support English, Tamil and mixed-script text; detect script profile per complaint | done (detection), planned (language tag storage) |

### FR-2 Indicator extraction

| ID | Requirement | Status |
| --- | --- | --- |
| FR-2.1 | Extract URLs, domains, UPI IDs, phone numbers, email addresses and messaging handles | done |
| FR-2.2 | Record character spans and extractor name for every indicator | done |
| FR-2.3 | Distinguish UPI IDs from email addresses using PSP handle list and domain shape | done |
| FR-2.4 | Normalise indicators (case, scheme, `www.`, `+91` forms) without losing the raw value | done |
| FR-2.5 | GLiNER proposals may add candidates but must pass the same validators before storage | planned (interface accepts external proposals) |

### FR-3 Summaries

| ID | Requirement | Status |
| --- | --- | --- |
| FR-3.1 | Produce a structured summary (scam type, objective, requested action) per complaint | planned |
| FR-3.2 | Summaries must cite complaint text spans; the LLM may not introduce facts absent from the text | planned |

### FR-4 Correlation and campaign intelligence

| ID | Requirement | Status |
| --- | --- | --- |
| FR-4.1 | Correlate complaints by shared indicators with relation classes `exact`, `strong`, `weak`, `unverified` | done |
| FR-4.2 | Shared infrastructure alone never creates a link proposal | done |
| FR-4.3 | Semantic similarity is a `weak` signal only and is advisory | scaffold (accepts external similarity pairs) |
| FR-4.4 | Campaigns are formed only from analyst-approved links | done (approval simulated in demo) |
| FR-4.5 | Campaigns store watch patterns (identifiers and fingerprints) generated from approved members | done |
| FR-4.6 | Monitoring detects successor domains matching watch patterns and raises alerts with the matched signals | done |

### FR-5 Website investigation

| ID | Requirement | Status |
| --- | --- | --- |
| FR-5.1 | Passively collect final URL, redirect chain, status, screenshot, visible text | planned |
| FR-5.2 | Enrich with RDAP, DNS, TLS, IP/ASN and blacklist results | planned |
| FR-5.3 | Record blocks, CAPTCHAs and login walls as observations | planned |
| FR-5.4 | Enforce an allowlist, rate limit and non-public address restriction | planned |

### FR-6 Payment intelligence

| ID | Requirement | Status |
| --- | --- | --- |
| FR-6.1 | Track payment identifiers (UPI IDs, wallet/QR references found in text) per complaint | done (UPI IDs) |
| FR-6.2 | Surface payment identifiers reused across complaints | done |
| FR-6.3 | Never label an account owner; observations are separated from ownership assumptions | done |

### FR-7 Risk assessment

| ID | Requirement | Status |
| --- | --- | --- |
| FR-7.1 | Load scoring rules from a versioned data file | done |
| FR-7.2 | Output three independent results: rule score, evidence confidence, review priority | done |
| FR-7.3 | Emit the list of fired rules with points and matched terms | done |
| FR-7.4 | State clearly that scores are triage signals, not probabilities | done |

### FR-8 Evidence and provenance

| ID | Requirement | Status |
| --- | --- | --- |
| FR-8.1 | Hash every collected artefact with SHA-256 | done |
| FR-8.2 | Produce a reproducible manifest with a root hash over all artefact hashes | done |
| FR-8.3 | Store model and rule versions on every derived record | done |

### FR-9 Knowledge retrieval and copilot

| ID | Requirement | Status |
| --- | --- | --- |
| FR-9.1 | Build a local vector index over a curated, source-attributed knowledge corpus | planned |
| FR-9.2 | Answer analyst questions with citations to ingested records; refuse when evidence is insufficient | planned |
| FR-9.3 | Draft notices from approved templates with clause citations; drafts are always pending Legal Cell | planned |

### FR-10 Monitoring and audit

| ID | Requirement | Status |
| --- | --- | --- |
| FR-10.1 | Scheduled monitoring over active campaigns and new complaint batches | planned |
| FR-10.2 | Append-only audit log of every state change, view of evidence and AI invocation | planned |
| FR-10.3 | Export investigation records as PDF, XLSX and CSV | planned |

## 2. Non-functional requirements

| ID | Requirement |
| --- | --- |
| NFR-1 | **Local-first.** No complaint text, indicator or evidence leaves the deployment. The only outbound calls are passive enrichment to allowlisted services. |
| NFR-2 | **Footprint.** Default stack runs within 16 GB RAM on a CPU-only laptop. |
| NFR-3 | **Reproducibility.** Risk scores and correlation relations recompute identically from stored inputs and versions. |
| NFR-4 | **Idempotency.** Re-ingesting the same batch creates no duplicate complaints, indicators or inspections. |
| NFR-5 | **Auditability.** Every automated state change is attributable to an actor (user or agent) and a version. |
| NFR-6 | **Safety.** No autonomous enforcement, accusation, suspect contact or notice issuance. |
| NFR-7 | **Privacy.** Personal data minimisation; synthetic data in all demos; retention configured per deployment. |
| NFR-8 | **Availability.** LLM or enrichment outage degrades gracefully to deterministic outputs. |

## 3. Non-goals

- Identity attribution or ownership claims from technical indicators.
- Automated takedown, account blocking or legal action.
- Access-control bypass of any kind.
- Any claim of fraud probability from the rule score.
