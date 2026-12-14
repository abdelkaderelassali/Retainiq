"""Bronze retains source envelopes. Checkpoints isolate Kafka offsets from Gold work."""
import argparse
from pyspark.sql import functions as F
from app.config import LAKE
from app.spark import session
from delta.tables import DeltaTable


def main(mode):
    spark = session(f"bronze-{mode}")
    if mode == "batch":
        # Keep original strings; schema enforcement belongs at the Silver boundary.
        raw = spark.read.option("header", True).csv("/data/history.csv")
        bronze = (raw.select(F.to_json(F.struct("*")).alias("payload"))
                  .withColumn("source", F.lit("historical_csv"))
                  .withColumn("ingested_at", F.current_timestamp())
                  .withColumn("record_hash", F.sha2("payload", 256)).dropDuplicates(["record_hash"]))
        path = f"{LAKE}/bronze/history"
        if DeltaTable.isDeltaTable(spark, path):
            (DeltaTable.forPath(spark, path).alias("target").merge(bronze.alias("source"), "target.record_hash = source.record_hash")
             .whenNotMatchedInsertAll().execute())
        else:
            bronze.write.format("delta").mode("append").save(path)
        spark.stop()
        return
    raw = (spark.readStream.format("kafka").option("kafka.bootstrap.servers", "kafka:9092")
           .option("subscribe", "subscriptions.public.customer_snapshots")
           .option("startingOffsets", "earliest").option("failOnDataLoss", "true").load())
    bronze = raw.select(F.col("value").cast("string").alias("payload"), "topic", "partition", "offset", "timestamp")
    query = (bronze.withColumn("source", F.lit("postgres_cdc"))
             .withColumn("ingested_at", F.current_timestamp())
             .writeStream.format("delta").outputMode("append")
             .option("checkpointLocation", f"{LAKE}/checkpoints/bronze_cdc")
             .trigger(processingTime="10 seconds").start(f"{LAKE}/bronze/cdc"))
    query.awaitTermination()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["batch", "stream"])
    main(parser.parse_args().mode)

