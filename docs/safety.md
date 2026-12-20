# Safety, privacy and ethics

## 1. Boundaries by design

| Boundary | Mechanism |
| --- | --- |
| Leads, not verdicts | Every score carries "triage signal, not probability of fraud"; relation classes distinguish evidence strength |
| No ownership inference | Shared infrastructure never links; payment observations never assert account ownership |
| Human authority | Campaign approval, unknown-domain inspection, risk acceptance, notices, any external action are gated and audited |
| Passive inspection only | Normal browser navigation; no login, no CAPTCHA solving, no form submission, no exploitation |
| No data egress | Local LLM, local embeddings, local vector store; outbound calls limited to allowlisted passive enrichment |
| Protected classes | Synthetic data only in demos and tests; personal data minimisation and retention controls for deployments |
| Prompt injection resistance | Untrusted text (complaints, web pages) is delimited data; generation calls for untrusted text use no tools |

## 2. Threat model for the platform itself

| Risk | Mitigation |
| --- | --- |
| Malicious page content steers the LLM | Delimited data blocks, no tool access in summarise/copilot calls, output schema validation, injection-attempt flag recorded as an observation |
| SSRF through the inspector | Scheme allowlist (http/https), DNS resolution checked against private ranges at connect time, redirects re-checked, explicit allowlist for local fixtures |
| Evidence tampering | SHA-256 per artefact, manifest root hash, append-only store and audit log |
| Over-broad access | RBAC: analyst, senior analyst, legal, admin; evidence views logged |
| Model hallucination presented as fact | Deterministic engines own scores and links; LLM outputs validated and cite sources or are dropped |

## 3. Red lines for implementation

Do not add features that:

- Automatically block, accuse, notify or contact any person or service.
- Predict fraud probability or guilt from a rule score.
- Bypass authentication, CAPTCHA or access controls.
- Link cases on shared hosting/CDN/registrar alone.
- Send complaint or evidence content to a third-party API.
- Let the LLM issue or approve a legal notice.

## 4. Responsible use

Deployment against real complaint data requires authorisation from the owning unit, a privacy impact assessment, retention rules for complaint and evidence data, and legal review of notice templates before use.
