"""Budgeted multi-action planning, fair baselines and persistent simulated experiments."""
import hashlib
import json
import math
import uuid
from datetime import datetime, timezone
import numpy as np
import psycopg2
from psycopg2.extras import RealDictCursor
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
from app.config import DSN, FEATURES
from app import uplift


def options(body):
    def numeric(key,default,low,high,integer=False):
        value=body.get(key,default)
        if isinstance(value,bool):raise ValueError('Paramètre invalide.')
        value=float(value)
        if not math.isfinite(value) or not low<=value<=high or integer and value!=int(value):
            raise ValueError(f'Valeur invalide : {key}.')
        return int(value) if integer else value
    return {'budget':numeric('budget',5000,0,1000000),'capacity':numeric('capacity',100,0,500,True),
            'months':numeric('months',6,1,24,True),'margin':numeric('margin',.7,.01,1)}


def optimize(candidates,budget,capacity):
    """Multiple-choice knapsack. Integer cents reserve full action cost."""
    eligible=[row for row in candidates if row['net_value']>0 and row['cost']<=budget]
    if not eligible or capacity==0:return [],{'method':'MILP','status':'empty','optimal':True}
    customers=sorted({row['customer_id'] for row in eligible}); index={c:i for i,c in enumerate(customers)}
    n=len(eligible);m=len(customers)
    costs=np.array([round(row['cost']*100) for row in eligible])
    matrix=coo_matrix((np.concatenate([np.ones(n),costs,np.ones(n)]),
                      (np.concatenate([[index[row['customer_id']] for row in eligible],np.full(n,m),np.full(n,m+1)]),np.tile(np.arange(n),3))),shape=(m+2,n)).tocsc()
    result=milp(-np.array([row['net_value'] for row in eligible]),integrality=np.ones(n),bounds=Bounds(0,1),
                constraints=LinearConstraint(matrix,np.full(m+2,-np.inf),np.r_[np.ones(m),math.floor(budget*100+1e-6),capacity]),
                options={'time_limit':6,'mip_rel_gap':.001})
    selected=[row for i,row in enumerate(eligible) if result.x is not None and result.x[i]>.5]
    groups={customer:[] for customer in customers}
    for row in eligible:groups[row['customer_id']].append(row)
    fallbacks=[ordered_plan(groups,sorted(customers,key=lambda customer:-max(row['net_value']/(row['cost'] if ratio else 1) for row in groups[customer])),budget,capacity) for ratio in [False,True]]
    fallback=max(fallbacks,key=lambda items:sum(row['net_value'] for row in items))
    used_fallback=sum(row['net_value'] for row in fallback)>sum(row['net_value'] for row in selected)+1e-6
    if used_fallback:selected=fallback
    # Never publish an infeasible solver incumbent.
    assert len({r['customer_id'] for r in selected})==len(selected)<=capacity
    assert sum(round(r['cost']*100) for r in selected)<=math.floor(budget*100+1e-6)
    return sorted(selected,key=lambda row:(-row['net_value'],row['customer_id'])),{
        'method':'MILP / HiGHS' if not used_fallback else 'Solution gloutonne réalisable après limite du solveur','status':int(result.status),'optimal':result.status==0 and not used_fallback,
        'relative_gap':float(result.mip_gap) if result.x is not None and hasattr(result,'mip_gap') else None,
        'note':'Tolérance relative 0,1 %. Limite de calcul 6 secondes; une solution limitée en temps n’est pas présentée comme optimale.'}


def summarize(rows):
    return {'contacts':len(rows),'cost':round(sum(row['cost'] for row in rows),2),
            'expected_retained':sum(row['uplift'] for row in rows),
            'gross_value':sum(row['gross_value'] for row in rows),'net_value':sum(row['net_value'] for row in rows)}


def ordered_plan(groups,order,budget,capacity):
    result=[];spent=0
    for customer in order:
        if len(result)>=capacity:break
        affordable=[row for row in groups[customer] if row['net_value']>0 and round((spent+row['cost'])*100)<=math.floor(budget*100+1e-6)]
        if affordable:
            best=max(affordable,key=lambda row:row['net_value']);result.append(best);spent+=best['cost']
    return result


def portfolio():
    with psycopg2.connect(DSN) as connection,connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute('SELECT DISTINCT ON (customer_id) snapshot_id,customer_id,monthly_fee,churn_probability,raw_probability,model_version,features FROM predictions ORDER BY customer_id,observation_date DESC,scored_at DESC,snapshot_id DESC')
        rows=[dict(row) for row in cursor.fetchall()]
        # A held-out control in the existing pilot must not receive a second treatment.
        cursor.execute("SELECT customer_id FROM campaign_assignments")
        blocked={row['customer_id'] for row in cursor.fetchall()}
        cursor.execute('SELECT DISTINCT item->>\'customer_id\' AS customer_id FROM decision_runs, jsonb_array_elements(result->\'rows\') item')
        blocked.update(row['customer_id'] for row in cursor.fetchall())
    return [row for row in rows if row['customer_id'] not in blocked],len(blocked)


def build(body):
    params=options(body);meta=uplift.metadata()
    if not meta:raise ValueError('Le modèle uplift doit d’abord être entraîné.')
    rows,excluded=portfolio()
    if not rows:raise ValueError('Aucun client éligible.')
    predictions=uplift.predict([row['features'] for row in rows],meta['version'])
    candidates=[];groups={};recommendations=[]
    for index,row in enumerate(rows):
        items=[]
        for action_index,action in enumerate(uplift.ACTIONS[1:],start=1):
            delta=float(predictions[index,action_index]-predictions[index,0]);cost=uplift.action_cost(action,row['monthly_fee'])
            gross=delta*row['monthly_fee']*params['margin']*params['months']
            item={**{key:row[key] for key in ['snapshot_id','customer_id','monthly_fee','churn_probability','model_version']},
                  'action':action,'action_label':uplift.LABELS[action],'cost':cost,'uplift':delta,'gross_value':gross,'net_value':gross-cost,
                  'retention_without_action':float(predictions[index,0]),'retention_with_action':float(predictions[index,action_index]),'features':row['features']}
            items.append(item);candidates.append(item)
        groups[row['customer_id']]=items
        best=max(items,key=lambda item:item['net_value'])
        recommendations.append(best if best['net_value']>0 else {**best,'action':'none','action_label':uplift.LABELS['none'],'cost':0,'uplift':0,'gross_value':0,'net_value':0,'retention_with_action':best['retention_without_action']})
    selected,solver=optimize(candidates,params['budget'],params['capacity'])
    risk_order=[row['customer_id'] for row in sorted(rows,key=lambda row:(-row['churn_probability'],-(row['raw_probability'] or 0),row['customer_id']))]
    risk=summarize(ordered_plan(groups,risk_order,params['budget'],params['capacity']))
    rng=np.random.default_rng(20261212);keys=sorted(groups)
    random_metrics=[summarize(ordered_plan(groups,rng.permutation(keys),params['budget'],params['capacity'])) for _ in range(100)]
    random_mean={key:float(np.mean([item[key] for item in random_metrics])) for key in random_metrics[0]}
    random_mean.update(net_p10=float(np.quantile([item['net_value'] for item in random_metrics],.1)),net_p90=float(np.quantile([item['net_value'] for item in random_metrics],.9)),trials=100,seed=20261212)
    selected_ids={row['customer_id'] for row in selected}
    frozen_inputs=[{**row,'uplift_probabilities':predictions[index].tolist()} for index,row in enumerate(rows)]
    portfolio_hash=hashlib.sha256(json.dumps(frozen_inputs,sort_keys=True,default=str).encode()).hexdigest()
    plan={'id':str(uuid.uuid4()),'created_at':datetime.now(timezone.utc).isoformat(),'synthetic':True,'params':params,
          'uplift_version':meta['version'],'portfolio_hash':portfolio_hash,'eligible_customers':len(rows),'excluded_customers':excluded,
          'selected':selected,'summary':summarize(selected),'risk_only':risk,'random':random_mean,'solver':solver,
          'no_action_count':sum(row['action']=='none' for row in recommendations),
          'recommendations':sorted([dict(row,selected=row['customer_id'] in selected_ids) for row in recommendations],key=lambda row:(-row['net_value'],row['customer_id']))[:200],
          'comparison_note':'Même population, budget, capacité, coûts et modèle. Risque seul : ordre par churn, meilleure action positive abordable. Aléatoire : 100 ordres tirés avec graine fixe. Les gains sont des estimations du modèle simulé, pas des résultats réels.'}
    with psycopg2.connect(DSN) as connection,connection.cursor() as cursor:
        cursor.execute('INSERT INTO decision_plans(plan_id,data,input_snapshot) VALUES (%s,%s::jsonb,%s::jsonb)',(plan['id'],json.dumps(plan),json.dumps(frozen_inputs,default=str)))
    return plan


def state():
    with psycopg2.connect(DSN) as connection,connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute('SELECT data FROM decision_plans ORDER BY created_at DESC LIMIT 1');latest=cursor.fetchone()
        cursor.execute('SELECT result FROM decision_runs ORDER BY created_at DESC LIMIT 1');run=cursor.fetchone()
    return {'model':uplift.metadata(),'plan':latest['data'] if latest else None,'run':run['result'] if run else None,
            'actions':[{'id':a,'label':uplift.LABELS[a]} for a in uplift.ACTIONS]}


def client(snapshot_id):
    if not isinstance(snapshot_id,str) or len(snapshot_id)>120:raise ValueError('Observation invalide.')
    meta=uplift.metadata()
    if not meta:return {'pending':True}
    with psycopg2.connect(DSN) as connection,connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute('SELECT customer_id,monthly_fee,features FROM predictions WHERE snapshot_id=%s',(snapshot_id,));row=cursor.fetchone()
    if not row:raise ValueError('Observation non publiée.')
    probabilities=uplift.predict([row['features']],meta['version'])[0];items=[]
    for index,action in enumerate(uplift.ACTIONS):
        delta=float(probabilities[index]-probabilities[0]);cost=uplift.action_cost(action,row['monthly_fee'])
        items.append({'action':action,'label':uplift.LABELS[action],'uplift':delta,'cost':cost,'net_value':delta*row['monthly_fee']*.7*6-cost})
    return {'recommended':max(items,key=lambda item:item['net_value']),'options':items,'synthetic':True,'months':6,'margin':.7,'version':meta['version']}


def run(plan_id):
    if not isinstance(plan_id,str):raise ValueError('Identifiant du plan requis.')
    plan_id=str(uuid.UUID(plan_id))
    with psycopg2.connect(DSN) as connection,connection.cursor(cursor_factory=RealDictCursor) as cursor:
        cursor.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s,0))',(plan_id,))
        cursor.execute('SELECT data FROM decision_plans WHERE plan_id=%s',(plan_id,));stored=cursor.fetchone()
        if not stored:raise ValueError('Plan introuvable.')
        cursor.execute('SELECT result FROM decision_runs WHERE plan_id=%s',(plan_id,));prior=cursor.fetchone()
        if prior:return prior['result']
        plan=stored['data']
        if not plan['selected']:raise ValueError('Ce plan ne contient aucun contact.')
        # Serialize experiment enrollment to prevent the same customer entering two concurrent runs.
        cursor.execute('SELECT pg_advisory_xact_lock(731904)')
        cursor.execute("SELECT DISTINCT item->>'customer_id' AS customer_id FROM decision_runs,jsonb_array_elements(result->'rows') item")
        existing={row['customer_id'] for row in cursor.fetchall()}
        cursor.execute("SELECT customer_id FROM campaign_assignments")
        existing.update(row['customer_id'] for row in cursor.fetchall())
        if any(row['customer_id'] in existing for row in plan['selected']):
            raise ValueError('Un client est déjà dans une expérience : reconstruisez le plan.')
        rng=np.random.default_rng(int(hashlib.sha256(plan_id.encode()).hexdigest()[:16],16))
        result_rows=[]
        for row in plan['selected']:
            control=bool(rng.random()<.2);action='none' if control else row['action']
            probability=uplift.potential_retention([row['features']])[0,uplift.ACTIONS.index(action)]
            result_rows.append({'customer_id':row['customer_id'],'snapshot_id':row['snapshot_id'],'arm':'control' if control else 'treatment',
                                'planned_action':row['action'],'action':action,'action_label':uplift.LABELS[action],
                                'cost':0 if control else row['cost'],'outcome':'retained' if rng.random()<probability else 'churned',
                                'simulated':True,'contacted':not control})
        groups={arm:[row for row in result_rows if row['arm']==arm] for arm in ['treatment','control']}
        counts={arm:{'n':len(items),'retained':sum(item['outcome']=='retained' for item in items)} for arm,items in groups.items()}
        rates={arm:counts[arm]['retained']/counts[arm]['n'] if counts[arm]['n'] else None for arm in counts}
        difference=rates['treatment']-rates['control'] if all(value is not None for value in rates.values()) else None
        # Newcombe-style conservative difference interval from Wilson arm intervals.
        intervals={}
        for arm in counts:
            n=counts[arm]['n'];p=rates[arm]
            if not n:intervals[arm]=[0.,1.];continue
            z=1.96;center=(p+z*z/(2*n))/(1+z*z/n);half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
            intervals[arm]=[max(0.,center-half),min(1.,center+half)]
        result={'id':str(uuid.uuid4()),'plan_id':plan_id,'synthetic':True,'created_at':datetime.now(timezone.utc).isoformat(),
                'horizon':'Résultats simulés à J+30, générés maintenant; aucun suivi réel mature.',
                'rows':result_rows,'groups':counts,'retention_rates':rates,'difference':difference,
                'difference_interval':[intervals['treatment'][0]-intervals['control'][1],intervals['treatment'][1]-intervals['control'][0]] if difference is not None else None,
                'cost':round(sum(row['cost'] for row in result_rows),2),'note':'Assignation indépendante 80/20 avant résultat. Un petit échantillon donne une forte incertitude; ces résultats simulés ne démontrent aucun bénéfice réel.'}
        cursor.execute('INSERT INTO decision_runs(run_id,plan_id,result) VALUES (%s,%s,%s::jsonb)',(result['id'],plan_id,json.dumps(result)))
    return result
