"""Remove only the two explicitly recorded preview-only browser fixtures."""
import json
import uuid
from pathlib import Path
import psycopg2
from app.config import DSN

ids=[str(uuid.UUID(value)) for value in json.loads(Path('/artifacts/decision-browser-fixtures.json').read_text())['plan_ids']]
with psycopg2.connect(DSN) as connection,connection.cursor() as cursor:
    for identifier in ids:
        cursor.execute('SELECT data FROM decision_plans WHERE plan_id=%s',(identifier,));row=cursor.fetchone()
        if not row:continue
        assert (row[0]['params']['budget'],row[0]['params']['capacity']) in [(80,6),(0,0)]
        cursor.execute('SELECT count(*) FROM decision_runs WHERE plan_id=%s',(identifier,));assert cursor.fetchone()[0]==0
        cursor.execute('DELETE FROM decision_plans WHERE plan_id=%s',(identifier,))
print(f'Cleaned {len(ids)} preview-only browser fixtures; saved demo campaign preserved.')
