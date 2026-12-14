"""Persistent randomized pilot enrollment and operator-recorded follow-up only."""
import json
import secrets
import uuid
import psycopg2
from psycopg2.extras import RealDictCursor
from app.config import DSN

CAMPAIGN = "retention-pilot"


class CampaignConflict(ValueError):
    pass


def client_state(customer_id):
    with psycopg2.connect(DSN) as connection, connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("SELECT * FROM campaign_assignments WHERE campaign_id=%s AND customer_id=%s", (CAMPAIGN, customer_id))
        state = cursor.fetchone()
        return dict(state) if state else None


def overview():
    with psycopg2.connect(DSN) as connection, connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("SELECT * FROM retention_campaigns WHERE campaign_id=%s", (CAMPAIGN,))
        campaign = dict(cursor.fetchone())
        cursor.execute("""SELECT arm,count(*) AS assigned,count(contacted_at) AS contacted,
                          count(*) FILTER (WHERE outcome='retained') AS retained,
                          count(*) FILTER (WHERE outcome='churned') AS churned,
                          count(*) FILTER (WHERE simulated) AS simulated,
                          count(*) FILTER (WHERE NOT simulated AND assigned_at <= now()-interval '30 days') AS mature,
                          count(*) FILTER (WHERE NOT simulated AND assigned_at <= now()-interval '30 days' AND outcome IN ('retained','churned')) AS mature_known
                          FROM campaign_assignments WHERE campaign_id=%s GROUP BY arm""", (CAMPAIGN,))
        summary = [dict(row) for row in cursor.fetchall()]
        cursor.execute("SELECT * FROM campaign_assignments WHERE campaign_id=%s ORDER BY assigned_at DESC LIMIT 200", (CAMPAIGN,))
        return {"campaign": campaign, "summary": summary, "rows": [dict(row) for row in cursor.fetchall()],
                "note": "Assignation aléatoire avant contact. Aucun effet causal ni modèle uplift n’est estimé sans suivi mature et contrôle des données manquantes."}


def enroll(snapshot_id, simulated=False):
    if not isinstance(snapshot_id, str) or len(snapshot_id) > 120:
        raise ValueError("Observation invalide.")
    with psycopg2.connect(DSN) as connection, connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("SELECT customer_id,model_version,churn_probability FROM predictions WHERE snapshot_id=%s", (snapshot_id,))
        row = cursor.fetchone()
        if not row:
            raise ValueError("L’observation n’est plus publiée. Actualisez la liste.")
        cursor.execute("SELECT control_fraction FROM retention_campaigns WHERE campaign_id=%s", (CAMPAIGN,))
        fraction = cursor.fetchone()["control_fraction"]
        arm = "control" if secrets.randbelow(1000000) < int(fraction * 1000000) else "treatment"
        cursor.execute("""INSERT INTO campaign_assignments(campaign_id,customer_id,arm,baseline_snapshot_id,baseline_model_version,baseline_probability,simulated)
                          VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *""",
                       (CAMPAIGN,row["customer_id"],arm,snapshot_id,row["model_version"],row["churn_probability"],simulated))
        inserted = cursor.fetchone()
        if inserted:
            cursor.execute("INSERT INTO campaign_events(event_id,campaign_id,customer_id,kind,payload) VALUES (%s,%s,%s,'enrolled',%s::jsonb)",
                           (str(uuid.uuid4()),CAMPAIGN,row["customer_id"],json.dumps({"arm":arm,"control_fraction":fraction,"simulated":simulated})))
            return dict(inserted)
        cursor.execute("SELECT * FROM campaign_assignments WHERE campaign_id=%s AND customer_id=%s", (CAMPAIGN,row["customer_id"]))
        return dict(cursor.fetchone())


def record(customer_id, kind, outcome=None, idempotency_key=None):
    if not isinstance(customer_id, str) or len(customer_id) > 100:
        raise ValueError("Identifiant invalide.")
    key = str(uuid.UUID(idempotency_key))
    if kind not in ("contacted","outcome") or kind == "outcome" and outcome not in ("pending","retained","churned","no_response"):
        raise ValueError("Résultat de suivi invalide.")
    with psycopg2.connect(DSN) as connection, connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("SELECT * FROM campaign_assignments WHERE campaign_id=%s AND customer_id=%s FOR UPDATE", (CAMPAIGN,customer_id))
        row = cursor.fetchone()
        if not row:
            raise ValueError("Ajoutez d’abord ce client à la campagne.")
        if kind == "contacted" and row["arm"] == "control":
            raise CampaignConflict("Ce client appartient au groupe témoin : ne pas le contacter dans cette campagne.")
        cursor.execute("SELECT kind,customer_id FROM campaign_events WHERE event_id=%s", (key,))
        prior = cursor.fetchone()
        if prior:
            if prior["kind"] != kind or prior["customer_id"] != customer_id:
                raise CampaignConflict("Cette clé de suivi a déjà été utilisée.")
            return dict(row)
        if kind == "contacted":
            cursor.execute("UPDATE campaign_assignments SET contacted_at=COALESCE(contacted_at,now()) WHERE campaign_id=%s AND customer_id=%s", (CAMPAIGN,customer_id))
        else:
            cursor.execute("UPDATE campaign_assignments SET outcome=%s,outcome_recorded_at=now() WHERE campaign_id=%s AND customer_id=%s", (outcome,CAMPAIGN,customer_id))
        cursor.execute("INSERT INTO campaign_events(event_id,campaign_id,customer_id,kind,payload) VALUES (%s,%s,%s,%s,%s::jsonb)",
                       (key,CAMPAIGN,customer_id,kind,json.dumps({"simulated":row['simulated'], **({"outcome":outcome} if kind=="outcome" else {"channel":"operator_recorded"})})))
        cursor.execute("SELECT * FROM campaign_assignments WHERE campaign_id=%s AND customer_id=%s", (CAMPAIGN,customer_id))
        return dict(cursor.fetchone())

