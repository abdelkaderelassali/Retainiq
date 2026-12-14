# Demonstrated fixes — 12 December 2026

## Calibration and ranking

Published model version: `5a1dd113f57248a3a3a2c745ea36a549`, MLflow run `797ed408b8af4937b5f7771f6f359fe2`. The training/calibration-fit/decision/test protocol remains temporal with disjoint calibration subsets. Sigmoid calibration is logistic regression on clipped raw log-odds; clipping at 1e-12 is solely for finite logits, not a cap applied to published scores. Negative sigmoid slopes are ineligible. Raw, sigmoid and isotonic validation Brier scores are persisted for all three candidates and displayed on the calibration page. Calibration requires at least 1% independent-validation improvement over raw; test results do not select it.

For the selected logistic regression:

| Independent validation mapping | Brier (lower is better) |
|---|---:|
| Raw | 0.09366302 |
| Sigmoid / Platt — selected | 0.08967266 |
| Isotonic | 0.09232124 |

Held-out synthetic test Brier: 0.08046043; ECE: 0.01059487. Of 3,985 published predictions at verification time, zero were exactly 100%; maximum was 98.498994%. Counts and extrema can change with ongoing ingestion. No arbitrary 99% score cap was added. Risk ordering uses deployed probability, then raw probability, then snapshot ID. Value ordering preserves retention value first, then raw probability, then snapshot ID. Top-decile evaluation follows the same probability tie-break policy.

## R2 rejection proof

An idempotent source injection inserted `demo-invalid-negative-fee-v1` into PostgreSQL with `monthly_fee=-25`. Debezium/Kafka carried the row into Delta Bronze. The production quality gate rejected it as outside the allowed fee range, preserving CDC provenance and rejection reason. Actual latest quality counts: 16,002 input records, 15,985 unique valid snapshots, one rejected record; the remaining difference is duplicate reconciliation.

A real Spark verification asserted exactly one matching quarantine row and its absence from Silver, Gold features, Gold predictions and PostgreSQL serving predictions. `/systeme` now shows quarantine count 1 plus the source ID and reason. The invalid row remains identifiable as an intentional simulated demonstration; no historical training labels were altered.

## Simulated campaign pilot

Sixteen actual persistent assignments were enrolled with randomized arms: thirteen treatment and three control. Thirteen contact events were simulated for treatment; no control contacts were recorded. Outcomes include four retained, four churned, four no-response and four pending. Every assignment carries `simulated=true`, and enrollment/contact/outcome event payloads carry the same flag. The page banner, each row and client drawer explicitly label the simulation. No customer communication occurred.

Simulated rows are excluded from mature follow-up denominators even after 30 days. These records are separate from ML labels and do not produce uplift or causal-effect estimates. An integration fixture verified the exclusion using an old simulated assignment, and was cleaned afterward.

## Observed verification

- Full quality → Gold → drift → three-model training → scoring → SQL publication completed with exit code 0.
- Five diagnostic unit tests passed, including monotonic, interior sigmoid probabilities and real SHAP additivity; seven API tests passed, including raw-probability tie-break SQL.
- Restricted-role campaign integration passed, including simulation audit flags, blocked control contact, idempotency and effectiveness exclusion.
- Fifteen deployed Edge browser tests passed, including all three new demo checks, client SHAP, separate routes and mobile navigation. Campaign and quarantine screenshots were visually inspected.
- Producer, CDC stream and Spark worker restarted; Airflow DAG unpaused after the controlled run. The resumed scheduled workflow completed successfully with unnecessary retraining skipped.

## Reproduce demo evidence

From the repository root, with the Compose system running and schema initialized:

```powershell
docker compose run --rm --no-deps runner python3 scripts/demo_evidence.py inject
# Allow CDC to commit and the scheduled quality/score/publication cycle to finish.
docker compose run --rm --no-deps runner python3 scripts/demo_evidence.py verify
docker compose run --rm --no-deps runner python3 scripts/demo_evidence.py campaign
```

The injection and campaign seed are repeatable without adding another set. They intentionally persist simulated demo records. Rebuild the runner image after changing script sources. Model details are in [measured model results](model-improvements.md); benchmark figures retain their original model version and scope in [benchmark results](benchmark-results.md).
