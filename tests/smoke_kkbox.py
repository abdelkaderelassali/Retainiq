import csv
import tempfile
from pathlib import Path
from app.spark import session
from app.kkbox import prepare

directory=Path(tempfile.mkdtemp(prefix='kkbox-fixture-'))
def write(name,rows):
    path=directory/name
    with path.open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    return str(path)
transactions=write('transactions.csv',[
    dict(msno='fixture-a',transaction_date='20170120',membership_expire_date='20170220',payment_plan_days=30,actual_amount_paid=100,is_auto_renew=1,is_cancel=0),
    dict(msno='fixture-a',transaction_date='20170210',membership_expire_date='20170320',payment_plan_days=30,actual_amount_paid=9999,is_auto_renew=0,is_cancel=1),
])
members=write('members.csv',[dict(msno='fixture-a',registration_init_time='20160101')])
logs=write('logs.csv',[
    dict(msno='fixture-a',date='20170120',total_secs=100,num_unq=3),
    dict(msno='fixture-a',date='20170210',total_secs=9999,num_unq=99),
])
labels=write('labels.csv',[dict(msno='fixture-a',is_churn=1)])
spark=session('kkbox-fixture-validation')
try:
    output=str(directory/'cohort')
    report=prepare(spark,transactions,members,logs,labels,'2017-01-31','2017-02','2017-04-01',output)
    row=spark.read.format('delta').load(output).first()
    assert report['rows']==1
    assert row.monthly_equivalent_fee==100
    assert row.listen_seconds_30d==100
    assert str(row.expiry)=='2017-02-20'
    assert str(row.label_available_date)=='2017-03-22'
    assert row.target_churn_after_expiry==1
    assert 'support_tickets_30d' not in report['features']
    try:
        prepare(spark,transactions,members,logs,labels,'2017-01-31','2017-02','2017-02-01',str(directory/'too-early'))
        raise AssertionError('Premature labels accepted')
    except ValueError:
        pass
    print('PASS: KKBox fixture excludes future transactions/activity, preserves the distinct target and expiry-based maturity, and invents no unavailable features')
finally:
    spark.stop()
