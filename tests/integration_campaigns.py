"""Disposable campaign fixtures; never writes to the actual pilot or predictions."""
import uuid
from unittest.mock import patch
import psycopg2
from psycopg2.extensions import make_dsn
from app.config import DSN
from app import campaigns

fixture = 'test-' + uuid.uuid4().hex
assert fixture.startswith('test-')
admin = psycopg2.connect(DSN)
admin.autocommit = True
try:
    with admin.cursor() as cursor:
        cursor.execute("INSERT INTO retention_campaigns(campaign_id,name,control_fraction) VALUES (%s,'Disposable integration fixture',.2)",(fixture,))
        cursor.execute('SELECT snapshot_id,customer_id FROM predictions ORDER BY snapshot_id LIMIT 2')
        first, second = cursor.fetchall()
    campaigns.CAMPAIGN = fixture
    campaigns.DSN = make_dsn(DSN,user='retention_api',password='api-local')
    with patch('app.campaigns.secrets.randbelow',return_value=0):
        control = campaigns.enroll(first[0])
    assert control['arm']=='control'
    with patch('app.campaigns.secrets.randbelow',return_value=999999):
        assert campaigns.enroll(first[0])['arm']=='control'
        treatment = campaigns.enroll(second[0],simulated=True)
    assert treatment['arm']=='treatment'
    assert treatment['simulated'] is True
    try:
        campaigns.record(first[1],'contacted',idempotency_key=str(uuid.uuid4()))
        raise AssertionError('Control group contact was allowed')
    except campaigns.CampaignConflict:
        pass
    key = str(uuid.uuid4())
    contacted = campaigns.record(second[1],'contacted',idempotency_key=key)
    assert contacted['contacted_at'] is not None
    assert campaigns.record(second[1],'contacted',idempotency_key=key)['contacted_at']==contacted['contacted_at']
    assert campaigns.record(second[1],'outcome','retained',str(uuid.uuid4()))['outcome']=='retained'
    assert campaigns.record(first[1],'outcome','churned',str(uuid.uuid4()))['outcome']=='churned'
    # Even an old simulated assignment cannot enter effectiveness follow-up.
    with admin.cursor() as cursor:
        cursor.execute("UPDATE campaign_assignments SET assigned_at=now()-interval '40 days' WHERE campaign_id=%s AND simulated",(fixture,))
    report = campaigns.overview()
    assert sum(row['assigned'] for row in report['summary'])==2
    assert sum(row['mature'] for row in report['summary'])==0
    assert sum(row['simulated'] for row in report['summary'])==1
    with admin.cursor() as cursor:
        cursor.execute("SELECT bool_and((payload->>'simulated')::boolean) FROM campaign_events WHERE campaign_id=%s AND customer_id=%s",(fixture,second[1]))
        assert cursor.fetchone()[0] is True
    print('PASS: limited-role writes, immutable randomized assignment, blocked control contact, contact idempotency, outcomes and immature follow-up')
finally:
    with admin.cursor() as cursor:
        cursor.execute('DELETE FROM campaign_events WHERE campaign_id=%s',(fixture,))
        cursor.execute('DELETE FROM campaign_assignments WHERE campaign_id=%s',(fixture,))
        cursor.execute('DELETE FROM retention_campaigns WHERE campaign_id=%s',(fixture,))
    admin.close()
