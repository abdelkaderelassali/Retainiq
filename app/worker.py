"""Single serialized Spark job worker; avoids mounting the Docker socket in Airflow."""
import json
import subprocess
import threading
from pathlib import Path
from app.config import LAKE
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOCK = threading.Lock()
STAGES = {"generate": ["python3", "-m", "app.generate"],
          "ingest": ["python3", "-m", "app.ingest", "batch"],
          **{stage: ["python3", "-m", "app.pipeline", stage] for stage in ["quality", "gold", "drift", "train", "score", "publish"]}}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/training-status":
            self.send_error(404)
            return
        target = Path(f"{LAKE}/reports/drift.json")
        report = json.loads(target.read_text()) if target.exists() else {"retrain_recommended": not Path(f"{LAKE}/models/champion.json").exists()}
        body = json.dumps(report).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        stage = self.path.removeprefix("/")
        if stage not in STAGES:
            self.send_error(404)
            return
        if not LOCK.acquire(blocking=False):
            self.send_error(409, "Another job is running")
            return
        try:
            run = subprocess.run(STAGES[stage], capture_output=True, text=True, timeout=3600)
            body = json.dumps({"stage": stage, "returncode": run.returncode, "output": (run.stdout + run.stderr)[-18000:]}).encode()
            self.send_response(200 if run.returncode == 0 else 500)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
        finally:
            LOCK.release()


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()

