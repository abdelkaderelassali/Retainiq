"""Incremental serving every 5 minutes; model training daily on mature history."""
import json
import urllib.request
from datetime import datetime, timedelta
from airflow import DAG
from airflow.operators.python import PythonOperator, ShortCircuitOperator


def call_stage(stage):
    req = urllib.request.Request(f"http://spark-worker:8090/{stage}", data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=3700) as response:
        result = json.loads(response.read())
    print(result["output"])
    if result["returncode"]:
        raise RuntimeError(f"Stage {stage} failed")


def should_train(**context):
    # First scheduled run, manual runs and midnight run train a versioned candidate.
    if context["dag_run"].external_trigger or context["prev_data_interval_start_success"] is None or context["logical_date"].hour == 0 and context["logical_date"].minute < 5:
        return True
    with urllib.request.urlopen("http://spark-worker:8090/training-status", timeout=15) as response:
        return bool(json.loads(response.read()).get("retrain_recommended"))


with DAG("subscription_retention", start_date=datetime(2025, 1, 1), schedule="*/5 * * * *", catchup=False,
         max_active_runs=1, default_args={"retries": 2, "retry_delay": timedelta(minutes=1)},
         tags=["churn", "lambda", "delta"]) as dag:
    generate = PythonOperator(task_id="generate_history", python_callable=call_stage, op_args=["generate"])
    ingest = PythonOperator(task_id="ingest_history", python_callable=call_stage, op_args=["ingest"])
    quality = PythonOperator(task_id="silver_quality", python_callable=call_stage, op_args=["quality"])
    gold = PythonOperator(task_id="gold_cube_features", python_callable=call_stage, op_args=["gold"])
    drift = PythonOperator(task_id="monitor_feature_score_drift", python_callable=call_stage, op_args=["drift"])
    gate = ShortCircuitOperator(task_id="training_due", python_callable=should_train, ignore_downstream_trigger_rules=False)
    train = PythonOperator(task_id="train_evaluate_track", python_callable=call_stage, op_args=["train"])
    score = PythonOperator(task_id="score_customers", python_callable=call_stage, op_args=["score"], trigger_rule="none_failed")
    publish = PythonOperator(task_id="publish_dashboard", python_callable=call_stage, op_args=["publish"])
    generate >> ingest >> quality >> gold >> drift >> gate >> train >> score >> publish
    drift >> score

