import json
import time
import urllib.error
import urllib.request
import os

config = {
    "connector.class": "io.debezium.connector.postgresql.PostgresConnector",
    "database.hostname": "postgres", "database.port": "5432",
    "database.user": "churn", "database.password": os.environ["POSTGRES_PASSWORD"],
    "database.dbname": "churn", "topic.prefix": "subscriptions",
    "plugin.name": "pgoutput", "slot.name": "subscription_slot",
    "publication.autocreate.mode": "filtered", "table.include.list": "public.customer_snapshots",
    "snapshot.mode": "initial", "tombstones.on.delete": "false",
    "key.converter": "org.apache.kafka.connect.json.JsonConverter",
    "key.converter.schemas.enable": "false",
    "value.converter": "org.apache.kafka.connect.json.JsonConverter",
    "value.converter.schemas.enable": "false",
}
url = "http://connect:8083/connectors/subscription-cdc/config"
for attempt in range(60):
    try:
        req = urllib.request.Request(url, json.dumps(config).encode(), {"Content-Type": "application/json"}, method="PUT")
        with urllib.request.urlopen(req, timeout=10) as response:
            print("CDC connector registered", response.status)
        break
    except (urllib.error.URLError, TimeoutError):
        time.sleep(5)
else:
    raise SystemExit("Kafka Connect did not become ready")

