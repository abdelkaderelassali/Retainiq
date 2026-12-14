# RetainIQ — Technical report draft

**Status:** implementation narrative for the team to edit. This Markdown source is not yet a paginated 15–20-page submission. Replace the evidence placeholders with actual run results, diagrams/screenshots, benchmarks, student names and instructor-approved scope. Do not invent metrics.

## 1. Business problem

Subscription cancellation reduces recurring revenue and can make customer acquisition spending less effective. A retention team cannot contact every subscriber. Its decision is therefore both predictive and operational: identify accounts with elevated cancellation risk, then choose which accounts merit review given limited capacity and uncertain intervention benefits.

RetainIQ estimates cancellation probability over the next 30 days, presents observable risk signals, and constructs a contact review queue. The user remains responsible for deciding whether and how to contact a customer. The software does not send customer communications or apply offers.

## 2. Scope and success criteria

The educational goal is an end-to-end decision platform covering ingestion, distributed transformations, lakehouse quality, analytical serving, ML, orchestration, experiment tracking, visualization, monitoring and governance. Functional success means a source event can be traced through Kafka and Delta into a published prediction, with provenance and a model version.

Predictive success must be evaluated relative to baselines on a held-out temporal period. Operational success includes reliable retries, stable counts under repeated processing, rejected-record traceability and visible freshness. Business success cannot be inferred from a high AUC alone: the assumed economics require campaign validation.

## 3. Data and generation

The generator produces a historical CSV and live PostgreSQL snapshots. Each snapshot is an immutable observation carrying a customer key, observation date, plan, region and nine behavioral/contract features. Historical rows additionally contain a binary future-cancellation target and its availability date. Live rows deliberately omit the target and availability date.

The default history has 12,000 distinct synthetic customers across 150 observation dates, all old enough for a 30-day target to mature. Historical rows are generated deterministically with seed 42. Cancellation is sampled from a noisy logistic relationship involving engagement, support, payments, inactivity, tenure, contract duration and auto-renewal. The formula is an explicit teaching assumption, not an empirical claim about a real company.

The stream uses a different random seed and a separate customer-ID namespace. It inserts an observation every five seconds by default. History is generated once and retained on its volume so scheduled orchestration does not silently rewrite ground truth. Increase `DEMO_CUSTOMERS` before the initial generation for scale experiments; the default is designed for a laptop demonstration.

## 4. Architecture choice

Lambda is appropriate because the input sources naturally contain both a mature historical batch and newly arriving unlabeled snapshots. A batch path loads the CSV, while a speed path captures PostgreSQL changes with Debezium and consumes Kafka using Structured Streaming. Both reach a common Silver/Gold implementation.

The architecture diagram in the README identifies components, flow directions, medallion layers and serving outputs. This shared transformation logic reduces business-rule divergence between the two paths. The implementation trades simplicity for scale: Silver/Gold are rebuilt from retained Bronze each publication cycle. A production-sized implementation would use incremental merge/aggregation while preserving the same snapshot semantics.

## 5. CDC and streaming semantics

PostgreSQL logical replication is enabled. Debezium runs as a Kafka Connect connector using `pgoutput`, a dedicated replication slot and a publication filtered to `public.customer_snapshots`. The connector performs an initial snapshot and then emits source changes to `subscriptions.public.customer_snapshots`.

Bronze stores the original Kafka value envelope, topic, partition, offset, source timestamp and ingestion timestamp. A durable Structured Streaming checkpoint manages committed offsets for the Delta sink. Initial consumption starts from the earliest retained offsets. Loss of required Kafka data fails explicitly rather than silently skipping offsets.

The source model is append-only. The application extracts the JSONB snapshot from the Debezium `after` payload. Immutable snapshot conflicts fail the quality stage. Arbitrary source mutations and deletions are not modeled as a full customer-state CDC application; that extension requires event ordering and explicit upsert/tombstone semantics.

## 6. Bronze storage and replay

History is stored as source JSON strings with provenance in Delta Bronze. A SHA-256 hash of each historical payload supports idempotent insert-only merging: repeating a batch does not add the same raw content again. CDC envelopes remain append-only, retaining a basis for investigation and reprocessing.

Checkpoints and lake data use persistent Docker volumes. Kafka retention is seven days. Retaining Bronze allows Silver/Gold logic to be rerun beyond Kafka's replay window while the lake volume remains available. Deleting a streaming checkpoint changes ingestion semantics and can reinsert Kafka records into Bronze; Silver's immutable-key deduplication protects downstream counts but does not make careless checkpoint removal an operational practice.

## 7. Silver quality and reconciliation

The quality stage combines both Bronze sources and parses the snapshot schema. It casts dates and numeric values, then checks required identifiers, valid observation dates, feature ranges, binary fields, and label availability consistency. A labeled observation must have a label availability date exactly 30 days after observation. Invalid rows retain their payload and provenance in a quarantine Delta table.

Valid rows are checked for conflicting contents under the same snapshot ID. Conflicts stop processing rather than selecting an arbitrary version. Repeated identical snapshots are deduplicated. Great Expectations runs completeness, uniqueness and range expectations on the accepted Silver candidate, and a failed validation prevents Silver publication. A JSON report stores input, valid, rejected and validation statistics.

The report distinguishes rejected rows from duplicates: input count need not equal valid count plus rejected count because valid data is deduplicated. Unexpected source schema changes, malformed numeric values, and label eligibility changes should be tested before adding new source systems.

## 8. Gold analytics

Gold features preserve the cleaned snapshot and add `label_mature`. The analytical cube groups by observation date, plan and region, exposing customer count, average fee and observed mature churn rate. Live snapshots have no observed target and therefore cannot contribute to measured churn rates.

The cube is implemented with Spark aggregation APIs, equivalent to a Spark SQL GROUP BY over the same dimensions. PostgreSQL is a serving copy for responsive UI queries, not the authoritative lakehouse. Spark computes all lakehouse transformations and ML features before serving publication.

## 9. Feature engineering and target design

The model uses tenure, monthly fee, sessions over the preceding 30 days, relative usage change, support tickets over the preceding 30 days, payment failures over the preceding 30 days, days since login, contract length and auto-renewal. A vector assembler creates the ML feature vector and a standard scaler estimates its parameters using training data only.

Customer identifiers, observation metadata, `churn_30d`, and `label_available_date` are excluded from the feature vector. All features must refer to information available at the observation date. Real datasets need timestamp-level verification: a cancellation flag, termination reason or post-observation payment outcome must not be backfilled into historical features.

## 10. Temporal experiment design

The date range determines validation and test boundaries at 50% and 80% of its span. Training includes only observations whose 30-day labels are available by validation start. Validation begins at the first boundary but includes only labels available by test start. Test observations begin at the second boundary. Embargoed dates are deliberately excluded rather than assigned randomly.

Each split must contain at least 20 observations and both classes or training fails. The synthetic history has one observation per customer. When introducing repeated real customer snapshots, evaluate the relationship between serving population and temporal cohorts, censoring, overlapping label windows and customer recurrence. A simple random split would overstate validity in many subscription settings.

## 11. Models and selection

Three Spark MLlib candidates are fitted: regularized logistic regression, random forest and gradient-boosted trees. The measured 12 December upgrade, calibration protocol, reliability, Top-K and SHAP evidence supersede the initial run below: see [current measured model results](model-improvements.md). Logistic regression provides a useful linear probability-ranking baseline, while the forest can capture nonlinear interactions. Both share the same assembled/scaled training features.

Validation PR AUC selects the candidate. A grid of probability thresholds is evaluated on validation data; the maximum validation F1 determines the operational threshold for that candidate. Only the selected candidate is evaluated on the held-out test period. The test period is not used to choose the model or threshold.

MLflow records split sizes, features, target horizon, date boundaries, threshold, candidate validation results, selected test results and the Spark PipelineModel artifact. A versioned local model directory and atomically replaced champion metadata file support consistent scoring within the serialized job worker. This is a demo promotion policy; production acceptance gates are not implemented.

## 12. Results and interpretation

An actual local run on 11 December 2026 selected logistic regression, MLflow run `b887f526a6924880aa89bfbe94f01235`. Validation begins 28 July 2026 and the test period begins 11 September 2026. Results below are measured on generated synthetic data; they do not establish performance on real subscribers. The runner saves full evaluation metadata under `artifacts/model-evaluation.json` when copied from the lake.

| Evidence | Actual result |
|---|---|
| Training / validation / test rows | 3,600 / 1,280 / 2,480 |
| Logistic regression validation PR AUC | 0.5954 |
| Random forest validation PR AUC | Pending run evidence |
| Selected model and threshold | Logistic regression; probability threshold 0.25 |
| Held-out test ROC AUC / PR AUC | 0.8885 / 0.6240 |
| Test precision / recall / F1 | 0.5294 / 0.6518 / 0.5843 |
| Test Brier | 0.08716 |
| Test TP / FP / FN / TN | 234 / 208 / 125 / 1,913 |
| Test prevalence PR reference / baseline Brier | 0.14476 / 0.12380 |
| Quality input / valid / rejects | 12,133 / 12,133 / 0; 22/22 expectations passed |

Compare Brier error against a constant train-prevalence probability baseline. Interpret PR AUC relative to test prevalence. Accuracy alone can reward predicting the majority class. Synthetic results validate the pipeline's mechanics and its ability to learn the constructed relationship; they do not establish performance on real subscribers.

## 13. Orchestration and reliability

The Airflow DAG sequences history generation, batch ingestion, Silver quality, Gold features/cube, optional training, scoring and serving publication. It schedules every five minutes, disables catchup, limits concurrent runs to one and retries failed tasks twice. The independent streaming service continually commits Kafka data to Bronze.

Airflow sends allowlisted stage requests to an internal HTTP worker. That worker serializes subprocess execution and does not mount the host Docker socket. Training runs on first execution, manual runs and the midnight interval; a PSI drift request additionally requires new mature labels and a six-hour cooldown. Scoring joins the Gold and optional-training branches using a skip-aware trigger rule, so existing models can score on other scheduled runs.

Serving publication deletes/replaces predictions and cube rows inside one PostgreSQL transaction and records a completed pipeline run. Readers observe either the previous or committed serving snapshot. Failures before commit preserve the previous served data. Persistent pipeline artifacts allow later stages to be rerun, but operators must avoid mixing manual jobs with an active DAG run.

## 14. Decision dashboard and monitoring

The React/Vite business dashboard consumes a Python HTTP API with serving reads and restricted campaign writes and exposes plan/region/risk filters, customer counts, risk distributions, probability-weighted monthly fees, the positive-scenario-value retention queue, contact capacity and CSV export. A French question composer routes supported questions to declared retention, offer, history and model analyses without generating SQL or calling an external AI. Historical analytics and model evidence are separate views. A searchable metadata catalog makes ownership, lineage and policy visible. Local CSV previews remain within the browser and are not added to model training.

The retention scenario uses churn probability × assumed 20% success among would-be churners × six retained months × 70% margin, minus ten units of contact cost. These constants are illustrative and clearly labeled. Action signals are account-level business rules, not causal explanations or feature attributions.

Prometheus scrapes source count, source freshness, published count, quality rejects, publication age and database-query health every five seconds. Grafana panels are provisioned automatically. Source freshness and publication freshness describe different stages: rapid ingestion does not imply per-event business scoring. There is no configured Kafka consumer-lag exporter, host resource monitor or paging alert policy in this version.

## 15. Governance and privacy

The catalog includes dataset names, layer, owners, grain/schema, classification, upstream/downstream relations and retention-policy targets. Generated identifiers are fictitious; no personal contact data is used. Host interfaces bind to localhost, internal-only components avoid published ports, and the campaign API has restricted writes and monitoring uses a SELECT-only database role.

Demo credentials, unauthenticated local dashboards, a privileged pipeline account and absent automated erasure make this unsuitable for real customer deployment without further controls. Documented retention periods are not automatically enforced. Privacy readiness requires review of actual processing purposes, access, retention, rights handling, profiling risks and artifact/backup removal. See the governance document for precise implemented-versus-planned boundaries.

## 16. Scale, operational limits and future work

Spark currently runs in local mode with two worker threads. Distributed APIs permit migration to a cluster, but the demo does not prove multi-machine throughput. The default small dataset does not by itself justify Big Data infrastructure. The completed [1M/10M local benchmark](benchmark-results.md) records measured stage durations, sampled peak RAM and storage. It includes production quality/Gold/inference, excluding CDC throughput, serving publication and full-size retraining.

Near-term improvements include incremental Silver/Gold processing, source schema contracts and evolution tests, consumer-lag and resource metrics, authenticated access, least-privilege ingestion/training accounts, automated policy enforcement and expanded drift/calibration validation on real data. After obtaining real campaign outcomes, evaluate intervention effects through randomized experiments before adding treatment-specific recommendations or uplift modeling.

## 17. Conclusion and evidence checklist

RetainIQ connects subscription risk prediction to an operational review queue through an inspectable medallion pipeline. Its main educational strength is the traceable chain from CDC event and batch history to validated data, temporal ML evaluation, versioned predictions and business/operational views.

Before submission, obtain subject approval, verify uniqueness versus other teams, fill actual member contributions, include the measured benchmark with its scope limits, export a 10–15-slide deck, format this report to 15–20 pages with the required figures and actual results, and rehearse the live demonstration. The final report should state observed outcomes and limitations rather than treating the presence of code as evidence of a successful run.


## 12 December implementation addendum

[Current model evidence](model-improvements.md), [measured benchmarks](benchmark-results.md), [KKBox readiness](kkbox-readiness.md) and [verification](verification.md) provide the latest measured state. Earlier numerical results in this draft are historical. Feature/score PSI is exported to Prometheus/Grafana. The campaign pilot now persists immutable randomized treatment/control assignments, contact timestamps and outcomes; 30-day follow-up maturity and controlled observations are required before uplift analysis. The current system records outcomes without estimating treatment effects. Real KKBox training remains unperformed because authorized input files were unavailable.

## Decision Center extension

The project now includes [budget/action planning, synthetic multi-arm uplift, controlled simulated execution and seconds-scale Kafka payment tasks](decision-center.md). This supersedes earlier statements that uplift is entirely future work: a model is fitted and evaluated on a declared synthetic randomized trial; no real-outcome uplift model is claimed. The original calibrated MLlib churn model remains separate. The new report records the optimizer, frozen input lineage, randomized simulation, actual event latency, verification and material limits.
