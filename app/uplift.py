"""Multi-arm T-learner fitted only to factual outcomes of a synthetic randomized trial."""
import json
import os
import random
import uuid
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
import joblib
import numpy as np
from scipy.special import expit, logit
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import brier_score_loss
from threadpoolctl import threadpool_limits
from app.config import FEATURES, LAKE
from app.generate import make_snapshot
from app.domain import churn_probability

ACTIONS = ['none','billing','support','discount']
LABELS = {'none':'Ne rien faire','billing':'Assistance facturation','support':'Appel de support','discount':'Remise de 20 % sur 3 mois'}


def potential_retention(rows):
    """Declared simulation assumptions, never used as training targets or serving predictions."""
    baseline = np.array([churn_probability(row) for row in rows])
    failed=np.array([row['payment_failures_30d']>0 for row in rows])
    support=np.array([row['support_tickets_30d']>=3 for row in rows])
    decline=np.array([row['usage_change']<-.25 for row in rows])
    price=np.array([row['monthly_fee']>=55 and row['contract_months']==1 for row in rows])
    # Non-relevant contacts can annoy subscribers: negative effects are intentional.
    effects=[np.zeros(len(rows)), np.where(failed,2.8,-.35),
             np.where(support,2.3,0)+np.where(decline,.9,0)-np.where(~support & ~decline,.45,0),
             np.where(price,3.0,-.3)]
    return np.column_stack([1-expit(logit(baseline)-effect) for effect in effects])


def action_cost(action, fee):
    return {'none':0.,'billing':8.,'support':18.,'discount':round(5.+float(fee)*.2*3,2)}[action]


def train(count=60000, seed=812):
    rng=np.random.default_rng(seed); source=random.Random(seed)
    rows=[make_snapshot(source,i,date(2026,1,1),historical=False) for i in range(count)]
    x=np.array([[row[name] for name in FEATURES] for row in rows])
    truth=potential_retention(rows)
    arms=rng.integers(0,4,count)  # Independent of features; known propensity 0.25.
    factual=rng.binomial(1,truth[np.arange(count),arms])
    split=int(count*.8); models=[]; diagnostics=[]
    with threadpool_limits(limits=2):
        for index,action in enumerate(ACTIONS):
            mask=arms[:split]==index
            model=HistGradientBoostingClassifier(max_iter=120,max_leaf_nodes=15,min_samples_leaf=80,l2_regularization=5,random_state=seed,early_stopping=False)
            model.fit(x[:split][mask],factual[:split][mask]); models.append(model)
            check=arms[split:]==index
            p=model.predict_proba(x[split:][check])[:,1]
            diagnostics.append({'action':action,'train_count':int(mask.sum()),'test_count':int(check.sum()),'factual_test_brier':float(brier_score_loss(factual[split:][check],p))})
        predicted=np.column_stack([model.predict_proba(x[split:])[:,1] for model in models])
    uplifts=predicted[:,1:]-predicted[:,[0]]
    actual=truth[split:,1:]-truth[split:,[0]]
    fees=x[split:,FEATURES.index('monthly_fee')]
    costs=np.column_stack([[action_cost(a,fee) for fee in fees] for a in ACTIONS])
    values=(predicted-predicted[:,[0]])*fees[:,None]*.7*6-costs
    policy=np.argmax(values,axis=1)
    oracle_values=(truth[split:]-truth[split:,[0]])*fees[:,None]*.7*6-costs
    version=uuid.uuid4().hex; folder=Path(f'{LAKE}/models/uplift/{version}'); folder.mkdir(parents=True)
    artifact={'models':models,'version':version,'features':FEATURES}
    metadata={'version':version,'synthetic':True,'method':'multi-arm T-learner / histogram gradient boosting',
              'created_at':datetime.now(timezone.utc).isoformat(),'seed':seed,'rows':count,'train_count':split,'test_count':count-split,
              'randomization':'four equally randomized arms, propensity 0.25; one factual outcome per customer',
              'outcome':'retained at simulated day 30','diagnostics':diagnostics,
              'oracle_uplift_rmse':float(np.sqrt(np.mean((uplifts-actual)**2))),
              'oracle_policy_net_per_client':float(oracle_values[np.arange(len(policy)),policy].mean()),
              'oracle_best_net_per_client':float(oracle_values.max(axis=1).mean()),
              'note':'Effets appris sur une expérience entièrement simulée. Les contrefactuels connus servent uniquement à évaluer le simulateur sur le test; aucun effet réel n’est établi.'}
    joblib.dump(artifact,folder/'model.joblib')
    np.savez_compressed(folder/'randomized-trial.npz',features=x,assigned_action=arms,factual_retention=factual,train_count=split)
    # Counterfactual truth stays outside the training artifact; only factual labels are stored.
    import mlflow
    mlflow.set_tracking_uri(os.getenv('MLFLOW_TRACKING_URI','http://mlflow:5000'))
    mlflow.set_experiment('retention-uplift-synthetic')
    with mlflow.start_run(run_name='four-arm-t-learner') as run:
        metadata['mlflow_run_id']=run.info.run_id
        mlflow.log_params({'version':version,'seed':seed,'rows':count,'train_count':split,'actions':','.join(ACTIONS),'synthetic':True,'propensity':.25})
        mlflow.log_metrics({**{key:metadata[key] for key in ['oracle_uplift_rmse','oracle_policy_net_per_client','oracle_best_net_per_client']},
                            **{f"factual_test_brier_{row['action']}":row['factual_test_brier'] for row in diagnostics}})
        (folder/'evaluation.json').write_text(json.dumps(metadata,indent=2))
        for filename in ['evaluation.json','model.joblib','randomized-trial.npz']:
            mlflow.log_artifact(str(folder/filename),'uplift')
    target=Path(f'{LAKE}/models/uplift/champion.json');temp=target.with_suffix('.tmp')
    temp.write_text(json.dumps(metadata,indent=2));temp.replace(target)
    print(json.dumps(metadata,indent=2));return metadata


def metadata():
    target=Path(f'{LAKE}/models/uplift/champion.json')
    return json.loads(target.read_text()) if target.exists() else None


@lru_cache(maxsize=2)
def load(version):
    if len(version)!=32 or any(c not in '0123456789abcdef' for c in version):
        raise ValueError('Version uplift invalide.')
    return joblib.load(f'{LAKE}/models/uplift/{version}/model.joblib')


def predict(rows, version):
    artifact=load(version)
    x=np.array([[row[name] for name in FEATURES] for row in rows],dtype=float)
    with threadpool_limits(limits=2):
        return np.column_stack([model.predict_proba(x)[:,1] for model in artifact['models']])


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--if-missing',action='store_true')
    args=parser.parse_args()
    if args.if_missing and metadata():
        print('Existing synthetic uplift model retained: '+metadata()['version'])
    else:
        train()
