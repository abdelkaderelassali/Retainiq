# Verification status

This file records observed checks rather than assuming implementation implies successful integration.

## Realistic data reset — 12 December 2026 (latest)

The generator was rewritten (plan price list in MAD, skewed tenure, one latent engagement level driving sessions/recency/usage/support, contract-dependent auto-renewal, 9.1 % observed monthly churn). All Docker volumes were deleted and the stack rebuilt so history, Kafka, the lake, MLflow and serving data come from the new generator. The first Airflow run succeeded end to end: 12,000 historical rows + CDC rows passed 22/22 Great Expectations checks with 0 rejects, the Lambda reconciliation balanced on both paths, the CDC connector and task were RUNNING, and three candidates were retrained (results in [model evidence](model-improvements.md)). The uplift model was retrained by `uplift-init` on the new generator. Demo evidence was recreated with `scripts/demo_evidence.py`: the intentionally invalid negative-fee row was injected through PostgreSQL, travelled CDC → Kafka → Bronze and was quarantined (`verify` passed: absent from Silver, Gold and serving), and 14 clearly flagged simulated campaign assignments were seeded. **Update — 14 December 2026.** After a Docker restart, a truncated Spark checkpoint (`bronze_cdc/offsets/172–173`, written during shutdown) blocked the stream; the empty files were moved to `/lake/recovery/2026-12-14-bronze-cdc` and the stream resumed (no committed Delta version referenced them). The live producer reused a fixed seed after each restart, cloning 145 customer profiles under new ids; it now seeds from its resume position (15 new rows checked after the fix, 0 clones; earlier clones remain until the next reset). `demo_evidence.py campaign` counted repeated snapshots of one customer, so the pilot stopped at 14; it now counts distinct customers and tops up to 16 (2 control, 14 treatment). A default decision plan (budget 5,000, capacity 100) and its simulated experiment were recreated (100 rows, 19 untouched controls), and `app.realtime demo` produced a payment task 0.92 s after the PostgreSQL insert. Playwright: 20/20 passed. Earlier sections below describe runs on the previous uniform generator; their saved decision plan, record counts and metrics are historical.

## Decision Center v5 — latest iteration

[Measured Decision Center results](decision-center.md): 60,000-row synthetic four-arm trial, 48,000 train / 12,000 test, versioned four-model T-learner and MLflow artifacts; constrained budget/action planning with frozen inputs, same-model risk/random baselines, persistent 80/20 simulated execution, and a Kafka payment-event task inbox. A real PostgreSQL → CDC → Kafka → calibrated score → task test measured 0.674948 seconds from source timestamp. Twenty browser tests passed after fixing mobile tab overflow; four decision unit tests, seven API tests, two structure/syntax tests, restricted-role decision/event integration and actual Kafka delivery checks passed. Test-only previews and integration fixtures were cleaned; the saved 100-client simulation and open event task remain available. These are synthetic local demonstrations, with no real treatment-effect or ROI claim.

## Saturation, quarantine and pilot fixes — latest run

[Measured fix evidence](demo-fixes.md) supersedes earlier calibration metrics: sigmoid won validation (Brier 0.08967 versus isotonic 0.09232 and raw 0.09366), was deployed, and produced no exact 100% scores in 3,985 published clients. An intentionally invalid negative-fee source row was CDC-ingested and quarantined, verified absent from Silver/Gold/serving. Sixteen clearly labelled simulated campaign assignments and outcomes are persisted, excluded from effectiveness evaluation. Fifteen browser tests, five diagnostic tests, seven API tests and restricted-role campaign integration passed.

## Workspace v4 — 12 December 2026

This section supersedes earlier model/benchmark status below; those entries document historical runs.

- Twelve deployed Edge/Playwright checks passed: dedicated routes/mobile navigation, priority economics and units, actual threshold, header/sidebar y=0, exactly zero-height empty histogram bins, three-model comparison, Top-K metrics, reliability curves, ten PSI rows, actual additive per-client SHAP and campaign follow-up UI. Mutation UI tests intercept responses; persistent campaign behavior is separately integrated below. Updated screenshots: `artifacts/improvements-overview.png`, `improvements-calibration.png`, `improvements-shap.png`.
- Seven API unit tests passed in the final API image; four ML diagnostic tests passed, including SHAP; two Airflow policy tests passed; campaign integration passed using disposable fixtures, with immutable arms, blocked control contact, idempotency and outcomes. Live pilot assignment count remained zero after testing.
- Actual three-candidate Spark training and full pipeline completed. Selected calibrated LR version `521610d6ae384b33bf3cde3f28cd126f`: synthetic test Brier 0.08716 raw → 0.08088 deployed; top-decile precision 65.73%, lift 4.540. Portable/Spark prediction agreement was checked for all three candidates. See [full model evidence](model-improvements.md).
- Both isolated benchmarks verified their full output row counts with production quality gates: 1M in 118.768 seconds, sampled container peak 3.233 GiB; 10M in 499.928 seconds, peak 4.318 GiB. [Scope and measured stages](benchmark-results.md) exclude CDC throughput, serving publication and retraining at these sizes. No distributed hardware scaling claim is made.
- KKBox adapter Spark fixture passed: future transaction/activity exclusion, official target preservation and expiry-plus-30-day maturity. Real files were unavailable without authorized Kaggle access; no real-data experiment is claimed. [Readiness details](kkbox-readiness.md).
- Prometheus rule/config validation passed, with ten real PSI series. Airflow reported no DAG import errors. After benchmark isolation, producer/stream/worker were restarted and the DAG unpaused. Scheduled run `scheduled__2026-12-12T16:45:00+00:00` completed successfully with the new drift stage and skipped unnecessary retraining. The next scheduled run began normally.
- Live integration passed after restoration: 3,453 published scores at verification time; CDC connector/task RUNNING; MLflow/Grafana healthy; Prometheus target up; deployed React/API reachable. Counts change as ingestion continues. Docker Compose validation and two project structure/syntax checks passed.

## Sidebar workspace build v3

The landing-page shell was replaced with a persistent sidebar application using React Router and separately loaded page bundles. `/` now renders portfolio KPIs, a risk distribution, priority accounts and publication status; the assistant moved to `/assistant`. Clients, analyses, sources, model evaluation and infrastructure each have their own route. The deployed build identifies itself at `/workspace-version.json`; HTML uses no-store caching.

Seven Playwright checks passed against the deployed version: new dashboard/shell; server pagination, full-dataset search and customer drawer; filters/sort/export; separate analytics/model/infrastructure routes; catalog and file preview; dedicated assistant; mobile navigation, refresh and browser Back. Seven API unit checks passed, including pagination offsets, safe search parameters and sort allowlists. A debounce bug that reset the first pagination click was found and fixed. Actual deployed desktop and mobile screenshots were inspected and saved as `artifacts/workspace-v3-overview.png`, `artifacts/workspace-v3-clients.png` and `artifacts/workspace-v3-mobile.png`.

## Navigation and page organization

The interface was reorganized into focused Assistant, Clients and Analyses pages, with secondary Data and Technical sections. Client details use drawers; filters, catalogs and technical statistics open on demand. Real page URLs support refresh and browser Back. Five Playwright checks passed for the new organization, including desktop/mobile layout, question/answer separation, contact filters/export/details, portfolio/history separation, technical model details, catalog search and local CSV preview. Screenshots were visually inspected.

## React/Vite frontend migration

- Production React/Vite and separate read-only Python API images built and deployed successfully at localhost:8501.
- Four Playwright tests passed in headless Microsoft Edge: desktop layout/live status/guided analysis; catalog/CSV preview/download; portfolio filters/cohorts/model evidence/service status; mobile/source controls/unsupported-question errors.
- Desktop (1600×1000) and mobile (390×844) screenshots were visually inspected. Mobile had no horizontal page overflow.
- Five API unit tests passed inside the API image: French intent routing, bound SQL parameters, finite probability bounds, capacity validation and spreadsheet-formula neutralization on export.
- The updated live integration test passed: 385 published predictions, populated read-only API, React page reachable, CDC RUNNING, MLflow/Grafana healthy and Prometheus exporter up. Counts continue changing with publications.
- Seven existing standard-library tests still passed. API tests were skipped on the host without psycopg2 and passed separately in their container. Docker Compose validation passed.

## Completed initial checks

- Python standard-library test suite: 7 tests passed (business rules, label maturity, deterministic generator, Python parsing, catalog and Grafana JSON).
- `docker compose config --quiet`: passed.
- Docker Desktop engine started successfully; reported memory allocation approximately 8 GB.

## Completed container checks

The initial Apache Spark image bundled an older Python runtime incompatible with MLflow 2.19. The application image was changed to Python 3.11 + Java 17 + PySpark 3.5.3. An MLflow/SQLAlchemy incompatibility found at startup was corrected by pinning SQLAlchemy 2.0.36.

- Image-level Spark count check passed with Delta and Kafka connector JARs resolved.
- Debezium connector and its source task both reported RUNNING; generated PostgreSQL events accumulated successfully.
- `tests/smoke_spark.py` passed against a real isolated Delta lake: six input records, two valid unique snapshots, three quarantined records, one duplicate reconciled, mature-label Gold logic and stable reprocessing.
- The original interface's empty-state rendering check passed before the React migration.
- Airflow database initialized; `airflow dags list-import-errors` reported no import errors.
- Prometheus and provisioned Grafana services started.

The Airflow pipeline reached model training, scoring and successful serving publication. Actual model evidence: logistic regression selected at threshold 0.25, held-out test ROC AUC 0.88851, PR AUC 0.62405, precision 0.52941 and recall 0.65181, over 2,480 synthetic test observations. Quality validated 12,133 snapshots with all 22 expectations passing.

The original live integration check passed with 133 live predictions, CDC RUNNING, MLflow/Grafana healthy, Prometheus exporter up and a populated dashboard. The current React integration results are recorded above. These are observed local results on synthetic data.

The native browser tool could not start due to a process initialization error. The React migration was instead tested in real headless Edge browser sessions with Playwright and visually inspected screenshots. At that initial stage, scale benchmarks and production controls were not validated; see the newer measured local benchmarks above. Production controls and multi-machine scaling remain unvalidated.

## Submission evidence still needed

Actual large-volume benchmark, screenshots, instructor subject approval, student names/contributions, final report pagination and exported presentation.

