# Live demonstration — approximately 10 minutes

1. Show the architecture and explain the 30-day target, preceding 30-day features, and Lambda choice. Clearly label the dataset synthetic.
2. Show `docker compose ps -a`. Open the Debezium status URL and confirm connector and task states are RUNNING.
3. Show PostgreSQL source event count increasing. In Grafana, confirm the source counter and source freshness update.
4. Show the successful Airflow DAG. Explain batch ingestion and the independent continuously running Kafka-to-Bronze stream. Trace quality → Gold → train → score → publish.
5. Open the quality report with `docker compose exec spark-worker cat /lake/reports/quality.json`. Explain quarantine, null/range checks, duplicate handling, and immutable snapshot conflicts.
6. Open MLflow. Compare the two actual candidate validation runs; show the winner's held-out test metrics and logged Spark model artifact. Explain why future labels cannot enter features and why embargoed dates are excluded.
7. Open the business dashboard, filter plan/region, inspect risk distribution and the retention queue, adjust contact capacity, and export the queue for review. Explain the scenario assumptions.
8. Show historical analytics and the searchable metadata catalog. Identify the Silver owner, source lineage, and retention policy targets.
9. Wait for another publication cycle; confirm source and published score counts have advanced. Processing may take longer than the schedule interval on a small laptop.
10. Close with measured results and limits: local Spark mode, synthetic behavior, no causal retention claim, no production privacy certification, and future incremental processing.

## Optional invalid-data demonstration

In a disposable demo, insert a synthetic source row whose JSON payload has a missing `customer_id` and a unique `snapshot_id`. Let CDC commit it to Bronze, then rerun the quality/Gold/scoring/publication stages (or trigger the DAG). Show the quarantine count increases and that the invalid snapshot never appears in serving predictions. Do not alter existing immutable snapshots. Use the valid-record template from `app.generate.make_snapshot`; otherwise the whole row is malformed and only tests generic rejection.

## Evidence to capture

- Connector/task RUNNING response and Bronze streaming commit logs.
- Airflow graph with successful tasks and timestamps.
- Great Expectations report, quality counts, sample quarantined record.
- Candidate validation comparison, actual selected threshold, test metrics and confusion counts.
- Dashboard queue and historical cube; Grafana source and publication freshness.
- A volume/time benchmark with hardware, row count, input size, stage duration and peak memory.

