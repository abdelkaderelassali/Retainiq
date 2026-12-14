"""Separate KKBox cohort preparation; never relabels it as synthetic churn_30d.

Requires locally obtained competition files and verified label availability dates.
Official labels are preserved; transaction ambiguity is reported and excluded.
"""
import argparse
import calendar
import json
from datetime import date, timedelta
from pathlib import Path
from pyspark.sql import functions as F
from app.spark import session


def prepare(spark, transactions, members, logs, labels, cutoff, cohort_month, labels_as_of, output):
    year, month = map(int, cohort_month.split('-'))
    month_start = date(year, month, 1)
    month_end = date(year, month, calendar.monthrange(year, month)[1])
    observed = date.fromisoformat(cutoff)
    if observed >= month_start or date.fromisoformat(labels_as_of) < month_end + timedelta(days=30):
        raise ValueError('Cutoff must precede the expiry cohort; labels_as_of must cover its entire 30-day post-expiry window')
    def read(path, required):
        frame = spark.read.option('header',True).csv(path)
        missing = set(required) - set(frame.columns)
        if missing: raise ValueError(f'Missing KKBox fields: {sorted(missing)}')
        return frame
    tx = read(transactions,['msno','transaction_date','membership_expire_date','payment_plan_days','actual_amount_paid','is_auto_renew','is_cancel'])
    tx = tx.withColumn('transaction_date',F.to_date('transaction_date','yyyyMMdd')).withColumn('expiry',F.to_date('membership_expire_date','yyyyMMdd'))
    tx = tx.filter((F.col('transaction_date') <= F.lit(observed)) & F.col('expiry').isNotNull()).dropDuplicates().cache()
    latest_dates = tx.groupBy('msno').agg(F.max('transaction_date').alias('latest_date'))
    latest = tx.join(latest_dates,'msno').filter(F.col('transaction_date')==F.col('latest_date'))
    # No invented same-day transaction ordering. Divergent last-day records are excluded.
    ambiguous = latest.groupBy('msno').count().filter('count > 1').select('msno').cache()
    latest = latest.join(ambiguous,'msno','left_anti').filter(F.col('expiry').between(F.lit(month_start),F.lit(month_end)))
    latest = latest.select('msno','expiry',F.col('payment_plan_days').cast('double').alias('plan_days'),
                           F.col('actual_amount_paid').cast('double').alias('last_amount'),
                           F.col('is_auto_renew').cast('double').alias('auto_renew'),F.col('is_cancel').cast('double').alias('last_cancel'))
    members_frame = read(members,['msno','registration_init_time']).select('msno',F.to_date('registration_init_time','yyyyMMdd').alias('registered'))
    if members_frame.groupBy('msno').count().filter('count > 1').take(1):
        raise ValueError('Duplicate member identifiers require resolution')
    activity = read(logs,['msno','date','total_secs','num_unq']).withColumn('activity_date',F.to_date('date','yyyyMMdd'))
    activity = activity.filter((F.col('activity_date') <= F.lit(observed)) & (F.col('activity_date') >= F.lit(observed-timedelta(days=59))))
    current_start = observed-timedelta(days=29)
    current = F.col('activity_date') >= F.lit(current_start)
    aggregate = activity.groupBy('msno').agg(
        F.sum(F.when(current,F.col('total_secs').cast('double')).otherwise(0)).alias('listen_seconds_30d'),
        F.sum(F.when(~current,F.col('total_secs').cast('double')).otherwise(0)).alias('listen_seconds_previous_30d'),
        F.countDistinct(F.when(current,F.col('activity_date'))).alias('active_days_30d'),
        F.sum(F.when(current,F.col('num_unq').cast('double')).otherwise(0)).alias('unique_tracks_daily_sum_30d'))
    transaction_features = tx.filter(F.col('transaction_date') >= F.lit(current_start)).groupBy('msno').agg(
        F.count('*').alias('transactions_30d'),F.sum(F.col('actual_amount_paid').cast('double')).alias('amount_paid_30d'))
    targets = read(labels,['msno','is_churn']).select('msno',F.col('is_churn').cast('int').alias('target_churn_after_expiry'))
    if targets.filter('target_churn_after_expiry IS NULL OR target_churn_after_expiry NOT IN (0,1)').take(1):
        raise ValueError('Official labels must be binary')
    if targets.groupBy('msno').count().filter('count > 1').take(1):
        raise ValueError('Duplicate official labels')
    result = (latest.join(targets,'msno').join(members_frame,'msno','left').join(aggregate,'msno','left').join(transaction_features,'msno','left')
              .withColumn('observation_date',F.lit(observed)).withColumn('label_available_date',F.date_add('expiry',30))
              .withColumn('tenure_months',F.when(F.col('registered') <= F.lit(observed),F.floor(F.months_between(F.lit(observed),F.col('registered')))))
              .withColumn('monthly_equivalent_fee',F.when(F.col('plan_days')>0,F.col('last_amount')*30/F.col('plan_days')))
              .withColumn('days_to_known_expiry',F.datediff('expiry',F.lit(observed)))
              .withColumn('usage_change',F.when(F.col('listen_seconds_previous_30d')>0,F.col('listen_seconds_30d')/F.col('listen_seconds_previous_30d')-1))
              .withColumn('snapshot_id',F.sha2(F.concat_ws(':','msno',F.lit(cutoff)),256)))
    feature_names = ['tenure_months','monthly_equivalent_fee','plan_days','auto_renew','last_cancel','days_to_known_expiry',
                     'listen_seconds_30d','listen_seconds_previous_30d','active_days_30d','unique_tracks_daily_sum_30d','transactions_30d','amount_paid_30d','usage_change']
    result = result.select('snapshot_id',F.col('msno').alias('customer_id'),'observation_date','expiry','label_available_date','target_churn_after_expiry',*feature_names).cache()
    count = result.count()
    profile = result.agg(*[F.sum(F.col(name).isNull().cast('long')).alias(name) for name in feature_names]).first().asDict()
    result.write.format('delta').mode('errorifexists').save(output)
    metadata = {'dataset':'kkbox','cohort_month':cohort_month,'cutoff':cutoff,'labels_as_of':labels_as_of,'rows':count,
                'source_labels':targets.count(),'ambiguous_last_transaction_users':ambiguous.count(),'missing_features':profile,
                'features':feature_names,'target':'target_churn_after_expiry','target_definition':'official non-renewal within 30 days AFTER membership expiry, not 30 days after the feature cutoff',
                'status':'separate research cohort; not deployed into the synthetic-serving pipeline',
                'assumptions':['No transaction after cutoff enters features','No invented support/payment-failure features',
                               'Same-day divergent latest transactions are excluded','Missing features require training-only imputation',
                               'Multiple mature cohorts and a dataset-specific training profile are required before model comparison',
                               'Activity absence and file coverage must be audited against the source release'],
                'sources':['https://www.kaggle.com/competitions/kkbox-churn-prediction-challenge/data',
                           'https://www.databricks.com/notebooks/churn/1-data-preparation.html']}
    Path(output).mkdir(parents=True,exist_ok=True)
    Path(output,'cohort-contract.json').write_text(json.dumps(metadata,indent=2,default=str))
    result.unpersist();tx.unpersist();ambiguous.unpersist()
    return metadata


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ['transactions','members','logs','labels','cutoff','cohort-month','labels-as-of','output']:
        parser.add_argument('--'+name,required=True)
    args=parser.parse_args()
    spark=session('kkbox-cohort-preparation')
    try: print(json.dumps(prepare(spark,**vars(args)),indent=2))
    finally: spark.stop()
