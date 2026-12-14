import json
from pathlib import Path
from functools import reduce
import great_expectations as gx
from great_expectations.dataset import SparkDFDataset
from delta.tables import DeltaTable
from pyspark.sql import functions as F, types as T
from app.config import LAKE, FEATURES
from app.contract import RANGES

STRING_FIELDS = ["snapshot_id", "customer_id", "observation_date", "plan", "region", "label_available_date"]
SCHEMA = T.StructType([T.StructField(c, T.StringType()) for c in STRING_FIELDS + FEATURES + ["churn_30d"]])


def run(spark):
    history = spark.read.format("delta").load(f"{LAKE}/bronze/history").select("payload", "source", "ingested_at")
    if DeltaTable.isDeltaTable(spark, f"{LAKE}/bronze/cdc"):
        cdc = spark.read.format("delta").load(f"{LAKE}/bronze/cdc")
        # Debezium emits JSONB as a JSON string inside the envelope.
        # Delete events and Kafka tombstones (e.g. after an RGPD erasure) are not snapshots.
        cdc = (cdc.filter(F.col("payload").isNotNull() & (F.coalesce(F.get_json_object("payload", "$.op"), F.lit("c")) != "d"))
               .select(F.get_json_object("payload", "$.after.payload").alias("payload"), "source", "ingested_at"))
        history = history.unionByName(cdc)
    raw = history.withColumn("record", F.from_json("payload", SCHEMA)).select("record.*", "payload", "source", "ingested_at")
    raw = raw.withColumn("_target_present", F.col("churn_30d").isNotNull() & (F.length(F.trim("churn_30d")) > 0))
    for field in FEATURES + ["churn_30d"]:
        raw = raw.withColumn(field, F.col(field).cast("double"))
    for field in ["observation_date", "label_available_date"]:
        raw = raw.withColumn(field, F.to_date(field))
    checks = [F.col(c).isNotNull() & (F.length(F.trim(F.col(c))) > 0) for c in ["snapshot_id", "customer_id", "plan", "region"]]
    checks += [F.col("observation_date").isNotNull(), F.col("observation_date") <= F.current_date()]
    checks += [F.col(c).isNotNull() & ~F.isnan(c) & F.col(c).between(lo, hi) for c, (lo, hi) in RANGES.items()]
    checks += [~F.col("_target_present") | F.col("churn_30d").isNotNull(), F.col("auto_renew").isin(0., 1.),
               F.col("churn_30d").isNull() | (F.col("churn_30d").isin(0., 1.) & F.col("label_available_date").isNotNull()
               & (F.col("label_available_date") == F.date_add("observation_date", 30)))]
    accepted = F.coalesce(reduce(lambda a, b: a & b, checks), F.lit(False))
    raw = raw.withColumn("quality_passed", accepted).cache()
    rejected = raw.filter(~F.col("quality_passed"))
    reasons = [F.when(~F.coalesce(F.col(c).between(lo,hi) & ~F.isnan(c),F.lit(False)),F.lit(f'{c} outside [{lo}, {hi}] or missing')) for c,(lo,hi) in RANGES.items()]
    rejected = rejected.withColumn('rejection_reason', F.concat_ws('; ',*reasons))
    rejected.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{LAKE}/quarantine/snapshots")
    valid = raw.filter("quality_passed").drop("payload", "quality_passed", "_target_present")
    # Snapshot IDs are immutable; conflicting records must not be silently chosen.
    conflicts = (valid.select("snapshot_id", F.to_json(F.struct(*[c for c in valid.columns if c not in ["source", "ingested_at"]])).alias("record"))
                 .groupBy("snapshot_id").agg(F.countDistinct("record").alias("versions")).filter("versions > 1").count())
    if conflicts:
        raise ValueError(f"{conflicts} snapshot IDs have conflicting contents; fix the source")
    valid = valid.dropDuplicates(["snapshot_id"]).cache()
    if not valid.take(1):
        raise ValueError("Quality gate: no valid snapshots")
    expectations = SparkDFDataset(valid)
    for field in ["snapshot_id", "customer_id", "observation_date"] + FEATURES:
        expectations.expect_column_values_to_not_be_null(field)
    expectations.expect_column_values_to_be_unique("snapshot_id")
    for field, (low, high) in RANGES.items():
        expectations.expect_column_values_to_be_between(field, min_value=low, max_value=high)
    result = expectations.validate(result_format="SUMMARY")
    report = {"great_expectations_version": gx.__version__, "input_count": raw.count(), "valid_count": valid.count(),
              "rejected_count": rejected.count(), "conflicting_snapshots": conflicts,
              "validation": result.to_json_dict(),
              "rejected_examples": [row.asDict() for row in rejected.orderBy('snapshot_id').select('snapshot_id','customer_id','monthly_fee','source','rejection_reason').limit(10).collect()]}
    Path(f"{LAKE}/reports").mkdir(parents=True, exist_ok=True)
    Path(f"{LAKE}/reports/quality.json").write_text(json.dumps(report, default=str, indent=2))
    if not result.success:
        raise ValueError("Great Expectations Silver gate failed; see quality.json")
    valid.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(f"{LAKE}/silver/snapshots")
    raw.unpersist()
    valid.unpersist()
    return report

