import json
import random
import time
import uuid
from datetime import date
from unittest.mock import patch
import psycopg2
from psycopg2.extensions import make_dsn
from app.config import DSN
from app.generate import make_snapshot
from app import realtime

identifier='realtime-test-'+uuid.uuid4().hex
row=make_snapshot(random.Random(41),0,date.today(),False)
row.update(snapshot_id=identifier,customer_id=identifier,event_type='payment_failed',payment_failures_30d=1)
envelope={'after':{'payload':json.dumps(row)},'source':{'ts_ms':int(time.time()*1000)}}
admin=psycopg2.connect(DSN);admin.autocommit=True
try:
    with patch('app.realtime.DSN',make_dsn(DSN,user='retention_events',password='events-local')):
        assert realtime.process(envelope,identifier,0,1)
        assert not realtime.process(envelope,identifier,0,1)
        invalid={**row,'monthly_fee':-25}
        assert not realtime.process({'after':{'payload':invalid}},identifier,0,2)
        assert not realtime.process({'after':{'payload':{**row,'event_type':'snapshot'}}},identifier,0,3)
    with admin.cursor() as cursor:
        cursor.execute('SELECT count(*),min(risk),max(risk) FROM retention_tasks WHERE snapshot_id=%s',(identifier,))
        count,low,high=cursor.fetchone();assert count==1 and 0<=low<=high<=1
        cursor.execute('SELECT task_id FROM retention_tasks WHERE snapshot_id=%s',(identifier,));task_id=str(cursor.fetchone()[0])
    with patch('app.realtime.DSN',make_dsn(DSN,user='retention_api',password='api-local')):
        assert realtime.complete(task_id)['done']
        assert realtime.complete(task_id)['done']
    with admin.cursor() as cursor:
        cursor.execute('SELECT status,completed_at FROM retention_tasks WHERE task_id=%s',(task_id,));state=cursor.fetchone()
        assert state[0]=='done' and state[1] is not None
    print('PASS: event-role calibrated scoring, duplicate-offset idempotency, invalid-row rejection and explicit payment-event filtering')
finally:
    with admin.cursor() as cursor:cursor.execute('DELETE FROM retention_tasks WHERE snapshot_id=%s',(identifier,))
    admin.close()
