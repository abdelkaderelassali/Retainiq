"""Disposable plan/run fixtures with the real restricted API role and synthetic outcomes."""
import json
import random
import uuid
from datetime import date
from unittest.mock import patch
import psycopg2
from psycopg2.extensions import make_dsn
from app.config import DSN
from app import decision
from app.generate import make_snapshot

admin=psycopg2.connect(DSN);admin.autocommit=True
ids=[str(uuid.uuid4()),str(uuid.uuid4())]
client='decision-test-'+uuid.uuid4().hex
feature=make_snapshot(random.Random(31),0,date.today(),False)
row={'customer_id':client,'snapshot_id':'fixture','action':'billing','features':feature,'cost':8}
try:
    with admin.cursor() as cursor:
        for plan_id in ids:
            cursor.execute('INSERT INTO decision_plans(plan_id,data) VALUES (%s,%s::jsonb)',(plan_id,json.dumps({'id':plan_id,'selected':[row]})))
    with patch('app.decision.DSN',make_dsn(DSN,user='retention_api',password='api-local')):
        result=decision.run(ids[0])
        assert result['synthetic'] and result['rows'][0]['simulated']
        assert result['rows'][0]['arm']!='control' or result['rows'][0]['cost']==0 and not result['rows'][0]['contacted']
        assert decision.run(ids[0])['id']==result['id']
        try:decision.run(ids[1]);raise AssertionError('Second experiment allowed for same client')
        except ValueError:pass
        preview=decision.build({'budget':20,'capacity':2})
        ids.append(preview['id'])
        assert preview['summary']['contacts']<=2 and preview['summary']['cost']<=20
        assert preview['portfolio_hash']
    with admin.cursor() as cursor:
        cursor.execute('SELECT jsonb_array_length(input_snapshot) FROM decision_plans WHERE plan_id=%s',(preview['id'],));assert cursor.fetchone()[0]==preview['eligible_customers']
    print('PASS: restricted-role budget planning, frozen portfolio, simulated control safety, persistent outcomes, idempotent run and cross-experiment exclusion')
finally:
    with admin.cursor() as cursor:
        cursor.execute('DELETE FROM decision_runs WHERE plan_id=ANY(%s::uuid[])',(ids,))
        cursor.execute('DELETE FROM decision_plans WHERE plan_id=ANY(%s::uuid[])',(ids,))
    admin.close()
