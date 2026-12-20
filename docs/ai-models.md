# AI models

Everything runs locally. The guiding rule: **language models write and explain; deterministic engines extract, match and score.**

## 1. Shared local LLM — Qwen3 via Ollama

| Item | Value |
| --- | --- |
| Default model | `qwen3:4b-instruct` (Q4_K_M GGUF) |
| Optional | `qwen3:8b-instruct` for drafting when the inspector is idle |
| Serving | Ollama, `num_ctx` 4096, temperature 0.1 for extraction adjudication and 0.3 for drafting |
| Thinking mode | Disabled for structured tasks (`/no_think`), to keep latency predictable |
| Licences | Apache-2.0 (Qwen3) and Ollama terms |

### What the LLM does

| Task | Input | Guardrails |
| --- | --- | --- |
| Complaint summary | Raw complaint text (untrusted, delimited) | Output schema validated; every claim must map to a quoted span, otherwise the field is dropped |
| Scam typology suggestion | Complaint text + extracted indicators | Closed label set; stored as suggestion, never as fact |
| Extraction adjudication | Ambiguous candidates from regex/GLiNER | May only accept or reject candidates; cannot invent new indicators |
| Campaign narrative | Facts already computed by the engines | Numbers are passed in, never generated |
| Draft notice | Template + retrieved clauses + campaign facts | Every clause must cite a retrieved chunk; Legal Cell review mandatory |
| Case Copilot | Retrieved passages only | Answer refused when retrieval confidence is low; citations required |

### What the LLM never does

- Score risk, classify a link as approved, decide ownership or guilt.
- Receive un-delimited page or complaint text as instructions.
- Trigger any external action.
- Use tool calls that reach the network during untrusted-text processing. The summarise, adjudicate, draft and copilot calls are single-turn, no-tools.

### Structured output

All task outputs use JSON matching a Pydantic model. On validation failure the call is retried once with the validation error, then the task degrades to a deterministic template.

## 2. Named-entity proposals — GLiNER

| Item | Value |
| --- | --- |
| Model | `urchade/gliner_multi-v2.1` |
| Role | Multilingual zero-shot proposals for phones, URLs, UPI IDs, emails, handles; useful for mixed-script text where regex misses boundaries |
| Constraint | Proposals pass the same deterministic validators as regex output; GLiNER confidence is stored but never sufficient alone |
| Footprint | ~0.6 GB; exported to ONNX where possible |

The prototype notebook already loads this model; keep it lazy-loaded in a model service.

## 3. Embeddings — multilingual-e5-small

| Item | Value |
| --- | --- |
| Model | `intfloat/multilingual-e5-small`, 384 dimensions |
| Uses | Complaint similarity (weak correlation signal), RAG corpus retrieval |
| Convention | `query: ` prefix on questions, `passage: ` prefix on stored text (fixes the prototype, which used `query:` on both sides) |
| Upgrade path | `multilingual-e5-base` (768-d) when RAM allows; re-index required |

Similarity thresholds are configuration, calibrated on the labelled synthetic set, not constants.

## 4. Fingerprints (no ML weights)

| Fingerprint | Method | Used for |
| --- | --- | --- |
| DOM skeleton hash | Strip text nodes, comments, scripts and volatile attributes (`nonce`, cache-busters), hash the resulting tag/attribute tree | Exact template reuse |
| SimHash | 64-bit over character 4-grams of visible text, weighted by frequency | Near-duplicate page copy; Hamming distance threshold |
| Perceptual hash | 64-bit dHash of screenshot (Pillow, optional dependency) | Visually cloned pages across rebranding |
| Keyword set | Top content tokens after stripping brand and lures | Weak candidate signal for monitoring |

Fingerprints are compared within a campaign, never across unrelated cases automatically.

## 5. Deterministic engines (current code)

Located in `apps/api/app/core`:

| Module | Function |
| --- | --- |
| `normalize.py` | URL, domain, UPI, phone, handle, email normalisation |
| `extract.py` | Regex extraction with spans and UPI/email disambiguation |
| `correlation.py` | Pairwise and cluster correlation with relation classes |
| `fingerprint.py` | DOM skeleton hash, SimHash, dHash |
| `risk.py` | Versioned rule evaluation producing three independent outputs |
| `evidence.py` | SHA-256 hashing and manifest root hash |
| `campaign.py` | Campaign grouping, watch patterns, successor detection |

## 6. Model registry

Every model is pinned in `infra/ollama/Modelfile` or a requirements lock, recorded in `model_registry`, and shown on the Audit page. Prompts live in `apps/api/app/agents/prompts/` with a version constant; changing a prompt version is a reviewable change.
