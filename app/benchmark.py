"""Isolated medallion + deployed inference benchmark, never publishing to the app DB."""
import argparse
import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
import psutil


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, required=True)
    parser.add_argument("--model", default="/lake/models/champion.json")
    args = parser.parse_args()
    if args.rows < 1:
        parser.error("rows must be positive")
    identity = f"{args.rows}-{uuid.uuid4().hex[:8]}"
    lake = f"/lake/benchmarks/{identity}"
    os.environ["LAKE_PATH"] = lake
    from pyspark.sql import functions as F
    from pyspark.ml import PipelineModel
    from app.spark import session
    from app import quality
    from app.pipeline import gold
    from app.model import probabilities
    from app.config import FEATURES
    model = json.loads(Path(args.model).read_text())
    folder = Path(lake); folder.mkdir(parents=True, exist_ok=True)
    result = {"status": "running", "rows": args.rows, "created_at": datetime.now(timezone.utc).isoformat(),
              "model_version": model["version"], "model": model["name"], "calibration": model.get("calibration", {}).get("method", "identity"),
              "scope": "Spark-generated JSON Bronze -> production Silver/GX -> Gold cube/features -> fixed deployed MLlib inference; no CDC, SQL serving writes or model retraining",
              "lake": lake, "stages": {}, "spark_master": "local[2]", "requested_driver_memory": "2g"}
    finished = threading.Event()
    peaks = {"process_rss_bytes": 0, "container_memory_bytes": 0}
    process = psutil.Process()
    def memory():
        while not finished.is_set():
            rss = 0
            for child in [process] + process.children(recursive=True):
                try: rss += child.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied): pass
            peaks["process_rss_bytes"] = max(peaks["process_rss_bytes"], rss)
            path = Path('/sys/fs/cgroup/memory.current')
            if path.exists():
                peaks["container_memory_bytes"] = max(peaks["container_memory_bytes"], int(path.read_text()))
            finished.wait(.25)
    sampler = threading.Thread(target=memory, daemon=True); sampler.start()
    started = time.perf_counter(); spark = None
    def save():
        result.update(peaks)
        (folder/'result.json').write_text(json.dumps(result, indent=2))
    def timed(name, operation):
        stage_start = time.perf_counter()
        value = operation()
        result['stages'][name] = round(time.perf_counter()-stage_start, 3)
        save(); print(f"BENCHMARK {identity} {name}: {result['stages'][name]} seconds", flush=True)
        return value
    try:
        spark = timed('spark_startup', lambda: session(f'benchmark-{identity}'))
        result['spark_version'] = spark.version
        result['java_max_heap_bytes'] = spark.sparkContext._jvm.java.lang.Runtime.getRuntime().maxMemory()
        def bronze():
            base = spark.range(args.rows, numPartitions=8)
            def hashed(seed, limit): return F.pmod(F.xxhash64('id', F.lit(seed)), F.lit(limit))
            data = base.select(
                F.concat(F.lit('bench-'),F.col('id')).alias('snapshot_id'),
                F.concat(F.lit('B'),F.col('id')).alias('customer_id'),
                F.current_date().cast('string').alias('observation_date'),
                F.element_at(F.array(*[F.lit(x) for x in ['Essential','Plus','Premium']]),(hashed(1,3)+1).cast('int')).alias('plan'),
                F.element_at(F.array(*[F.lit(x) for x in ['Casablanca','Rabat','Marrakech','Tangier']]),(hashed(2,4)+1).cast('int')).alias('region'),
                (hashed(3,60)+1).alias('tenure_months'),F.round(9+hashed(4,8001)/100,2).alias('monthly_fee'),
                hashed(5,101).alias('sessions_30d'),F.round(hashed(6,2001)/1000-1,3).alias('usage_change'),
                hashed(7,7).alias('support_tickets_30d'),hashed(8,3).alias('payment_failures_30d'),
                hashed(9,36).alias('days_since_login'),F.element_at(F.array(F.lit(1),F.lit(12),F.lit(24)),(hashed(10,3)+1).cast('int')).alias('contract_months'),
                hashed(11,2).alias('auto_renew'),F.lit(None).cast('double').alias('churn_30d'),
                F.lit(None).cast('string').alias('label_available_date'))
            (data.select(F.to_json(F.struct('*')).alias('payload')).withColumn('source',F.lit('benchmark'))
             .withColumn('ingested_at',F.current_timestamp()).write.format('delta').save(f'{lake}/bronze/history'))
        timed('bronze_generate_write', bronze)
        report = timed('silver_production_quality_gx', lambda: quality.run(spark))
        result['quality'] = {key:report[key] for key in ['input_count','valid_count','rejected_count']}
        if report['valid_count'] != args.rows or report['rejected_count']:
            raise ValueError('Benchmark quality counts disagree with generated data')
        timed('gold_features_cube', lambda: gold(spark))
        def inference():
            data = spark.read.format('delta').load(f'{lake}/gold/features')
            predicted = probabilities(PipelineModel.load(model['path']).transform(data),model.get('calibration'))
            (predicted.withColumn('retention_value',F.col('p')*.2*F.col('monthly_fee')*.7*6-10)
             .select('snapshot_id','customer_id','p','retention_value')
             .write.format('delta').save(f'{lake}/gold/predictions'))
        timed('deployed_model_score_write', inference)
        result['scored_rows'] = timed('verify_scored_count',lambda:spark.read.format('delta').load(f'{lake}/gold/predictions').count())
        if result['scored_rows'] != args.rows: raise ValueError('Incorrect scored row count')
        result['status'] = 'passed'
    except Exception as error:
        result.update(status='failed',error=f'{type(error).__name__}: {error}')
        raise
    finally:
        if spark is not None: spark.stop()
        finished.set();sampler.join(timeout=2)
        result['total_seconds'] = round(time.perf_counter()-started,3)
        result['stored_bytes'] = sum(file.stat().st_size for file in folder.rglob('*') if file.is_file())
        result['memory_measurement'] = '250ms sampling; RSS sums Python/JVM/worker processes; cgroup memory includes filesystem cache'
        save()
        print(json.dumps(result,indent=2),flush=True)


if __name__ == '__main__':
    main()

