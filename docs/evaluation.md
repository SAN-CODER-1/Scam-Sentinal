# Evaluation plan

Claims in the pitch must be backed by controlled evaluation on labelled synthetic data or analyst-reviewed pilot data. Nothing here is measured yet.

## 1. Datasets

| Dataset | Content | Size target |
| --- | --- | --- |
| `data/synthetic/complaints.csv` | English, Tamil, Tanglish complaints across six scam types | 12 now, 60+ for evaluation |
| `data/synthetic/expected_links.json` | Ground-truth campaign assignments and expected relation classes | maintained with the dataset |
| Extraction gold set | Indicator spans and types per complaint | 60 complaints |
| Successor fixtures | Local test pages reusing campaign template/payment ID | 4 scenarios |

All names, domains (`.example`), phone numbers (reserved ranges where possible) and UPI handles are synthetic.

## 2. Metrics

| Area | Metric | Method |
| --- | --- | --- |
| Extraction | Precision, recall, F1 per indicator type | Compare to gold spans after normalisation |
| UPI vs email | Misclassification rate | Gold labels |
| Correlation | Precision/recall of `exact`/`strong` pairs; false-link rate on `unverified` | Against expected links; false-link rate on shared-infra decoys should be zero |
| Campaign grouping | Adjusted pair F1 among approved links | Compare to ground-truth campaigns |
| Successor detection | Recall and false-alert rate per fixture | Run monitor sweep over fixtures |
| RAG retrieval | Recall@5, MRR on question-answer set | 30 hand-written analyst questions |
| RAG grounding | Citation validity rate, unsupported-claim rate, refusal correctness | Manual review of 30 answers |
| Risk rules | Regression on fired-rule snapshots | Versioned snapshot tests |
| Performance | Latency and peak RAM per stage on 16 GB CPU laptop | Recorded runs |

## 3. Anti-claims

- The rule score is not calibrated as a probability and must never be reported as accuracy of fraud detection.
- Similarity thresholds are tuned on synthetic data and are reported as configuration, not findings.
- No claim of real-world precision until pilot data is reviewed by analysts.

## 4. Reproducibility

Every evaluation runs from `scripts/evaluate.py` (planned) against pinned model versions and prints the versions, dataset hash and metric table. Results are committed under `docs/eval/`.
