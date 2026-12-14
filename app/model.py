"""Temporal MLlib comparison with independent calibration and held-out diagnostics."""
import json
import math
import os
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import mlflow
import numpy as np
import pandas as pd
from pyspark.ml import Pipeline, PipelineModel
from pyspark.ml.classification import LogisticRegression, RandomForestClassifier, GBTClassifier
from pyspark.ml.feature import VectorAssembler, StandardScaler
from pyspark.ml.evaluation import BinaryClassificationEvaluator
from pyspark.ml.functions import vector_to_array
from pyspark.sql import functions as F
from app.config import LAKE, FEATURES
from app.ml_diagnostics import calibrate, fit_calibration, reference_distribution
from app.ml_explain import export_pipeline, predict


def probabilities(frame, calibration=None):
    frame = frame.withColumn('raw_probability', vector_to_array('probability')[1]).withColumn('p', F.col('raw_probability'))
    if calibration and calibration.get('method') in ('isotonic','sigmoid'):
        @F.pandas_udf('double')
        def transform(series):
            return pd.Series(calibrate(series.to_numpy(), calibration))
        frame = frame.withColumn('p', transform('p'))
    return frame


def reliability(frame):
    rows = (frame.withColumn('bin', F.least(F.floor(F.col('p') * 10).cast('int'), F.lit(9)))
            .groupBy('bin').agg(F.count('*').alias('count'), F.avg('p').alias('mean_probability'),
                                F.avg('churn_30d').alias('observed_rate')).collect())
    lookup = {row['bin']: row.asDict() for row in rows}
    return [dict(lower=i/10, upper=(i+1)/10, **lookup.get(i, {'bin':i,'count':0,'mean_probability':None,'observed_rate':None})) for i in range(10)]


def evaluate(frame, threshold):
    data = frame.withColumn('pred', (F.col('p') >= threshold).cast('int'))
    row = data.agg(*[F.sum(((F.col('pred') == prediction) & (F.col('churn_30d') == label)).cast('int')).alias(name)
                    for name, prediction, label in [('tp',1,1),('fp',1,0),('fn',0,1),('tn',0,0)]],
                   F.avg(F.pow(F.col('p') - F.col('churn_30d'), 2)).alias('brier')).first().asDict()
    n = sum(row[key] for key in ['tp','fp','fn','tn'])
    precision = row['tp'] / max(row['tp'] + row['fp'], 1)
    recall = row['tp'] / max(row['tp'] + row['fn'], 1)
    row.update(precision=precision, recall=recall, f1=2*precision*recall/max(precision+recall,1e-12))
    for metric, name in [('areaUnderROC','roc_auc'),('areaUnderPR','pr_auc')]:
        row[name] = BinaryClassificationEvaluator(labelCol='churn_30d', rawPredictionCol='p', metricName=metric).evaluate(data)
    k = max(1, math.ceil(n * .1))
    top = data.orderBy(F.desc('p'), F.desc('raw_probability'), 'snapshot_id').limit(k).agg(F.avg('churn_30d').alias('precision')).first()['precision']
    prevalence = (row['tp'] + row['fn']) / n
    curve = reliability(data)
    row.update(precision_at_10pct=top, lift_at_10pct=top/max(prevalence,1e-12), top_k_count=k,
               top_k_fraction=.1, prevalence=prevalence,
               ece=sum(item['count']*abs(item['mean_probability']-item['observed_rate']) for item in curve if item['count'])/n)
    return row


def select_threshold(frame):
    thresholds = [.1,.15,.2,.25,.3,.35,.45,.5,.6,.7]
    expressions = []
    for index, threshold in enumerate(thresholds):
        for name, condition in [('tp',(F.col('p')>=threshold)&(F.col('churn_30d')==1)),
                                ('fp',(F.col('p')>=threshold)&(F.col('churn_30d')==0)),
                                ('fn',(F.col('p')<threshold)&(F.col('churn_30d')==1))]:
            expressions.append(F.sum(condition.cast('int')).alias(f'{name}_{index}'))
    counts = frame.agg(*expressions).first().asDict()
    scores = [2*counts[f'tp_{i}']/max(2*counts[f'tp_{i}']+counts[f'fp_{i}']+counts[f'fn_{i}'],1) for i in range(len(thresholds))]
    return thresholds[max(range(len(thresholds)), key=lambda i:scores[i])]


def numeric_metrics(metrics):
    return {key:float(value) for key,value in metrics.items() if isinstance(value,(int,float))}


def train(spark):
    data = spark.read.format('delta').load(f'{LAKE}/gold/features').filter('label_mature AND churn_30d IS NOT NULL')
    bounds = data.agg(F.min('observation_date'),F.max('observation_date')).first()
    if bounds[0] is None:
        raise ValueError('No mature labels')
    span = (bounds[1]-bounds[0]).days
    val_start = bounds[0]+timedelta(days=int(span*.5))
    test_start = bounds[0]+timedelta(days=int(span*.8))
    train_data = data.filter(F.col('label_available_date')<=F.lit(val_start)).cache()
    validation = data.filter((F.col('observation_date')>=F.lit(val_start))&(F.col('label_available_date')<=F.lit(test_start))).cache()
    test = data.filter(F.col('observation_date')>=F.lit(test_start)).cache()
    counts = {}
    for name,frame in [('train',train_data),('validation',validation),('test',test)]:
        counts[name] = frame.count()
        if counts[name]<20 or frame.select('churn_30d').distinct().count()!=2:
            raise ValueError(f'{name} needs both classes and at least 20 records')
    # All validation labels are mature by test_start. Partition by customer hash so
    # the isotonic fit and its selection/threshold/model decisions are disjoint.
    cal_fit = validation.filter(F.pmod(F.xxhash64('customer_id'),F.lit(2))==0)
    cal_check = validation.filter(F.pmod(F.xxhash64('customer_id'),F.lit(2))==1).cache()
    if cal_fit.count()<100 or cal_check.count()<100:
        raise ValueError('Need at least 100 validation records in each calibration split')
    background_frame = train_data.orderBy(F.xxhash64('snapshot_id'),'snapshot_id').limit(32).cache()
    background = background_frame.orderBy('snapshot_id').select(FEATURES).toPandas().to_numpy()
    mlflow.set_tracking_uri(os.getenv('MLFLOW_TRACKING_URI','http://mlflow:5000'))
    mlflow.set_experiment('subscription-retention')
    candidates = {
        'logistic_regression':LogisticRegression(labelCol='churn_30d',regParam=.05,maxIter=80),
        'random_forest':RandomForestClassifier(labelCol='churn_30d',numTrees=60,maxDepth=6,seed=42),
        'gradient_boosted_trees':GBTClassifier(labelCol='churn_30d',maxIter=40,maxDepth=4,stepSize=.1,seed=42),
    }
    champion, comparisons = None, []
    for name,estimator in candidates.items():
        with mlflow.start_run(run_name=name) as run:
            fitted = Pipeline(stages=[VectorAssembler(inputCols=FEATURES,outputCol='assembled'),
                                      StandardScaler(inputCol='assembled',outputCol='features',withMean=True,withStd=True),estimator]).fit(train_data)
            fit_values = probabilities(fitted.transform(cal_fit)).orderBy(F.xxhash64('snapshot_id')).limit(50000).select('p','churn_30d').toPandas()
            check_raw = probabilities(fitted.transform(cal_check)).cache()
            check_values = check_raw.orderBy(F.xxhash64('snapshot_id')).limit(50000).select('p','churn_30d').toPandas()
            calibration = fit_calibration(fit_values.p,fit_values.churn_30d,check_values.p,check_values.churn_30d)
            check_deployed = probabilities(fitted.transform(cal_check),calibration).cache()
            threshold = select_threshold(check_deployed)
            metrics = evaluate(check_deployed,threshold)
            artifact = export_pipeline(fitted,name,calibration,FEATURES,background)
            spark_raw = np.array([row['p'] for row in probabilities(fitted.transform(background_frame)).orderBy('snapshot_id').select('p').collect()])
            parity_error = float(np.max(np.abs(spark_raw-predict(artifact,background,calibrated=False))))
            if parity_error>1e-8:
                raise ValueError(f'Portable {name} predictor disagrees with Spark: {parity_error}')
            comparison = {'name':name,'run_id':run.info.run_id,'threshold':threshold,'validation':metrics,
                          'calibration':calibration,'portable_parity_max_error':parity_error}
            comparisons.append(comparison)
            mlflow.log_params({'model':name,'features':','.join(FEATURES),'threshold':threshold,
                               'calibration':calibration['method'],'validation_selection':'disjoint customer-hash half',
                               'validation_start':str(val_start),'test_start':str(test_start),**counts})
            mlflow.log_metrics({f'validation_{k}':v for k,v in numeric_metrics(metrics).items()})
            mlflow.log_dict(comparison,'validation-diagnostics.json')
            if champion is None or metrics['pr_auc']>champion['validation']['pr_auc']:
                champion={**comparison,'model':fitted,'artifact':artifact}
            check_raw.unpersist();check_deployed.unpersist()
    test_raw = probabilities(champion['model'].transform(test)).cache()
    test_deployed = probabilities(champion['model'].transform(test),champion['calibration']).cache()
    test_metrics = evaluate(test_deployed,champion['threshold'])
    raw_metrics = evaluate(test_raw,champion['threshold'])
    train_prevalence = train_data.agg(F.avg('churn_30d')).first()[0]
    baseline_brier = test.agg(F.avg(F.pow(F.col('churn_30d')-train_prevalence,2))).first()[0]
    reference = train_data.orderBy(F.xxhash64('snapshot_id')).limit(50000).select(FEATURES).toPandas()
    drift_reference = {name:reference_distribution(reference[name]) for name in FEATURES}
    drift_reference['score'] = reference_distribution(predict(champion['artifact'],reference.to_numpy()))
    version = uuid.uuid4().hex
    path = f'{LAKE}/models/{version}'
    champion['model'].write().save(path)
    Path(f'{path}/portable.json').write_text(json.dumps(champion['artifact']))
    metadata={k:v for k,v in champion.items() if k not in ['model','artifact']}
    metadata.update(version=version,path=path,test=test_metrics,test_raw=raw_metrics,
                    reliability_test_raw=reliability(test_raw),reliability_test=reliability(test_deployed),
                    candidates=comparisons,counts=counts,features=FEATURES,test_prevalence=test_metrics['prevalence'],
                    baseline_brier=baseline_brier,baseline_pr_auc=test_metrics['prevalence'],
                    created_at=datetime.now(timezone.utc).isoformat(),validation_start=str(val_start),test_start=str(test_start),
                    drift_reference=drift_reference,eligible_labeled_count=data.count(),
                    validation_calibration_fit_count=cal_fit.count(),validation_selection_count=cal_check.count(),
                    monetary_unit='u.',dataset='synthetic_subscriptions',top_k_policy='top 10% by deployed probability, then raw probability, then snapshot_id')
    with mlflow.start_run(run_id=champion['run_id']):
        mlflow.log_metrics({f'test_{k}':v for k,v in numeric_metrics(test_metrics).items()})
        mlflow.log_metrics({'baseline_brier':baseline_brier,'raw_test_brier':raw_metrics['brier']})
        mlflow.log_dict(metadata,'evaluation.json')
        mlflow.log_dict(champion['artifact'],'portable-model.json')
        mlflow.spark.log_model(champion['model'],'spark-model')
    target=Path(f'{LAKE}/models/champion.json');temporary=target.with_suffix('.tmp')
    temporary.write_text(json.dumps(metadata,indent=2));temporary.replace(target)
    for frame in [train_data,validation,test,cal_check,background_frame,test_raw,test_deployed]:frame.unpersist()
    return metadata


def score(spark):
    metadata=json.loads(Path(f'{LAKE}/models/champion.json').read_text())
    data=spark.read.format('delta').load(f'{LAKE}/gold/features').filter('churn_30d IS NULL')
    fitted=PipelineModel.load(metadata['path'])
    predicted=probabilities(fitted.transform(data),metadata.get('calibration')).withColumn('churn_probability',F.col('p'))
    predicted=(predicted.withColumn('risk_band',F.when(F.col('p')>=metadata['threshold'],'High').otherwise('Lower'))
               .withColumn('retention_value',F.col('p')*.2*F.col('monthly_fee')*.7*6-10)
               .withColumn('signals',F.concat_ws('; ',
                  F.when(F.col('payment_failures_30d')>0,'Failed payment: billing assistance'),
                  F.when(F.col('usage_change')<-.25,'Declining usage: onboarding support'),
                  F.when(F.col('days_since_login')>14,'Inactive: check in'),
                  F.when(F.col('support_tickets_30d')>=3,'Repeated support: review issues')))
               .withColumn('model_version',F.lit(metadata['version']))
               .withColumn('features',F.to_json(F.struct(*FEATURES))))
    columns=['snapshot_id','customer_id','observation_date','plan','region','monthly_fee','churn_probability','raw_probability','risk_band','retention_value','signals','model_version','features']
    predicted.select(columns).write.format('delta').mode('overwrite').option('overwriteSchema','true').save(f'{LAKE}/gold/predictions')
    from app.drift import run as monitor_drift
    monitor_drift(spark)
