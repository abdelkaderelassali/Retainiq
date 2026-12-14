import json
import time
from pathlib import Path
import psycopg2
from prometheus_client import Gauge, start_http_server
from app.config import DSN, LAKE

SOURCE = Gauge("retention_source_events", "Total PostgreSQL subscription snapshots")
SOURCE_AGE = Gauge("retention_source_age_seconds", "Seconds since the latest CDC source event")
SCORED = Gauge("retention_scored_customers", "Published unlabeled snapshots")
REJECTED = Gauge("retention_rejected_records", "Rejected records in the latest quality run")
AGE = Gauge("retention_pipeline_age_seconds", "Seconds since last successful publish")
HEALTH = Gauge("retention_exporter_database_up", "Whether the metrics query succeeded")
PSI = Gauge("retention_drift_psi", "Population stability index against the model training reference", ["feature"])
DRIFT_COUNT = Gauge("retention_drift_sample_count", "Number of live observations used for drift")
RETRAIN = Gauge("retention_drift_retrain_recommended", "Drift policy requests retraining with new mature labels")
DRIFT_THRESHOLD = Gauge("retention_drift_threshold", "Configured PSI intervention threshold")
LAMBDA = Gauge("retention_lambda_rows", "Lambda reconciliation: rows per path and medallion stage", ["path", "stage"])


def export_reconciliation():
    target = Path(f"{LAKE}/reports/lambda_reconciliation.json")
    if not target.exists():
        return
    try:
        rows = json.loads(target.read_text())
    except (OSError, ValueError):
        return
    for row in rows:
        for stage in ["bronze_rows", "quarantined_rows", "deduplicated_rows", "gold_rows", "labelled_rows"]:
            LAMBDA.labels(row["lambda_path"], stage.removesuffix("_rows")).set(row.get(stage) or 0)


if __name__ == "__main__":
    start_http_server(9100)
    while True:
        export_reconciliation()
        try:
            with psycopg2.connect(DSN) as conn, conn.cursor() as cursor:
                cursor.execute("SELECT count(*), EXTRACT(EPOCH FROM now()-max(created_at)) FROM customer_snapshots")
                count, age = cursor.fetchone()
                SOURCE.set(count)
                SOURCE_AGE.set(float(age or 0))
                cursor.execute("SELECT count(*) FROM predictions")
                SCORED.set(cursor.fetchone()[0])
                cursor.execute("SELECT rejected_count, EXTRACT(EPOCH FROM now()-completed_at) FROM pipeline_runs ORDER BY completed_at DESC LIMIT 1")
                row = cursor.fetchone()
                if row:
                    REJECTED.set(row[0])
                    AGE.set(float(row[1]))
                else:
                    AGE.set(float("nan"))
                cursor.execute("SELECT metrics FROM drift_reports ORDER BY created_at DESC LIMIT 1")
                drift = cursor.fetchone()
                if drift:
                    report = drift[0]
                    for metric in report.get("metrics", []):
                        PSI.labels(metric["feature"]).set(metric["psi"])
                    DRIFT_COUNT.set(report.get("sample_count", 0))
                    RETRAIN.set(int(report.get("retrain_recommended", False)))
                    DRIFT_THRESHOLD.set(report.get("threshold", .2))
                HEALTH.set(1)
        except psycopg2.Error:
            HEALTH.set(0)
        time.sleep(5)

