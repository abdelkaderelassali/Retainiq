# RetainIQ — Subscription retention intelligence

Choose whom to contact, which retention action to take, and how to test it under a budget. The Decision Center combines 30-day churn prediction, synthetic multi-action uplift, budget optimization and campaign measurement. Built for the **Processus Décisionnel BigData** assignment supplied in the Word document.

The project is **budgeted retention decisions + simulated uplift experiments + live payment-event tasks**. Predictive risk helps decide whom to review. Campaign effectiveness requires subsequent experiments; the app does not claim that a suggested action prevents churn.

Latest measured evaluation (12 December 2026, realistic generator, 9.1 % monthly churn): three Spark candidates compared, sigmoid-calibrated logistic regression selected. Held-out ROC AUC 0.839, PR AUC 0.423 (prevalence 0.090); Brier 0.0658 against a 0.0818 constant baseline; precision in the top 10% is 40.7%, lift 4.53. Actual 1M/10M-row quality, Gold and inference benchmarks completed in 118.8/499.9 seconds. See [model evidence](docs/model-improvements.md), [benchmark scope and RAM](docs/benchmark-results.md), and [verification](docs/verification.md).

[Open the Decision Center](http://localhost:8501/decisions): set budget/capacity, compare action plans against risk/random baselines, run a labelled simulation and review live Kafka billing tasks. See [measured Decision Center evidence](docs/decision-center.md).

## Quick start

Prerequisites: Docker Desktop using Linux containers and Docker Compose. Allocate preferably **12–16 GB RAM**, 4 CPU cores, and approximately 30 GB free disk for images, build cache and data. An 8 GB engine can run a reduced demo; concurrent Spark, Kafka, and Airflow may exceed it. Initial downloads include Spark, Java dependencies, and Python libraries.

From PowerShell in this folder:

```powershell
Copy-Item .env.example .env
docker compose up -d --build
docker compose logs -f airflow-scheduler spark-worker
```

The one-shot `uplift-init` service prepares a versioned synthetic four-arm uplift model on first launch and retains it on subsequent starts. The unpaused Airflow DAG runs every five minutes. The first run creates history, ingests it, checks quality, builds Gold, compares three Spark models, scores live customers, and publishes serving tables. Training runs on first execution, manually triggered runs, and the midnight interval; other scheduled runs reuse the model unless PSI drift, new mature labels and the six-hour cooldown permit retraining.

| Interface | Address | Demo login |
|---|---|---|
| Business dashboard and catalog | http://localhost:8501 | Local demo, no login |
| Airflow | http://localhost:8080 | admin / `AIRFLOW_ADMIN_PASSWORD` in .env |
| MLflow | http://localhost:5000 | Local demo, no login |
| Grafana | http://localhost:3000 | admin / `GRAFANA_ADMIN_PASSWORD` in .env |

Optional local AI for the assistant: install [Ollama](https://ollama.com) on the host and run `ollama pull qwen2.5:7b` (4.7 GB). On a 6 GB GPU set `ASSISTANT_GPU_LAYERS=99` in `.env` so the model stays on the GPU; on a laptop, plug in the charger (on battery the GPU is power-limited and answers are several times slower). If port 5000 is already used, set `MLFLOW_PORT` in `.env`.
| Debezium connector status | http://localhost:8083/connectors/subscription-cdc/status | Local demo, no login |

Default passwords are in `.env.example`. These services bind to loopback. Do not expose the demo directly to the internet. Use URL-safe characters in the demo PostgreSQL password because it is interpolated into a database URL. PostgreSQL bootstrap credentials change only on a fresh database volume; changing `.env` alone does not rotate existing users.

### Reduced demo without Airflow

For an engine limited to 8 GB, train before starting the long-running Spark stream:

```powershell
docker compose up -d --build postgres kafka connect connector-init mlflow
docker compose run --rm history
docker compose run --rm batch
docker compose run --rm runner python3 -m app.pipeline all
docker compose up -d producer stream dashboard exporter prometheus grafana
# After the stream has committed its first Bronze batch:
docker compose logs --tail 30 stream
docker compose run --rm runner python3 -m app.pipeline quality
docker compose run --rm runner python3 -m app.pipeline gold
docker compose run --rm runner python3 -m app.pipeline score
docker compose run --rm runner python3 -m app.pipeline publish
```

The first training run can have no live predictions; the subsequent score/publish incorporates CDC records. This reduced path verifies the same stage code, but an assessed orchestration demonstration must also show the Airflow DAG.

## What is implemented

| Assignment requirement | Implementation |
|---|---|
| Streaming ingestion | PostgreSQL inserts → Debezium Kafka Connect → Kafka → Spark Structured Streaming |
| Batch + real time | Historical CSV and CDC events reconciled into unique Silver snapshots; `gold/lambda_reconciliation` proves per path that Bronze rows = quarantined + deduplicated + Gold rows, shown in Grafana |
| Medallion lakehouse | Delta Lake Bronze, Silver, Gold on a shared local volume |
| Data quality | Spark row checks, invalid-record quarantine, Great Expectations Silver gate, persisted validation report |
| Analytics cube | Spark SQL: serving cube by date × plan × region, plus `gold/cube_olap` with `GROUP BY CUBE(plan, region, lambda_path)` subtotals |
| MLlib | Logistic regression, random forest and GBT; temporal validation, independent calibration selection, Top-K evaluation and SHAP |
| MLOps | Airflow DAG, retries and serialized jobs; MLflow candidate tracking and model artifacts |
| Business restitution | React + Vite dashboard, guided French analyses, portfolio filters, retention queue and CSV export, backed by a Python API with serving reads and restricted campaign writes |
| Real-time monitoring | Prometheus scrape every 5 seconds, provisioned Grafana dashboard |
| Catalog | Searchable versioned metadata/lineage catalog inside the business dashboard |
| Security/governance | Loopback interfaces, private service network, restricted campaign API role and read-only monitoring role, synthetic identifiers, documented policies and production gaps |
| AI assistant | Local LLM (Ollama, `qwen2.5:7b`, runs on the host GPU) answers French questions through 5 read-only tools (`app/agent.py`); the rule parser pre-fetches the right data, every number in the answer is checked against tool results, and the rule-based assistant takes over if Ollama is unavailable |
| RGPD rights | `app/gdpr.py`: right of access (JSON export across PostgreSQL + every Delta layer) and right to erasure (DELETE + optional VACUUM, CSV rewrite, hashed audit log); see [governance](docs/governance.md) |

This is a local teaching platform. Spark uses `local[2]`: the transformations are Spark-based and can be scaled out, but this Compose setup does not demonstrate a multi-machine cluster. The default 12,000 rows are for a feasible demo, not evidence that distributed compute is necessary. The completed [1M/10M benchmark](docs/benchmark-results.md) measures production quality, Gold and inference stages in isolated lake paths; it excludes CDC throughput and full-size retraining.

## Architecture

```mermaid
flowchart LR
  H[Historical CSV] --> B1[Delta Bronze history]
  P[PostgreSQL subscription snapshots] --> D[Debezium / Kafka Connect]
  D --> K[Kafka]
  K --> SS[Spark Structured Streaming]
  SS --> B2[Delta Bronze CDC]
  B1 --> Q[Type checks / quarantine / Great Expectations]
  B2 --> Q
  Q --> S[Delta Silver unique snapshots]
  S --> G[Delta Gold features + analytical cube]
  G --> ML[Spark MLlib]
  ML --> MF[MLflow]
  ML --> PR[Gold predictions]
  PR --> DB[PostgreSQL serving tables]
  G --> DB
  DB --> API[Python HTTP API: serving reads / campaign writes]
  API --> UI[React + Vite business dashboard + catalog]
  DB --> E[Metrics exporter]
  E --> PM[Prometheus]
  PM --> GR[Grafana]
  AF[Airflow DAG] -. job requests .-> W[Serialized Spark worker]
  W -. orchestrates .-> Q
  W -. orchestrates .-> ML
```

**Lambda** fits historical labeled cohorts and new, unlabeled observations. Both ingestion paths share one Silver/Gold transformation implementation. Kafka-to-Bronze processes every 10 seconds; business publication is every five minutes plus processing time. Grafana monitoring refreshes every five seconds. These are different freshness targets; predictions are not updated on every event.

The source uses append-only immutable snapshots. Updates with conflicting snapshot IDs fail quality checks; source updates/deletes and real subscription lifecycle reconstruction require an explicit CDC state model. This demo does not claim complete handling of arbitrary mutable source tables.

## Data: synthetic but realistic

All data is generated (`app/generate.py`); there is no personal data. The generator models a Moroccan subscription service rather than drawing every column uniformly:

- **Price list:** Essential 49, Plus 79, Premium 119 MAD/month; 10 % / 15 % discount for 12- / 24-month contracts; one customer in five on a 20 % promotion.
- **Market mix:** plans 50/32/18 %; regions Casablanca 42 %, Rabat 24 %, Marrakech 19 %, Tangier 15 %; Premium customers sign annual contracts more often; 86 % of annual vs 58 % of monthly contracts auto-renew.
- **Behaviour:** tenure is right-skewed (median ≈ 13 months); one latent engagement level drives sessions (Poisson around a per-plan base), days since last login, usage trend and support tickets; payment failures are more frequent without auto-renewal.
- **Outcome:** 30-day cancellation follows the logistic rule in `app/domain.py`, about 9 % per month overall, with low-usage customers churning far more than heavy users.

The [KKBox adapter](docs/kkbox-readiness.md) is ready for a real churn dataset (~30 M rows) once the files are downloaded with an authorised Kaggle account.

## Prediction definition and evaluation

An observation contains only information known at its observation date: tenure, fee, sessions in the preceding 30 days, usage change, support contacts, payment failures, inactivity, contract duration, and auto-renewal. Target: **cancellation during the next 30 days**. Historical target labels become available 30 days after observation. Live snapshots have null targets and are scored without simulated future labels.

Training uses earlier dates; validation and test use later dates. A 30-day maturity embargo ensures all training labels are available before validation begins, and all validation labels before test begins. The generator assigns one snapshot per historical customer. For real data, verify cohort eligibility and repeated-customer effects separately.

Validation customers are hash-split into disjoint calibration-fit and model-decision subsets. Raw, sigmoid (Platt) and isotonic probabilities are compared by decision-subset Brier; the best eligible calibration is retained only if it improves raw Brier by at least 1%. Candidate selection uses decision-subset PR AUC; the operational threshold maximizes F1 on that same decision subset over a declared grid. The selected model is evaluated on the held-out test period, logging ROC AUC, PR AUC, precision, recall, F1, Brier score, ECE, reliability bins, precision/lift in the top 10%, and confusion counts. Constant-probability Brier and prevalence/PR reference values provide a baseline. Metrics are generated by actual runs; no scores are pre-filled.

The current system publishes the validation winner automatically for a classroom demo. Production promotion requires acceptance checks, approval, drift monitoring, calibration review, and a rollback procedure. It does not establish causal drivers or treatment effects.

## Retention ranking

```
scenario net value = churn probability × 0.20 × monthly fee × 0.70 × 6 − 10
```

The constants mean assumed retention success among would-be churners, gross margin, retained months, and contact cost. Monetary amounts are in MAD (the generator uses a Moroccan price list); the UI shows them as units (u.). Only positive-value accounts enter the suggested queue, within the chosen contact capacity. These assumptions must be replaced with measured campaign economics before business use. Signals are transparent account rules. Individual clients additionally have real SHAP contributions in calibrated probability space, with an explicit non-causal interpretation.

## Verification and operations

The frontend is a dark French-language application workspace with a persistent sidebar. Its default page is a live portfolio dashboard. Dedicated routes provide paginated customer search and sorting (`/clients`), analytical charts (`/analyses`), sources/files (`/donnees`), model evaluation (`/modele`), infrastructure health (`/systeme`), randomized campaign follow-up (`/campagnes`), budget/action planning, uplift and event tasks (`/decisions`) and an AI analyst (`/assistant`). The assistant uses a **local** model through Ollama on the host (no data leaves the machine, no generated SQL): the deterministic question parser (`understand` in `app/api.py`) picks the first read-only tool calls (portfolio summary, customer list, customer file with uplift actions, churn history, model performance), the model may call more, and the answer shows the tools consulted plus a check that every number appears in their results. Follow-up questions carry over the plan, city or customer ("cette offre", "le premier"). Without Ollama, or with `ASSISTANT_MODE=rules`, the same page answers with the rule-based analyses. CSV uploads are local previews only. The current workspace build is identified by `/workspace-version.json`.

For frontend development:

```powershell
docker compose up -d api
cd frontend
npm ci
npm run dev
```

Vite serves the development UI at `http://localhost:5173` and proxies `/api` to `http://localhost:8000`. The deployed Docker frontend continues to use `http://localhost:8501`. Run `npm run build` for a production bundle; `npx playwright test` runs real browser checks against the deployed site using installed Microsoft Edge. Fonts are bundled locally.

To rebuild only the interface and API:

```powershell
docker compose up -d --build --no-deps api dashboard
```

API unit tests run with `docker compose run --rm --no-deps -v "${PWD}/tests:/tests:ro" api python -m unittest discover -s /tests -p test_api.py -v` from the repository root.

```powershell
python -m unittest discover -s tests -v
docker compose config --quiet
docker compose ps -a
docker compose logs --tail 100 spark-worker stream connector-init
docker compose exec postgres psql -U churn -d churn -c "SELECT * FROM pipeline_runs ORDER BY completed_at DESC LIMIT 1;"
docker compose exec postgres psql -U churn -d churn -c "SELECT count(*) FROM predictions;"
```

Tests for the business rules and generator use only the Python standard library. Container checks are required to validate Spark/Delta, CDC, Airflow, model fitting, and UI integration. See [verification status](docs/verification.md) for observed results and limitations.

For repeatability, retain Kafka volumes and Spark checkpoints. Batch ingestion uses a content-hash Delta merge; Silver deduplicates immutable snapshot IDs; publication replaces serving data in one database transaction. Do not remove the stream checkpoint alone: doing so replays Kafka records into Bronze (Silver deduplication still protects serving counts). Kafka retention is seven days; Bronze stores the durable processing source while volumes are retained.

Stop services with `docker compose stop`; resume with `docker compose start`. `docker compose down` removes containers/network and retains named data volumes. Do not delete the named volumes unless you intend to erase the demo data and model history.

## Submission material

- [French subject proposal](docs/proposition-fr.md)
- [Technical report draft](docs/technical-report.md)
- [12-slide presentation source](docs/presentation.md)
- [Live demo script](docs/demo.md)
- [Contribution sheet](docs/contributions.md)
- [Governance and limitations](docs/governance.md)
- [Architecture figure](docs/figures/architecture.png) (regenerate with `python scripts/architecture_diagram.py`)

The assignment asks for instructor approval before development, a final 15–20-page report, a 10–15-slide presentation, and named contributions from three students. The proposal, report draft, and slide source help prepare those deliverables. Final pagination, exported presentation, actual run screenshots/results, student names, instructor approval, uniqueness versus other groups, still need completion before submission.


## Diagnostics and campaign pilot

Model tabs show three candidates, reliability curves and feature/score PSI. Grafana exposes the same PSI series; Airflow checks drift before its guarded training decision. The campaign pilot stores immutable randomized treatment/control assignment, contact records and outcomes independently of prediction refreshes. Control contact is blocked. It records operator actions without sending communications. No uplift model or treatment-effect estimate is claimed before mature controlled outcomes.

The [KKBox cohort adapter](docs/kkbox-readiness.md) passed a real Spark fixture, including future-data exclusion and label maturity. Authorized Kaggle files were unavailable locally, so no real KKBox training or performance is claimed.

The current live demo includes one intentionally invalid negative-fee record, traced through CDC and quarantined before Silver/Gold/scoring. `/systeme` shows its rejection proof. `/campagnes` includes 16 explicitly simulated assignments with contacts/outcomes, excluded from mature effectiveness evaluation. See [fix evidence](docs/demo-fixes.md).

The current Decision Center demo persists a 5,000-unit/100-contact plan, a separate 80/20 simulated experiment, and an actual CDC/Kafka-created billing task. All effect/outcome/economic results are synthetic. The payment consumer produces calibrated event scores and idempotent tasks independently of scheduled portfolio publication; one observed local event reached its task in 0.675 seconds. See [decision methodology, assumptions and checks](docs/decision-center.md).
