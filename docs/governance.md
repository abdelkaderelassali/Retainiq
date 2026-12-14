# Governance and operational boundaries

## Implemented controls

- All generated customer identifiers and behaviors are fictitious. No contact details are collected.
- Host-facing interfaces bind to 127.0.0.1. PostgreSQL, Kafka, the job worker, and Prometheus are on the Compose service network without published ports.
- The API uses a dedicated role with serving SELECT and restricted campaign INSERT/UPDATE privileges; metrics use a dedicated SELECT-only role; the source/pipeline demo uses the bootstrap account.
- The React/Vite client reaches PostgreSQL through a Python API with serving reads and restricted campaign writes; database credentials are absent from the browser bundle. Queries use bound parameters and declared analyses. CSV previews remain local to the browser, and no external AI receives prompts or data.
- The worker accepts only an allowlist of named stages, executes argument arrays without a shell, and serializes jobs. Airflow does not receive the host Docker socket.
- Versioned metadata describes dataset owners, grain, schemas, classifications, policy retention, and lineage. The dashboard provides catalog search.
- Source provenance, ingestion timestamps, quarantine, validation reports, model IDs, evaluation metadata, and publication records support traceability.

## Policy targets versus enforcement

Catalog retention periods are documented targets, not automated deletion jobs. Kafka log retention is configured for seven days. Persistent Delta versions, source data, serving tables, model artifacts, backups, exports and logs must all be included in a real retention/erasure workflow. No production compliance certification is claimed.

For a real deployment, replace shared demo secrets, use individual authentication/authorization and TLS, separate service accounts and databases, add centralized access auditing, enforce least privilege for ingestion and training, manage secrets outside Compose, and control exports. The dashboard and MLflow are unauthenticated local interfaces.

## Real-data readiness work

Before collecting real data, the organization must establish its own lawful processing purpose and basis, information notices, minimization and retention rules, rights-handling process, access responsibilities, and assessment of profiling risks. This is an engineering readiness list, not legal advice or a legal determination. Have the responsible privacy/legal team evaluate the actual deployment.

An erasure workflow must address PostgreSQL source and serving data, Kafka expiry, Bronze/Silver/Gold rows and historical Delta files, feature caches, CSV exports, logs, MLflow artifacts and backup restoration. A model influence/retraining assessment is also required. Delta DELETE alone does not physically erase historical files. This demo provides no erasure endpoint and does not claim these processes are implemented.

## Human decision support

High risk does not establish the reason for cancellation. Suggested actions use observable rules. Contact prioritization uses assumed economics. Do not infer that an intervention works without a randomized campaign or another defensible causal evaluation. No emails, messages, discounts, cancellations or other customer-facing actions are sent by this project.


## Campaign audit and explanations

Pilot assignments preserve the original randomized arm, baseline snapshot, probability and model version. Contacting a control account is rejected. UUID event identifiers prevent duplicate recording; outcome/contact events are append-only through the API role, which has no DELETE permission. These are local application controls, not tamper-proof audit storage. Follow-up maturity is 30 days. There are no treatment-effect estimates or deployed uplift model yet. SHAP values explain this model prediction under independent feature masking; they do not establish causes or the benefit of contacting someone.

## Simulated campaign demonstrations

Demo assignments carry a persistent `simulated` flag; their enrollment/contact/outcome audit payloads also carry it. The campaign page and client drawer label them explicitly. Simulated rows are excluded from mature follow-up denominators, even if their dates later become old enough. They are never training labels and cannot establish treatment effects. An intentionally invalid, identifiable negative-fee source row demonstrates rejection through the actual CDC path; it remains in quarantine and is excluded from Silver, Gold features and predictions.

## Decision Center and event inbox

The Decision Center fits a separate multi-arm uplift estimator to a generated randomized trial. Its treatment effects and immediate J+30 campaign outcomes are entirely simulated; they are not real subscriber evidence. Manual pilot outcomes and decision-run outcomes are not used for model fitting. Plans freeze source features, predictions, model versions and economic assumptions. Append-only plan/run storage uses the restricted API role, with advisory transaction locks for idempotency and no cross-experiment client reuse. All old pilot assignments, including simulated controls, are excluded.

The event consumer has a separate SQL role limited to SELECT/INSERT on retention tasks. It validates event profiles against the shared Silver numeric domain, computes a calibrated event risk, stores a task and commits the Kafka offset afterward. Its unique event key prevents replay duplicates. The API may only update task status/completion columns; it cannot alter task scores, timestamps or source features. Team task completion records a review action, not delivery of a discount or contact. The task score is event-specific and separate from the five-minute serving snapshot. All current source events and tasks are synthetic; no production delivery SLA, consumer paging policy, real outcome integration or real uplift validity is claimed.

## RGPD data-subject rights tool (`app/gdpr.py`)

The right of access (art. 15) and the right to erasure (art. 17) are implemented as a command-line tool run in the Spark tools container:

```powershell
docker compose run --rm runner python3 -m app.gdpr access --customer-id L000000001 --output /lake/reports/access-L000000001.json
docker compose run --rm runner python3 -m app.gdpr erase --customer-id L000000001 --dry-run
docker compose run --rm runner python3 -m app.gdpr erase --customer-id L000000001 --vacuum
```

- **Access** returns, as one portable JSON document, every row held on the customer: historical CSV, PostgreSQL source/serving/campaign/task tables, and every Delta layer (Bronze history and CDC, quarantine, Silver, Gold features and predictions).
- **Erasure** deletes the same rows (PostgreSQL in foreign-key order, Delta `DELETE` per layer, and the historical CSV so batch re-ingestion cannot reinsert them). `--vacuum` then physically removes superseded Delta files; without it, older Delta versions still contain the data. `--dry-run` only counts.
- The resulting Debezium delete event and Kafka tombstone are ignored by the Silver quality stage, so an erasure does not create quarantine rows.
- Each completed request is appended to `/lake/reports/gdpr_requests.jsonl` with a salted hash of the identifier (`GDPR_AUDIT_SALT`), never the raw ID.
- Not covered, by design and stated: Kafka segments keep the original event until the 7-day topic retention expires; frozen decision plans that reference the customer are reported as `retained_audit_references` for manual review rather than rewritten; models already trained are not retrained automatically. Pause the Airflow DAG during an erasure so no stage rewrites a table from a stale read.

Verified on 12 December 2026 against the live stack: the access export found customer `L000000001` in PostgreSQL (source + predictions) and in Bronze CDC, Silver, Gold features and Gold predictions; the dry run reported the same rows plus one retained decision-plan reference.
