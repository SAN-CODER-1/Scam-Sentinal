# Data model

PostgreSQL 16 with pgvector. Every derived table carries `*_version` (rule or model version) and timestamps.

## Entity groups

```
complaint_sources —< raw_files —< complaints —< complaint_indicators >— indicators
                                      │
                                      ├──< complaint_summaries
                                      ├──< inspections —< inspection_artifacts
                                      └──< risk_assessments

indicators / inspections —< correlations >— (complaints | indicators | inspections)
campaigns —< campaign_members
campaigns —< campaign_patterns —< alerts
campaigns —< notices >— rag_documents (template/clause)
evidence_manifests —< evidence_items
```

## Tables

| Table | Key columns |
| --- | --- |
| `users` | id, email, name, role (`analyst`, `senior_analyst`, `legal`, `admin`), active |
| `complaints` | id, source, external_ref, raw_text, platform, reported_at, received_at, language, text_hash (unique with source), status (`new`, `triaged`, `linked`, `closed`), raw_file_id |
| `complaint_summaries` | id, complaint_id, summary, scam_type, requested_action, citations jsonb, model, model_version, created_at |
| `indicators` | id, type (`url`, `domain`, `upi`, `phone`, `email`, `handle`, `wallet`, `ip`, `asn`, `nameserver`, `cert_fp`), value (normalised, unique with type), first_seen, last_seen |
| `complaint_indicators` | complaint_id, indicator_id, raw_value, span_start, span_end, extractor, confidence, extractor_version |
| `inspections` | id, url, domain, started_at, finished_at, final_url, status_code, redirect_chain jsonb, outcome (`observed`, `blocked`, `challenge`, `login_wall`, `error`), error, screenshot_artifact_id |
| `inspection_artifacts` | id, inspection_id, kind (`screenshot`, `html`, `headers`, `text`), sha256, size_bytes, path, dom_hash, simhash, phash |
| `domain_intel` | domain, source, payload jsonb, fetched_at, status (`ok`, `unavailable`) — one row per (domain, source) observation |
| `correlations` | id, src_type, src_id, dst_type, dst_id, relation (`exact`, `strong`, `weak`, `unverified`), score, signals jsonb, rationale, rule_version, status (`proposed`, `approved`, `rejected`), reviewed_by, reviewed_at, review_note |
| `campaigns` | id, name, summary, status (`active`, `dormant`, `closed`), created_by, created_at |
| `campaign_members` | campaign_id, entity_type, entity_id, added_via_correlation_id, added_at |
| `campaign_patterns` | id, campaign_id, pattern_type (`upi`, `phone`, `handle`, `email`, `dom_hash`, `simhash`, `phash`, `keyword_set`), value, threshold, active |
| `risk_assessments` | id, subject_type (`complaint`, `inspection`, `campaign`), subject_id, rule_score, evidence_confidence (`low`, `medium`, `high`), review_priority (`low`, `medium`, `high`), fired_rules jsonb, rule_version, computed_at, reviewed_by |
| `evidence_items` | id, manifest_id, kind, path, sha256, size_bytes, collected_at, collector, source_ref |
| `evidence_manifests` | id, subject_type, subject_id, root_hash, item_count, created_at, created_by |
| `alerts` | id, type (`successor_domain`, `watch_match`, `reused_payment_id`), campaign_id, subject_ref, matched_patterns jsonb, confidence, status (`open`, `linked`, `dismissed`), created_at, resolved_by |
| `notices` | id, campaign_id, template_id, draft_text, citations jsonb, status (`draft`, `pending_legal`, `approved`, `rejected`, `issued`), version, created_by, approved_by, approved_at |
| `monitoring_watches` | id, campaign_id, pattern_id, schedule, last_run_at, next_run_at, active |
| `agent_runs` | id, thread_id, graph, node, input_hash, output_hash, status, error, started_at, finished_at, model_versions jsonb |
| `audit_log` | id (bigserial), actor_type, actor_id, action, entity_type, entity_id, before_hash, after_hash, detail jsonb, created_at — append-only (revoke UPDATE/DELETE) |
| `model_registry` | task, model_name, version, quantisation, license, sha256, active |
| `rag_documents` | id, title, source_url, publisher, license, effective_date, kind (`advisory`, `sop`, `playbook`, `template`, `clause`, `closed_case`), ingested_at |
| `rag_chunks` | id, document_id, ordinal, text, token_count, embedding vector(384), tsv tsvector, metadata jsonb |

## Indexes

- Unique: `complaints(source, text_hash)`, `indicators(type, value)`.
- GIN: `rag_chunks.tsv`, `correlations.signals`, `risk_assessments.fired_rules`.
- HNSW: `rag_chunks.embedding` (cosine).
- B-tree: all foreign keys, `alerts(status, created_at)`, `audit_log(created_at)`.

## Provenance rules

1. Indicators are immutable. Re-extraction with a new extractor version adds rows under the new version rather than updating old ones.
2. Correlations and risk assessments are append-only; a new rule version produces new rows.
3. Deletion is logical only, except synthetic demo data.
4. `text_hash` is SHA-256 over the UTF-8 NFC-normalised raw complaint text.
