"""Serving reads and restricted campaign follow-up writes; no generated SQL. The assistant uses a local model (Ollama) through read-only tools, with a rule-based fallback."""
import csv
import io
import json
import math
import re
import sys
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import psycopg2
from psycopg2.extras import RealDictCursor
from app.config import DSN
from app import campaigns
from app import decision
from app import realtime
from app import agent
from app.ml_explain import explain

ROOT = Path(__file__).resolve().parent.parent


def serialize(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError(type(value).__name__)


def query(sql, params=()):
    with psycopg2.connect(DSN, connect_timeout=5) as connection, connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("SET statement_timeout = '10s'")
        cursor.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]


def filters(params):
    clauses, values = [], []
    for name in ("plan", "region"):
        value = params.get(name, [""])[0]
        if value:
            if len(value) > 100:
                raise ValueError("Filtre trop long.")
            clauses.append(f"{name} = %s")
            values.append(value)
    minimum = float(params.get("min_risk", ["0"])[0])
    if not math.isfinite(minimum) or not 0 <= minimum <= 1:
        raise ValueError("Le risque doit être compris entre 0 et 1.")
    clauses.append("churn_probability >= %s")
    values.append(minimum)
    if params.get("positive_only", ["0"])[0] == "1":
        clauses.append("retention_value > 0")
    search = params.get("search", [""])[0].strip()
    if search:
        if len(search) > 100:
            raise ValueError("Recherche trop longue.")
        pattern = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        clauses.append("(customer_id ILIKE %s OR region ILIKE %s)")
        values.extend([pattern, pattern])
    return " WHERE " + " AND ".join(clauses), values


def customers(params):
    page = int(params.get("page", ["1"])[0])
    size = int(params.get("page_size", ["20"])[0])
    if not 1 <= page <= 100000 or size not in (20, 50, 100):
        raise ValueError("Pagination invalide.")
    orders = {"risk": "churn_probability DESC, raw_probability DESC NULLS LAST", "value": "retention_value DESC, raw_probability DESC NULLS LAST", "fee": "monthly_fee DESC, raw_probability DESC NULLS LAST"}
    sort = params.get("sort", ["risk"])[0]
    if sort not in orders:
        raise ValueError("Tri invalide.")
    where, values = filters(params)
    total = query("SELECT count(*) AS total FROM predictions" + where, values)[0]["total"]
    rows = query("SELECT snapshot_id,customer_id,observation_date,plan,region,monthly_fee,churn_probability,risk_band,retention_value,signals,model_version,scored_at FROM predictions" + where + " ORDER BY " + orders[sort] + ", snapshot_id LIMIT %s OFFSET %s", [*values, size, (page - 1) * size])
    return {"rows": rows, "total": total, "page": page, "page_size": size}


def predictions(params, exporting=False):
    where, values = filters(params)
    limit = 50000 if exporting else int(params.get("limit", ["50"])[0])
    if not 1 <= limit <= (50000 if exporting else 1000):
        raise ValueError("La capacité doit être comprise entre 1 et 1000.")
    return query("SELECT snapshot_id,customer_id,observation_date,plan,region,monthly_fee,churn_probability,risk_band,retention_value,signals,model_version,scored_at FROM predictions" + where + " ORDER BY retention_value DESC, raw_probability DESC NULLS LAST, snapshot_id LIMIT %s", [*values, limit])


def overview(params):
    where, values = filters(params)
    summary = query("SELECT count(*) AS customers, count(*) FILTER (WHERE risk_band='High') AS high_risk, COALESCE(avg(churn_probability),0) AS mean_risk, COALESCE(sum(monthly_fee*churn_probability),0) AS fees_at_risk, count(*) FILTER (WHERE retention_value > 0) AS actionable FROM predictions" + where, values)[0]
    plans = query("SELECT plan,count(*) AS customers,avg(churn_probability) AS mean_risk FROM predictions" + where + " GROUP BY plan ORDER BY plan", values)
    regions = query("SELECT region,count(*) AS customers,avg(churn_probability) AS mean_risk FROM predictions" + where + " GROUP BY region ORDER BY region", values)
    distribution = query("SELECT LEAST(floor(churn_probability*10)::int,9) AS bucket,count(*) AS customers FROM predictions" + where + " GROUP BY bucket ORDER BY bucket", values)
    options = query("SELECT array_agg(DISTINCT plan ORDER BY plan) AS plans,array_agg(DISTINCT region ORDER BY region) AS regions FROM predictions")[0]
    models = query("SELECT metrics FROM model_metrics ORDER BY created_at DESC LIMIT 1")
    runs = query("SELECT completed_at,input_count,valid_count,rejected_count,metrics FROM pipeline_runs ORDER BY completed_at DESC LIMIT 1")
    return {"summary": summary, "plans": plans, "regions": regions, "distribution": distribution, "options": options,
            "model": models[0]["metrics"] if models else None, "last_run": runs[0] if runs else None,
            "synthetic": True, "horizon_days": 30}


def history():
    return query("SELECT observation_date,sum(customers) AS customers, sum(observed_churn_rate*customers)/NULLIF(sum(customers) FILTER (WHERE observed_churn_rate IS NOT NULL),0) AS churn_rate FROM churn_cube GROUP BY observation_date ORDER BY observation_date")


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


COMMON_WORDS = {"plus"}
REGION_ALIASES = {"tanger": "Tangier", "marrakesh": "Marrakech"}
SAFE_WORDS = ("pas a risque", "pas en risque", "sans risque", "faible risque", "moins de risque", "moins risque",
              "les plus fideles", "fideles", "stables", "not at risk", "low risk", "safest", "least risk")


def understand(question, plans=(), regions=()):
    """Map a question to one of the fixed analyses plus optional filters. No generated SQL."""
    text = normalize(question)
    words = set(re.findall(r"[a-z0-9]+", text))
    found = {}
    match = re.search(r"\b([cl])\s?0*(\d{1,9})\b", text)
    if match:
        found["customer_id"] = f"{match.group(1).upper()}{int(match.group(2)):09d}"
    for plan in plans:
        name = normalize(plan)
        if name in COMMON_WORDS:
            # "plus" is everyday French: only the capitalised offer name mid-sentence,
            # or "offre/formule/plan/abonnement plus", counts as the plan.
            if re.search(r"(?<=\S )" + re.escape(plan) + r"\b", question) or re.search(r"\b(offre|formule|plan|abonnement)s?\s+" + name + r"\b", text):
                found["plan"] = plan
        elif name in words:
            found["plan"] = plan
    for region in regions:
        if normalize(region) in words:
            found["region"] = region
    for alias, region in REGION_ALIASES.items():
        if alias in words and region in regions:
            found["region"] = region
    if "customer_id" in found:
        return "customer", {"customer_id": found["customer_id"]}
    if any(word in text for word in ["modele", "model", "performance", "precision", "auc", "fiable"]):
        return "model", {}
    if any(word in text for word in ["histor", "evolu", "cohort", "tendance", "trend", "dans le temps", "au fil"]):
        return "history", {}
    segment = {key: found[key] for key in ("plan", "region") if key in found}
    if any(phrase in text for phrase in SAFE_WORDS):
        return "safe", segment
    asks_for_customers = bool(re.search(r"\b(quels|quelles|lesquels|liste[rz]?|qui)\b.*\bclients?\b|\bclients?\b.*\b(appeler|contacter|cibler)", text))
    if not segment and not asks_for_customers and "region" in text:
        return "regions", {}
    if not segment and not asks_for_customers and any(word in text for word in ["offre", "formule", "plan", "segment", "abonnement"]):
        return "plans", {}
    if segment or any(word in text for word in ["risque", "risk", "client", "customer", "churn", "resili", "retention", "priorit", "cancel", "partir", "contacter"]):
        return "retention", segment
    raise ValueError("Essayez une question sur les clients à risque, une ville, une offre, un client (ex. L000000164), l’évolution du churn ou le modèle.")


def intent(question):
    return understand(question, ("Essential", "Plus", "Premium"), ("Casablanca", "Rabat", "Marrakech", "Tangier"))[0]


COLUMNS = "snapshot_id,customer_id,observation_date,plan,region,monthly_fee,churn_probability,risk_band,retention_value,signals,model_version,scored_at"


def analyze(question):
    options = query("SELECT array_agg(DISTINCT plan) AS plans,array_agg(DISTINCT region) AS regions FROM predictions")[0]
    kind, found = understand(question, options["plans"] or (), options["regions"] or ())
    params = {key: [value] for key, value in found.items() if key in ("plan", "region")}
    result = {"kind": kind, "filters": found, "overview": overview(params), "rows": []}
    if kind == "history":
        result["rows"] = history()
    elif kind == "customer":
        result["rows"] = query("SELECT " + COLUMNS + " FROM predictions WHERE customer_id = %s", (found["customer_id"],))
    elif kind == "safe":
        where, values = filters(params)
        result["rows"] = query("SELECT " + COLUMNS + " FROM predictions" + where + " ORDER BY churn_probability, snapshot_id LIMIT 20", values)
    elif kind == "retention":
        prioritized = {**params, "positive_only": ["1"], "limit": ["20"]}
        result["rows"] = predictions(prioritized) or predictions({**params, "limit": ["20"]})
    return result


def service_status(item):
    name, url = item
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            payload = response.read()
            healthy = response.status == 200
        if name == "Debezium":
            data = json.loads(payload)
            healthy = data["connector"]["state"] == "RUNNING" and bool(data["tasks"]) and all(task["state"] == "RUNNING" for task in data["tasks"])
        return {"name": name, "online": healthy}
    except Exception:
        return {"name": name, "online": False}


def safe_cell(value):
    return "'" + value if isinstance(value, str) and value.startswith(("=", "+", "-", "@")) else value


class Handler(BaseHTTPRequestHandler):
    def send(self, status, payload, content_type="application/json; charset=utf-8", attachment=None):
        body = json.dumps(payload, default=serialize, ensure_ascii=False).encode() if isinstance(payload, (dict, list)) else payload.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if attachment:
            self.send_header("Content-Disposition", f'attachment; filename="{attachment}"')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        try:
            parsed = urlparse(self.path)
            params = parse_qs(parsed.query)
            if parsed.path == "/api/health":
                count = query("SELECT count(*) AS count FROM predictions")[0]["count"]
                return self.send(200, {"status": "ok", "predictions": count})
            if parsed.path == "/api/assistant/status":
                return self.send(200, agent.status())
            if parsed.path == "/api/overview":
                return self.send(200, overview(params))
            if parsed.path == "/api/predictions":
                return self.send(200, {"rows": predictions(params)})
            if parsed.path == "/api/customers":
                return self.send(200, customers(params))
            if parsed.path == "/api/history":
                return self.send(200, {"rows": history()})
            if parsed.path == "/api/catalog":
                return self.send(200, json.loads((ROOT / "docs/catalog.json").read_text()))
            if parsed.path == "/api/drift":
                reports = query("SELECT metrics FROM drift_reports ORDER BY created_at DESC LIMIT 1")
                return self.send(200, reports[0]["metrics"] if reports else {"status":"pending","metrics":[]})
            if parsed.path == "/api/explanations":
                rows = query("SELECT model_version,churn_probability,features FROM predictions WHERE snapshot_id=%s", (params.get("snapshot_id", [""])[0],))
                if not rows:
                    return self.send(404, {"error":"Cette observation n’est plus publiée."})
                try:
                    result = explain(rows[0]["model_version"], rows[0]["features"])
                except (FileNotFoundError, KeyError):
                    return self.send(409, {"error":"Les explications seront disponibles après le prochain entraînement et scoring."})
                if abs(result["prediction"] - rows[0]["churn_probability"]) > 1e-6:
                    return self.send(409, {"error":"La version explicative ne correspond pas au score publié."})
                return self.send(200, result)
            if parsed.path == "/api/campaigns":
                return self.send(200, campaigns.overview())
            if parsed.path == "/api/decisions":
                return self.send(200, decision.state())
            if parsed.path == '/api/decisions/client':
                return self.send(200, decision.client(params.get('snapshot_id',[''])[0]))
            if parsed.path == '/api/alerts':
                return self.send(200,realtime.inbox())
            if parsed.path == "/api/campaigns/client":
                return self.send(200, {"assignment":campaigns.client_state(params.get("customer_id", [""])[0])})
            if parsed.path == "/api/system":
                endpoints = [("Debezium", "http://connect:8083/connectors/subscription-cdc/status"), ("MLflow", "http://mlflow:5000/health"), ("Grafana", "http://grafana:3000/api/health"), ("Prometheus", "http://prometheus:9090/-/ready")]
                with ThreadPoolExecutor(max_workers=4) as pool:
                    statuses = list(pool.map(service_status, endpoints))
                statuses.append({"name": "IA locale (Ollama)", "online": agent.status()["online"]})
                return self.send(200, {"services": statuses, "last_run": overview({})["last_run"]})
            if parsed.path == "/api/export.csv":
                rows = predictions(params, exporting=True)
                columns = ["customer_id", "plan", "region", "churn_probability", "retention_value", "signals"]
                output = io.StringIO()
                writer = csv.writer(output)
                writer.writerow(columns)
                writer.writerows([[safe_cell(row[c]) for c in columns] for row in rows])
                return self.send(200, "\ufeff" + output.getvalue(), "text/csv; charset=utf-8", "retainiq-clients.csv")
            self.send(404, {"error": "Ressource introuvable."})
        except (ValueError, TypeError):
            self.send(400, {"error": "Paramètres invalides. Vérifiez les filtres et la capacité."})
        except psycopg2.Error:
            self.send(503, {"error": "La base de données est temporairement indisponible."})

    def do_POST(self):
        if urlparse(self.path).path.startswith(("/api/campaigns/","/api/decisions/","/api/alerts/")):
            return self.campaign_action()
        if urlparse(self.path).path != "/api/analyze":
            return self.send(404, {"error": "Ressource introuvable."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 16384:
                return self.send(413, {"error": "La question est trop longue."})
            body = json.loads(self.rfile.read(size))
            question = body.get("question", "") if isinstance(body, dict) else ""
            if not isinstance(question, str) or not 3 <= len(question.strip()) <= 1000:
                raise ValueError("Écrivez une question entre 3 et 1000 caractères.")
            history = body.get("history") if isinstance(body, dict) else None
            try:
                result = agent.answer(sys.modules[__name__], question.strip(), history)
            except agent.Unavailable as reason:
                result = analyze(question)
                result["ai_unavailable"] = agent.MODE == "ai"
                result["ai_reason"] = str(reason)[:200]
            self.send(200, result)
        except (ValueError, TypeError) as error:
            self.send(422, {"error": str(error)})
        except psycopg2.Error:
            self.send(503, {"error": "Les données ne sont pas disponibles pour le moment."})

    def campaign_action(self):
        origin = self.headers.get("Origin")
        allowed = {f"http://{host}:{port}" for host in ["localhost","127.0.0.1"] for port in [8000,8501,5173]}
        if origin and origin not in allowed:
            return self.send(403, {"error":"Origine de requête non autorisée."})
        if not self.headers.get("Content-Type", "").startswith("application/json"):
            return self.send(415, {"error":"Une requête JSON est requise."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                return self.send(413, {"error":"Requête trop longue."})
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise ValueError("Requête invalide.")
            path = urlparse(self.path).path
            if path == '/api/decisions/plan':
                return self.send(200, {'plan':decision.build(body)})
            if path == '/api/decisions/run':
                return self.send(200, {'run':decision.run(body.get('plan_id'))})
            if path == '/api/alerts/complete':
                return self.send(200,realtime.complete(body.get('task_id')))
            if path == "/api/campaigns/enroll":
                result = campaigns.enroll(body.get("snapshot_id"))
            elif path in ("/api/campaigns/contact", "/api/campaigns/outcome"):
                result = campaigns.record(body.get("customer_id"), "contacted" if path.endswith("/contact") else "outcome",
                                          body.get("outcome"), body.get("idempotency_key"))
            else:
                return self.send(404, {"error":"Action inconnue."})
            return self.send(200, {"assignment":result})
        except campaigns.CampaignConflict as error:
            self.send(409, {"error":str(error)})
        except (ValueError, TypeError, AttributeError) as error:
            self.send(422, {"error":str(error) if urlparse(self.path).path.startswith('/api/decisions/') else "Les informations de suivi sont invalides."})
        except psycopg2.Error:
            self.send(503, {"error":"Le suivi ne peut pas être enregistré pour le moment."})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()

