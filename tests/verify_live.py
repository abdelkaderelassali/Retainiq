"""Verify the running Compose system from the tools runner container."""
import json
import time
import urllib.request
from pathlib import Path
import psycopg2
from app.config import DSN, LAKE


def fetch(url):
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.loads(response.read())


deadline = time.monotonic() + 120
while True:
    with psycopg2.connect(DSN) as connection, connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM predictions")
        scored = cursor.fetchone()[0]
        cursor.execute("SELECT metrics FROM model_metrics ORDER BY created_at DESC LIMIT 1")
        result = cursor.fetchone()
    if scored and result:
        break
    if time.monotonic() >= deadline:
        raise RuntimeError("No published predictions/model evidence within 120 seconds")
    time.sleep(5)

connector = fetch("http://connect:8083/connectors/subscription-cdc/status")
assert connector["connector"]["state"] == "RUNNING", connector
assert connector["tasks"] and all(task["state"] == "RUNNING" for task in connector["tasks"])
with urllib.request.urlopen("http://mlflow:5000/health", timeout=15) as response:
    assert response.status == 200
assert fetch("http://grafana:3000/api/health")["database"] == "ok"
prometheus = fetch("http://prometheus:9090/api/v1/query?query=up%7Bjob%3D%22retention%22%7D")
assert prometheus["data"]["result"][0]["value"][1] == "1", prometheus

api = fetch("http://api:8000/api/overview")
assert api["summary"]["customers"] > 0
assert api["model"] is not None
with urllib.request.urlopen("http://dashboard/", timeout=15) as response:
    assert '<div id="root"></div>' in response.read().decode()
model = result[0]
evidence = {"published_predictions": scored, "model": model["name"], "threshold": model["threshold"],
            "test_metrics": model["test"], "connector": "RUNNING", "mlflow": "healthy",
            "grafana": "healthy", "prometheus_target": "up", "react_dashboard": "reachable",
            "api_customers": api["summary"]["customers"]}
Path(f"{LAKE}/reports/live-verification.json").write_text(json.dumps(evidence, indent=2))
print("PASS: published scores + actual model metrics + CDC + MLflow + Grafana + Prometheus + React + read-only API")
print(json.dumps(evidence, indent=2))

