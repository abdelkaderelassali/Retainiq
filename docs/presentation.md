# RetainIQ — 12-slide presentation source

Status: slide content source, not an exported PowerPoint. Add actual run evidence before presenting.

---

## 1. RetainIQ: subscription retention intelligence

- Predict 30-day cancellation risk.
- Prioritize customer review using explicit economic assumptions.
- Team names, course and date: to complete.

Speaker note: describe the chosen subscription business and confirm instructor approval.

---

## 2. The decision we support

- Limited contact capacity; many subscribers.
- Questions: who is at risk, what signals need review, whom to contact first?
- Human decisions; no automatic outreach.

---

## 3. Data and target

- Reproducible historical CSV + live PostgreSQL snapshots captured by CDC.
- Synthetic data, no private customer records.
- Target: cancellation in the next 30 days; live targets remain unknown.
- Actual demo volume and stream rate: insert measured values.

---

## 4. Why Lambda?

- Mature historical labels arrive in batch; new observations arrive continuously.
- Shared reconciliation into Silver and Gold.
- Insert README architecture diagram.
- Limitation: full Gold rebuilds in local demo.

---

## 5. From source to Bronze

- PostgreSQL → Debezium/Kafka Connect → Kafka → Spark Structured Streaming.
- Original envelopes, ingestion metadata, Kafka offsets.
- Persistent checkpoint and Delta append sink.
- Insert actual connector/task status and stream evidence.

---

## 6. Silver quality and Gold analytics

- Type, completeness, range, label-consistency and uniqueness checks.
- Quarantine invalid rows; fail conflicting immutable snapshots.
- Great Expectations validation gate.
- Cube dimensions: date, plan, region; Gold ML features.

---

## 7. Leakage-aware prediction

- Nine behavioral and subscription features available at observation time.
- Exclude future outcomes and identifiers from feature vector.
- Chronological train/validation/test with 30-day label embargo.
- Logistic regression versus random forest in Spark MLlib.

---

## 8. Actual model results

- Selected logistic regression, threshold 0.25; validation PR AUC 0.5954.
- Test ROC AUC 0.8885; PR AUC 0.6240; precision 0.5294; recall 0.6518; F1 0.5843.
- Brier 0.08716 versus constant baseline 0.12380; test prevalence 0.14476.
- Confusion counts: TP 234, FP 208, FN 125, TN 1,913; test n = 2,480.
- Synthetic performance does not establish real-customer accuracy.

---

## 9. Airflow and MLflow

- One DAG sequences ingestion through publication; retries and serialized tasks.
- First/manual/daily training; other scheduled runs reuse model.
- MLflow tracks candidates, metrics and model artifacts.
- Insert actual successful DAG and MLflow screenshots.

---

## 10. Retention workspace

- Portfolio risk distribution, plan/region filters and contact capacity.
- Positive-value queue with account signals and CSV export.
- Scenario value uses explicit success, margin, duration and cost assumptions.
- Insert actual dashboard screenshot.

---

## 11. Monitoring and governance

- Grafana: source count, source freshness, published scores, publication age, rejects.
- Searchable catalog: owners, schemas, lineage and retention-policy targets.
- Synthetic identifiers, localhost interfaces and read-only reporting roles.
- Authentication, audit, automated erasure and production controls remain future work.

---

## 12. Demonstration, limits and next steps

- Trace one source event through CDC → Bronze → Silver → Gold → dashboard.
- Present actual scale benchmark and team contributions.
- Local mode and synthetic behaviors limit conclusions.
- Next: incremental processing, real-data validation, calibration/drift checks, randomized retention experiments.

