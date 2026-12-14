"""Explicit, repeatable simulated demo records; never modifies historical labels."""
import argparse
import json
import random
import uuid
from datetime import date
from pathlib import Path
import psycopg2
from psycopg2.extras import RealDictCursor
from app.config import DSN, LAKE
from app.generate import make_snapshot
from app import campaigns

BAD_ID = 'demo-invalid-negative-fee-v1'


def inject():
    row = make_snapshot(random.Random(173), 0, date.today(), historical=False)
    row.update(snapshot_id=BAD_ID, customer_id='DEMO-INVALID-FEE', monthly_fee=-25)
    with psycopg2.connect(DSN) as connection, connection.cursor() as cursor:
        cursor.execute('INSERT INTO customer_snapshots(snapshot_id,payload) VALUES (%s,%s::jsonb) ON CONFLICT DO NOTHING', (BAD_ID,json.dumps(row)))
    print(f'Injected {BAD_ID}: monthly_fee=-25 via PostgreSQL source; awaiting Debezium/Kafka/Bronze/quality.')


def seed_campaign():
    with psycopg2.connect(DSN) as connection, connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute('SELECT customer_id FROM campaign_assignments WHERE campaign_id=%s AND simulated ORDER BY customer_id',(campaigns.CAMPAIGN,))
        existing = cursor.fetchall()
        cursor.execute('SELECT snapshot_id FROM predictions p WHERE NOT EXISTS (SELECT 1 FROM campaign_assignments a WHERE a.campaign_id=%s AND a.customer_id=p.customer_id) ORDER BY churn_probability DESC,raw_probability DESC NULLS LAST,snapshot_id LIMIT 30',(campaigns.CAMPAIGN,))
        candidates = cursor.fetchall()
    # Count distinct customers (a customer can have several snapshots) and top up an
    # incomplete pilot instead of skipping it; enroll/record are idempotent.
    states = {}
    if len(existing) < 16:
        known = {row['customer_id'] for row in existing}
        for row in candidates:
            state = campaigns.enroll(row['snapshot_id'],simulated=True)
            if state['customer_id'] not in known:
                states[state['customer_id']] = state
            arms = {state['arm'] for state in states.values()}
            if len(known)+len(states)>=16 and ('control' in arms or len(existing)>0):
                break
        for index,state in enumerate(states.values(), start=len(existing)):
            customer = state['customer_id']
            if state['arm']=='treatment':
                campaigns.record(customer,'contacted',idempotency_key=str(uuid.uuid5(uuid.NAMESPACE_URL,f'demo-contact/{customer}')))
            outcome = ['retained','churned','no_response','pending'][index%4]
            campaigns.record(customer,'outcome',outcome,idempotency_key=str(uuid.uuid5(uuid.NAMESPACE_URL,f'demo-outcome/{customer}')))
    result = campaigns.overview()
    Path(f'{LAKE}/reports/campaign-demo.json').write_text(json.dumps(result,default=str,indent=2))
    print(json.dumps({'summary':result['summary'],'simulated':True},default=str,indent=2))


def verify():
    from app.spark import session
    spark=session('verify-invalid-demo')
    try:
        quarantine=spark.read.format('delta').load(f'{LAKE}/quarantine/snapshots').filter(f"snapshot_id='{BAD_ID}'")
        assert quarantine.count()==1, 'Expected exactly one quarantined injected row'
        row=quarantine.select('snapshot_id','monthly_fee','source','rejection_reason').first().asDict()
        assert row['monthly_fee']==-25 and 'monthly_fee' in row['rejection_reason']
        for path in ['silver/snapshots','gold/features','gold/predictions']:
            assert spark.read.format('delta').load(f'{LAKE}/{path}').filter(f"snapshot_id='{BAD_ID}'").count()==0,path
        with psycopg2.connect(DSN) as connection,connection.cursor() as cursor:
            cursor.execute('SELECT count(*) FROM predictions WHERE snapshot_id=%s',(BAD_ID,))
            assert cursor.fetchone()[0]==0
        Path(f'{LAKE}/reports/quarantine-demo.json').write_text(json.dumps({'passed':True,'source_path':'PostgreSQL → Debezium → Kafka → Delta Bronze → quarantine','rejected':row,'absent_from':['Silver','Gold features','Gold predictions','serving predictions']},indent=2))
        print('PASS: injected negative-fee row quarantined; absent from Silver, Gold and serving predictions.');print(json.dumps(row))
    finally:
        spark.stop()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['inject','campaign','verify'])
    {'inject':inject,'campaign':seed_campaign,'verify':verify}[parser.parse_args().action]()
