import itertools
import unittest
try:
    import numpy as np
    from app.decision import optimize, options, ordered_plan
    from app.uplift import potential_retention, action_cost
except ModuleNotFoundError:
    raise unittest.SkipTest('Decision tests require the API image dependencies')
from app.generate import make_snapshot
import random
from datetime import date


class DecisionTests(unittest.TestCase):
    def test_multiple_choice_budget_and_capacity_against_enumeration(self):
        items=[{'customer_id':'A','action':'billing','cost':8,'net_value':12},
               {'customer_id':'A','action':'support','cost':18,'net_value':20},
               {'customer_id':'B','action':'billing','cost':8,'net_value':14},
               {'customer_id':'C','action':'discount','cost':12.55,'net_value':18},
               {'customer_id':'D','action':'billing','cost':8,'net_value':-1}]
        for budget,capacity in [(16,2),(20.55,2),(100,1),(0,100),(100,0)]:
            selected,_=optimize(items,budget,capacity)
            feasible=[combo for size in range(1+len(items)) for combo in itertools.combinations(items,size)
                      if len(combo)<=capacity and len({x['customer_id'] for x in combo})==len(combo) and sum(x['cost'] for x in combo)<=budget+1e-8]
            self.assertAlmostEqual(sum(x['net_value'] for x in selected),max(sum(x['net_value'] for x in combo) for combo in feasible))

    def test_cost_reserves_entire_discount_and_inputs_reject_nan(self):
        self.assertEqual(action_cost('discount',60),41)
        for body in [{'budget':'NaN'},{'budget':-1},{'capacity':1.5},{'capacity':501},{'margin':0},{'months':True}]:
            with self.assertRaises((ValueError,TypeError)):options(body)

    def test_simulator_contains_relevant_benefits_and_harm(self):
        row=make_snapshot(random.Random(7),0,date(2026,1,1),False)
        row.update(payment_failures_30d=1,support_tickets_30d=0,usage_change=.2,monthly_fee=80,contract_months=1)
        rates=potential_retention([row])[0]
        self.assertGreater(rates[1],rates[0]);self.assertGreater(rates[3],rates[0]);self.assertLess(rates[2],rates[0])
        self.assertTrue(np.all((rates>0)&(rates<1)))

    def test_baseline_can_choose_affordable_alternative(self):
        groups={'A':[{'cost':20,'net_value':30},{'cost':8,'net_value':15}],'B':[{'cost':8,'net_value':14}]}
        rows=ordered_plan(groups,['A','B'],16,2)
        self.assertEqual(len(rows),2);self.assertEqual(sum(x['cost'] for x in rows),16)
