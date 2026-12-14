"""Independent Kafka event scorer and idempotent team inbox; no Spark scheduling delay."""
import argparse
import json
import logging
import math
import random
import time
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
import numpy as np
import psycopg2
from psycopg2.extras import RealDictCursor
from app.config import DSN, FEATURES, LAKE
from app.generate import make_snapshot
from app.ml_explain import load_artifact, predict

LOG=logging.getLogger(__name__)
TOPIC='subscriptions.public.customer_snapshots'


def valid_snapshot(row):
    # Same numeric domain as Silver; live event scoring never accepts labeled/future rows.
    from app.contract import RANGES
    try:
        if any(not isinstance(row.get(name),str) or not row[name].strip() for name in ['snapshot_id','customer_id','plan','region']):return False
        if date.fromisoformat(row['observation_date'])>date.today() or row.get('churn_30d') is not None:return False
        for key,(low,high) in RANGES.items():
            value=float(row[key])
            if not math.isfinite(value) or not low<=value<=high:return False
        return float(row['auto_renew']) in [0.,1.]
    except (ValueError,TypeError,KeyError):return False


def process(envelope,topic,partition,offset):
    after=envelope.get('after')
    if not after:return False
    row=after.get('payload')
    if isinstance(row,str):row=json.loads(row)
    if not isinstance(row,dict) or row.get('event_type')!='payment_failed':return False
    if not valid_snapshot(row) or float(row['payment_failures_30d'])<=0:
        LOG.warning('Rejected invalid payment event at %s/%s/%s',topic,partition,offset);return False
    meta=json.loads(Path(f'{LAKE}/models/champion.json').read_text())
    artifact=load_artifact(meta['version'])
    risk=float(predict(artifact,np.array([[float(row[name]) for name in FEATURES]]))[0])
    source_ms=envelope.get('source',{}).get('ts_ms') or envelope.get('ts_ms')
    if not source_ms:raise ValueError('CDC event timestamp missing')
    event_key=f'{topic}:{partition}:{offset}'
    task_id=str(uuid.uuid5(uuid.NAMESPACE_URL,event_key))
    with psycopg2.connect(DSN) as connection,connection.cursor() as cursor:
        cursor.execute("""INSERT INTO retention_tasks(task_id,event_key,customer_id,snapshot_id,model_version,risk,source_at,
                         simulated,recommendation,features) VALUES (%s,%s,%s,%s,%s,%s,to_timestamp(%s/1000.0),%s,%s,%s::jsonb)
                         ON CONFLICT(event_key) DO NOTHING RETURNING task_id""",
                       (task_id,event_key,row['customer_id'],row['snapshot_id'],meta['version'],risk,source_ms,
                        True,'Vérifier le paiement et proposer une assistance facturation.',json.dumps({name:float(row[name]) for name in FEATURES})))
        created=cursor.fetchone() is not None
    if created:LOG.info('Created task %s, score %.4f, event latency %.3fs',task_id,risk,time.time()-source_ms/1000)
    return created


def consume():
    from kafka import KafkaConsumer, TopicPartition
    from kafka.structs import OffsetAndMetadata
    consumer=KafkaConsumer(TOPIC,bootstrap_servers='kafka:9092',group_id='retainiq-payment-alerts-v1',
                           auto_offset_reset='latest',enable_auto_commit=False,max_poll_records=100,
                           value_deserializer=lambda value:json.loads(value.decode('utf-8')) if value else None)
    LOG.info('Payment alert consumer started; first assignment begins at latest offsets.')
    try:
        for message in consumer:
            if message.value:
                process(message.value.get('payload',message.value),message.topic,message.partition,message.offset)
            # SQL commits first. Replay is safe through unique event_key.
            consumer.commit({TopicPartition(message.topic,message.partition):OffsetAndMetadata(message.offset+1,'')})
    finally:consumer.close()


def inbox():
    with psycopg2.connect(DSN) as connection,connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute("SELECT task_id,event_key,customer_id,snapshot_id,risk,model_version,source_at,created_at,simulated,recommendation,status,completed_at,extract(epoch FROM created_at-source_at) AS latency_seconds FROM retention_tasks ORDER BY created_at DESC LIMIT 100")
        rows=[dict(row) for row in cursor.fetchall()]
    return {'rows':rows,'note':'Voie événementielle distincte du portefeuille publié toutes les cinq minutes. Chaque tâche conserve le score événementiel et sa version. Aucun message envoyé.'}


def complete(task_id):
    task_id=str(uuid.UUID(task_id))
    with psycopg2.connect(DSN) as connection,connection.cursor() as cursor:
        cursor.execute("UPDATE retention_tasks SET status='done',completed_at=COALESCE(completed_at,now()) WHERE task_id=%s RETURNING task_id",(task_id,))
        if not cursor.fetchone():raise ValueError('Tâche introuvable.')
    return {'done':True}


def demo():
    identifier=uuid.uuid4().hex[:12]
    row=make_snapshot(random.Random(2026),0,date.today(),False)
    row.update(snapshot_id=f'payment-demo-{identifier}',customer_id=f'PAY-{identifier}',payment_failures_30d=1,event_type='payment_failed',simulated=True)
    started=time.monotonic()
    with psycopg2.connect(DSN) as connection,connection.cursor() as cursor:
        cursor.execute('INSERT INTO customer_snapshots(snapshot_id,payload) VALUES (%s,%s::jsonb)',(row['snapshot_id'],json.dumps(row)))
    deadline=time.monotonic()+60
    while time.monotonic()<deadline:
        with psycopg2.connect(DSN) as connection,connection.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute('SELECT task_id,customer_id,risk,model_version,extract(epoch FROM created_at-source_at) AS latency_seconds FROM retention_tasks WHERE snapshot_id=%s',(row['snapshot_id'],));task=cursor.fetchone()
        if task:
            result={'passed':True,'simulated':True,'source_to_task_seconds':float(task['latency_seconds']),'insertion_to_observed_seconds':time.monotonic()-started,'task':dict(task)}
            print(json.dumps(result,default=str,indent=2));return result
        time.sleep(.5)
    raise RuntimeError('No Kafka task within 60 seconds; check alert consumer health and group offsets.')


if __name__=='__main__':
    logging.basicConfig(level=logging.INFO)
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['consume','demo'])
    {'consume':consume,'demo':demo}[parser.parse_args().action]()
