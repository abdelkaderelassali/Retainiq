"""RGPD data-subject rights for the demo platform: access (art. 15) and erasure (art. 17).

    python3 -m app.gdpr access --customer-id L000000042
    python3 -m app.gdpr erase  --customer-id L000000042 [--vacuum] [--dry-run]

Erasure covers the PostgreSQL source and serving tables, every Delta layer (Bronze,
quarantine, Silver, Gold) and the historical CSV used by batch re-ingestion. With
--vacuum the superseded Delta files are physically removed (Delta DELETE alone keeps
them for time travel). Pause the Airflow DAG while erasing so no stage rewrites a table
from a stale read. The audit log stores only a salted hash of the identifier.
Out of scope, documented in docs/governance.md: Kafka segments expire after the 7-day
topic retention; MLflow model artifacts trained before the request are not retrained.
"""
import argparse
import csv
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import psycopg2
from pyspark.sql import functions as F

from app.config import DSN, LAKE

HISTORY_CSV = os.getenv("HISTORY_CSV", "/data/history.csv")
AUDIT_LOG = Path(f"{LAKE}/reports/gdpr_requests.jsonl")
# Delta tables and how to find the customer in each one (built lazily: needs a Spark session).
DELTA_TABLES = {
    "bronze/history": lambda: F.get_json_object("payload", "$.customer_id"),
    "bronze/cdc": lambda: F.get_json_object(F.get_json_object("payload", "$.after.payload"), "$.customer_id"),
    "quarantine/snapshots": lambda: F.col("customer_id"),
    "silver/snapshots": lambda: F.col("customer_id"),
    "gold/features": lambda: F.col("customer_id"),
    "gold/predictions": lambda: F.col("customer_id"),
}
# PostgreSQL tables in foreign-key-safe deletion order.
SQL_TABLES = [
    ("campaign_events", "customer_id = %s"),
    ("campaign_assignments", "customer_id = %s"),
    ("retention_tasks", "customer_id = %s"),
    ("predictions", "customer_id = %s"),
    ("customer_snapshots", "payload->>'customer_id' = %s"),
]
# Frozen decision records are append-only audit evidence; they are reported, not rewritten.
SQL_AUDIT_REFERENCES = [("decision_plans", "input_snapshot::text"), ("decision_runs", "result::text")]


def pseudonym(customer_id):
    salt = os.getenv("GDPR_AUDIT_SALT", "local-demo-salt")
    return hashlib.sha256(f"{salt}:{customer_id}".encode()).hexdigest()[:16]


def delta_tables(spark):
    from delta.tables import DeltaTable
    for name, column in DELTA_TABLES.items():
        path = f"{LAKE}/{name}"
        if DeltaTable.isDeltaTable(spark, path):
            yield name, path, column()


def sql_rows(cursor, table, where, customer_id):
    cursor.execute("SELECT to_regclass(%s)", (table,))
    if cursor.fetchone()[0] is None:
        return None
    cursor.execute(f"SELECT row_to_json(t)::text FROM {table} t WHERE {where}", (customer_id,))
    return [json.loads(row[0]) for row in cursor.fetchall()]


def csv_rows(customer_id):
    if not Path(HISTORY_CSV).exists():
        return []
    with open(HISTORY_CSV, newline="", encoding="utf-8") as handle:
        return [row for row in csv.DictReader(handle) if row["customer_id"] == customer_id]


def access(spark, customer_id):
    """Everything the platform holds about one customer, as a portable JSON document."""
    report = {"customer_id": customer_id, "generated_at": datetime.now(timezone.utc).isoformat(),
              "history_csv": csv_rows(customer_id), "postgres": {}, "lakehouse": {}}
    with psycopg2.connect(DSN) as connection, connection.cursor() as cursor:
        for table, where in SQL_TABLES:
            rows = sql_rows(cursor, table, where, customer_id)
            if rows is not None:
                report["postgres"][table] = rows
    for name, path, column in delta_tables(spark):
        frame = spark.read.format("delta").load(path).filter(column == customer_id)
        report["lakehouse"][name] = [json.loads(row) for row in frame.toJSON().collect()]
    return report


def erase(spark, customer_id, vacuum=False, dry_run=False):
    from delta.tables import DeltaTable
    summary = {"request": "erasure", "subject": pseudonym(customer_id), "dry_run": dry_run,
               "requested_at": datetime.now(timezone.utc).isoformat(), "deleted": {}, "retained_audit_references": {}}
    with psycopg2.connect(DSN) as connection, connection.cursor() as cursor:
        for table, where in SQL_TABLES:
            cursor.execute("SELECT to_regclass(%s)", (table,))
            if cursor.fetchone()[0] is None:
                continue
            if dry_run:
                cursor.execute(f"SELECT count(*) FROM {table} WHERE {where}", (customer_id,))
                summary["deleted"][f"postgres.{table}"] = cursor.fetchone()[0]
            else:
                cursor.execute(f"DELETE FROM {table} WHERE {where}", (customer_id,))
                summary["deleted"][f"postgres.{table}"] = cursor.rowcount
        for table, text in SQL_AUDIT_REFERENCES:
            cursor.execute("SELECT to_regclass(%s)", (table,))
            if cursor.fetchone()[0] is not None:
                cursor.execute(f"SELECT count(*) FROM {table} WHERE position(%s in {text}) > 0", (f'"{customer_id}"',))
                summary["retained_audit_references"][table] = cursor.fetchone()[0]
        if dry_run:
            connection.rollback()
    for name, path, column in delta_tables(spark):
        matches = spark.read.format("delta").load(path).filter(column == customer_id).count()
        summary["deleted"][f"delta.{name}"] = matches
        if matches and not dry_run:
            DeltaTable.forPath(spark, path).delete(column == customer_id)
    if Path(HISTORY_CSV).exists():
        with open(HISTORY_CSV, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            fields, rows = reader.fieldnames, list(reader)
        remaining = [row for row in rows if row["customer_id"] != customer_id]
        summary["deleted"]["history_csv"] = len(rows) - len(remaining)
        if not dry_run and len(remaining) != len(rows):
            temporary = Path(f"{HISTORY_CSV}.tmp")
            with open(temporary, "w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(remaining)
            temporary.replace(HISTORY_CSV)
    if vacuum and not dry_run:
        # Physically remove superseded files; time travel to pre-erasure versions is lost.
        spark.conf.set("spark.databricks.delta.retentionDurationCheck.enabled", "false")
        for name, path, _ in delta_tables(spark):
            DeltaTable.forPath(spark, path).vacuum(0)
        summary["vacuumed"] = True
    summary["completed_at"] = datetime.now(timezone.utc).isoformat()
    if not dry_run:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(AUDIT_LOG, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(summary) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("right", choices=["access", "erase"])
    parser.add_argument("--customer-id", required=True)
    parser.add_argument("--vacuum", action="store_true", help="physically delete superseded Delta files")
    parser.add_argument("--dry-run", action="store_true", help="count matching rows without deleting")
    parser.add_argument("--output", help="write the access report to this JSON file")
    args = parser.parse_args()
    from app.spark import session
    spark = session(f"gdpr-{args.right}")
    try:
        if args.right == "access":
            result = access(spark, args.customer_id)
            text = json.dumps(result, indent=2, default=str, ensure_ascii=False)
            if args.output:
                Path(args.output).write_text(text, encoding="utf-8")
                print(f"Access report written to {args.output}")
            else:
                print(text)
        else:
            print(json.dumps(erase(spark, args.customer_id, args.vacuum, args.dry_run), indent=2))
    finally:
        spark.stop()
