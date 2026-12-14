"""Run inside the app image: python3 tests/smoke_spark.py.

Checks real Delta writes, GX validation, quarantine, deduplication and Gold maturity.
Uses an isolated temporary lake, never the application's persistent lake.
"""
import json
import os
import random
import tempfile
from datetime import date, timedelta

os.environ["LAKE_PATH"] = tempfile.mkdtemp(prefix="retention-smoke-")
from app.config import LAKE
from app.generate import make_snapshot
from app.spark import session
from app.quality import run
from app.pipeline import gold
from pyspark.sql import functions as F

spark = session("integration-smoke")
try:
    history = make_snapshot(random.Random(3), 1, date.today() - timedelta(days=100))
    live = make_snapshot(random.Random(4), 2, date.today(), historical=False)
    missing = {**live, "snapshot_id": "bad-missing", "customer_id": None}
    negative = {**live, "snapshot_id": "bad-fee", "monthly_fee": -1}
    malformed = {**live, "snapshot_id": "bad-label", "churn_30d": "oops"}
    raw = spark.createDataFrame([(json.dumps(row), "smoke") for row in [history, history, live, missing, negative, malformed]], ["payload", "source"])
    raw = raw.withColumn("ingested_at", F.current_timestamp())
    raw.write.format("delta").save(f"{LAKE}/bronze/history")
    report = run(spark)
    assert report["input_count"] == 6, report
    assert report["valid_count"] == 2, report
    assert report["rejected_count"] == 3, report
    gold(spark)
    features = spark.read.format("delta").load(f"{LAKE}/gold/features")
    assert features.filter("label_mature").count() == 1
    assert features.filter("churn_30d IS NULL").count() == 1
    cube = spark.read.format("delta").load(f"{LAKE}/gold/cube")
    assert cube.agg(F.sum("customers")).first()[0] == 2
    # Reprocessing is stable, including duplicate count reconciliation.
    assert run(spark)["valid_count"] == 2
    print("PASS: Delta + Great Expectations + quarantine + deduplication + Gold maturity + reprocessing")
finally:
    spark.stop()

