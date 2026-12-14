import argparse
import json
import uuid
from pathlib import Path
import psycopg2
from psycopg2.extras import execute_values
from delta.tables import DeltaTable
from app.config import DSN, LAKE
from app.spark import session
from app import quality, model
from app import drift


PATH_SQL = "CASE source WHEN 'historical_csv' THEN 'batch' WHEN 'postgres_cdc' THEN 'speed' ELSE source END"


def gold(spark):
    """Gold layer written with Spark SQL: ML features, serving cube, OLAP cube and Lambda reconciliation."""
    spark.read.format("delta").load(f"{LAKE}/silver/snapshots").createOrReplaceTempView("silver_snapshots")
    data = spark.sql("""
        SELECT *, (label_available_date <= current_date() AND date_add(observation_date, 30) <= current_date()) AS label_mature
        FROM silver_snapshots""")
    data.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{LAKE}/gold/features")
    spark.read.format("delta").load(f"{LAKE}/gold/features").createOrReplaceTempView("gold_features")
    # Serving cube consumed by the dashboard (one row per date x plan x region).
    spark.sql("""
        SELECT observation_date, plan, region, count(*) AS customers, avg(monthly_fee) AS average_fee,
               avg(CASE WHEN label_mature THEN churn_30d END) AS observed_churn_rate
        FROM gold_features GROUP BY observation_date, plan, region
    """).write.format("delta").mode("overwrite").save(f"{LAKE}/gold/cube")
    # Analytical OLAP cube: every subtotal of plan x region x Lambda path (GROUP BY CUBE).
    spark.sql(f"""
        SELECT CASE WHEN grouping(plan) = 1 THEN 'ALL' ELSE plan END AS plan,
               CASE WHEN grouping(region) = 1 THEN 'ALL' ELSE region END AS region,
               CASE WHEN grouping({PATH_SQL}) = 1 THEN 'ALL' ELSE {PATH_SQL} END AS lambda_path,
               grouping_id() AS grouping_level,
               count(*) AS customers, count(churn_30d) AS labelled_customers,
               round(avg(monthly_fee), 4) AS average_fee, round(sum(monthly_fee), 2) AS monthly_revenue,
               avg(CASE WHEN label_mature THEN churn_30d END) AS observed_churn_rate
        FROM gold_features GROUP BY CUBE(plan, region, {PATH_SQL})
    """).write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{LAKE}/gold/cube_olap")
    reconcile(spark)


def reconcile(spark):
    """Lambda reconciliation: account for every Bronze record of each path down to Gold."""
    spark.read.format("delta").load(f"{LAKE}/bronze/history").createOrReplaceTempView("bronze_history")
    bronze_sql = "SELECT 'batch' AS lambda_path, count(*) AS bronze_rows FROM bronze_history"
    if DeltaTable.isDeltaTable(spark, f"{LAKE}/bronze/cdc"):
        spark.read.format("delta").load(f"{LAKE}/bronze/cdc").createOrReplaceTempView("bronze_cdc")
        bronze_sql += (" UNION ALL SELECT 'speed', count(*) FROM bronze_cdc"
                       " WHERE payload IS NOT NULL AND coalesce(get_json_object(payload, '$.op'), 'c') <> 'd'")
    spark.sql(bronze_sql).createOrReplaceTempView("bronze_counts")
    quarantine = f"{LAKE}/quarantine/snapshots"
    if DeltaTable.isDeltaTable(spark, quarantine):
        spark.read.format("delta").load(quarantine).createOrReplaceTempView("quarantine")
    else:
        spark.sql("SELECT CAST(NULL AS STRING) AS source WHERE false").createOrReplaceTempView("quarantine")
    table = spark.sql(f"""
        WITH gold AS (
            SELECT {PATH_SQL} AS lambda_path, count(*) AS gold_rows, count(churn_30d) AS labelled_rows,
                   count(DISTINCT customer_id) AS customers, min(observation_date) AS first_observation,
                   max(observation_date) AS last_observation, max(ingested_at) AS last_ingested_at
            FROM gold_features GROUP BY 1),
        rejected AS (SELECT {PATH_SQL} AS lambda_path, count(*) AS quarantined_rows FROM quarantine GROUP BY 1)
        SELECT b.lambda_path, b.bronze_rows, coalesce(r.quarantined_rows, 0) AS quarantined_rows,
               coalesce(g.gold_rows, 0) AS gold_rows,
               b.bronze_rows - coalesce(r.quarantined_rows, 0) - coalesce(g.gold_rows, 0) AS deduplicated_rows,
               coalesce(g.labelled_rows, 0) AS labelled_rows, coalesce(g.customers, 0) AS customers,
               g.first_observation, g.last_observation, g.last_ingested_at, current_timestamp() AS reconciled_at
        FROM bronze_counts b LEFT JOIN gold g USING (lambda_path) LEFT JOIN rejected r USING (lambda_path)
        ORDER BY b.lambda_path""")
    table.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{LAKE}/gold/lambda_reconciliation")
    rows = [row.asDict() for row in spark.read.format("delta").load(f"{LAKE}/gold/lambda_reconciliation").collect()]
    Path(f"{LAKE}/reports").mkdir(parents=True, exist_ok=True)
    Path(f"{LAKE}/reports/lambda_reconciliation.json").write_text(json.dumps(rows, default=str, indent=2))
    print(json.dumps(rows, default=str, indent=2))
    return rows


def insert_frame(cursor, table, frame, columns):
    batch = []
    for row in frame.select(columns).toLocalIterator():
        batch.append(tuple(row))
        if len(batch) >= 1000:
            execute_values(cursor, f"INSERT INTO {table} ({','.join(columns)}) VALUES %s", batch)
            batch.clear()
    if batch:
        execute_values(cursor, f"INSERT INTO {table} ({','.join(columns)}) VALUES %s", batch)


def publish(spark):
    quality_report = json.loads(Path(f"{LAKE}/reports/quality.json").read_text())
    metadata = json.loads(Path(f"{LAKE}/models/champion.json").read_text())
    predictions = spark.read.format("delta").load(f"{LAKE}/gold/predictions")
    cube = spark.read.format("delta").load(f"{LAKE}/gold/cube")
    # DELETE + inserts are one transaction, so readers see the old or new serving snapshot.
    with psycopg2.connect(DSN) as connection:
        with connection.cursor() as cursor:
            cursor.execute("DELETE FROM predictions")
            insert_frame(cursor, "predictions", predictions, predictions.columns)
            cursor.execute("DELETE FROM churn_cube")
            insert_frame(cursor, "churn_cube", cube, cube.columns)
            cursor.execute("INSERT INTO model_metrics(run_id, metrics) VALUES (%s, %s::jsonb) ON CONFLICT (run_id) DO UPDATE SET metrics=EXCLUDED.metrics", (metadata["run_id"], json.dumps(metadata)))
            cursor.execute("INSERT INTO pipeline_runs(run_id,input_count,valid_count,rejected_count,metrics) VALUES (%s,%s,%s,%s,%s::jsonb)",
                           (uuid.uuid4().hex, quality_report["input_count"], quality_report["valid_count"], quality_report["rejected_count"], json.dumps({**metadata["test"],"rejected_examples":quality_report.get('rejected_examples',[])})))
            drift_path = Path(f"{LAKE}/reports/drift.json")
            if drift_path.exists():
                report = json.loads(drift_path.read_text())
                cursor.execute("INSERT INTO drift_reports(run_id,model_version,metrics) VALUES (%s,%s,%s::jsonb)",
                               (uuid.uuid4().hex, report.get("model_version"), json.dumps(report)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["quality", "gold", "drift", "train", "score", "publish", "all"])
    args = parser.parse_args()
    spark = session(f"retention-{args.stage}")
    stages = {"quality": quality.run, "gold": gold, "drift": drift.run, "train": model.train, "score": model.score, "publish": publish}
    try:
        if args.stage == "all":
            for stage in stages.values():
                stage(spark)
        else:
            stages[args.stage](spark)
    finally:
        spark.stop()

