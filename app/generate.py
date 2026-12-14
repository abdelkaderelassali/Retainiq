"""Reproducible historical snapshots plus an append-only PostgreSQL CDC source."""
import argparse
import csv
import json
import math
import os
import random
import time
from datetime import date, timedelta
from pathlib import Path

from app.config import DSN
from app.domain import churn_probability


# Realistic subscription market (Moroccan streaming-style service, prices in MAD/month).
PLANS = {"Essential": (49.0, .50, 14), "Plus": (79.0, .32, 22), "Premium": (119.0, .18, 30)}  # price, share, base sessions
REGIONS = {"Casablanca": .42, "Rabat": .24, "Marrakech": .19, "Tangier": .15}
CONTRACT_DISCOUNT = {1: 1.0, 12: .90, 24: .85}


def poisson(rng, mean):
    """Knuth's method; means here stay small enough for it to be exact and fast."""
    limit, count, product = math.exp(-mean), 0, rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def make_snapshot(rng, index, observed, historical=True):
    # Historical customers are disjoint across time windows. Live demo IDs are separate.
    plan = rng.choices(list(PLANS), [share for _, share, _ in PLANS.values()])[0]
    price, _, base_sessions = PLANS[plan]
    contract = rng.choices([1, 12, 24], [.55, .33, .12] if plan != "Premium" else [.40, .42, .18])[0]
    auto_renew = int(rng.random() < (.86 if contract > 1 else .58))
    # Tenure is right-skewed: many recent sign-ups, a long tail of loyal subscribers.
    tenure = min(72, 1 + int(rng.expovariate(1 / 17)))
    if contract == 24:
        tenure = max(tenure, rng.randint(1, 24))
    # One latent engagement level drives sessions, recency, usage trend and support needs.
    engagement = rng.lognormvariate(0, .65)
    sessions = min(150, poisson(rng, base_sessions * engagement))
    days_since_login = rng.randint(14, 35) if sessions == 0 else min(35, int(rng.expovariate(sessions / 30)))
    usage_change = max(-1.0, min(1.0, rng.gauss(.35 * math.log(engagement), .22)))
    support = min(8, poisson(rng, .35 + (.9 if engagement < .5 else 0) + (.25 if plan == "Premium" else 0)))
    failures = min(3, poisson(rng, .07 if auto_renew else .2))
    fee = round(price * CONTRACT_DISCOUNT[contract] * rng.choice([1, 1, 1, 1, .8]), 2)  # 20 % promo for 1 in 5
    row = dict(snapshot_id=f"{'hist' if historical else 'live'}-{index:09d}",
               customer_id=f"C{index:09d}" if historical else f"L{index:09d}",
               observation_date=observed.isoformat(), plan=plan,
               region=rng.choices(list(REGIONS), list(REGIONS.values()))[0],
               tenure_months=tenure, monthly_fee=fee, sessions_30d=sessions, usage_change=round(usage_change, 3),
               support_tickets_30d=support, payment_failures_30d=failures, days_since_login=days_since_login,
               contract_months=contract, auto_renew=auto_renew, churn_30d=None, label_available_date=None)
    if historical:
        row["churn_30d"] = int(rng.random() < churn_probability(row))
        row["label_available_date"] = (observed + timedelta(days=30)).isoformat()
    return row


def write_history(path, count, as_of, seed=42):
    rng = random.Random(seed)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = None
        for index in range(count):
            row = make_snapshot(rng, index, as_of - timedelta(days=210 - index % 150))
            if writer is None:
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)


def stream(interval, as_of, seed=2026):
    import psycopg2
    with psycopg2.connect(DSN) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT COALESCE(MAX(event_id), 0) FROM customer_snapshots")
            index = cursor.fetchone()[0] + 1
        # Seed from the resume position: a restart continues with new profiles
        # instead of replaying the same sequence under new customer ids.
        rng = random.Random(f"{seed}:{index}")
        while True:
            row = make_snapshot(rng, index, as_of, historical=False)
            with connection.cursor() as cursor:
                cursor.execute("INSERT INTO customer_snapshots (snapshot_id, payload) VALUES (%s, %s::jsonb) ON CONFLICT (snapshot_id) DO NOTHING", (row["snapshot_id"], json.dumps(row)))
            connection.commit()
            print(f"Inserted {row['snapshot_id']}", flush=True)
            index += 1
            time.sleep(interval)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--rows", type=int, default=int(os.getenv("DEMO_CUSTOMERS", "12000")))
    parser.add_argument("--path", default="/data/history.csv")
    parser.add_argument("--as-of", default=date.today().isoformat())
    parser.add_argument("--interval", type=float, default=float(os.getenv("STREAM_INTERVAL", "5")))
    args = parser.parse_args()
    if args.rows < 100 or args.interval <= 0:
        parser.error("Use at least 100 rows and a positive interval")
    if args.stream:
        stream(args.interval, date.fromisoformat(args.as_of))
    else:
        if Path(args.path).exists():
            print(f"Keeping existing immutable historical dataset: {args.path}")
        else:
            write_history(args.path, args.rows, date.fromisoformat(args.as_of))
            print(f"Generated {args.rows} synthetic snapshots in {args.path}")

