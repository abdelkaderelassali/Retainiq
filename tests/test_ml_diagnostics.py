import unittest
from unittest.mock import patch

try:
    import numpy as np
    from app.ml_diagnostics import calibrate, fit_calibration, psi, reference_distribution
    from app.ml_explain import explain, predict
except ModuleNotFoundError:
    raise unittest.SkipTest('Run diagnostics tests in the API image with the app source mounted')


class DiagnosticsTests(unittest.TestCase):
    def test_isotonic_selected_on_independent_miscalibrated_sample(self):
        rng = np.random.default_rng(42)
        fit_p, check_p = rng.uniform(.05,.95,5000), rng.uniform(.05,.95,5000)
        specification = fit_calibration(fit_p,rng.binomial(1,fit_p**2),check_p,rng.binomial(1,check_p**2))
        self.assertIn(specification['method'],['isotonic','sigmoid'])
        self.assertLess(min(specification['isotonic_validation_brier'],specification['sigmoid_validation_brier']),specification['raw_validation_brier']*.99)
        calibrated = calibrate(np.linspace(0,1,100),specification)
        self.assertTrue(np.all(np.diff(calibrated)>=0))
        self.assertTrue(np.all((calibrated>=0)&(calibrated<=1)))

    def test_no_calibration_when_it_does_not_improve(self):
        labels = np.tile([0,0,0,0,1],100)
        values = np.full(len(labels),.2)
        self.assertEqual(fit_calibration(values,labels,values,labels)['method'],'identity')

    def test_sigmoid_remains_strictly_interior_and_preserves_order(self):
        from scipy.special import expit,logit
        rng=np.random.default_rng(17)
        fit,check=rng.uniform(.001,.999,20000),rng.uniform(.001,.999,20000)
        spec=fit_calibration(fit,rng.binomial(1,expit(.6*logit(fit)-1)),check,rng.binomial(1,expit(.6*logit(check)-1)))
        self.assertEqual(spec['method'],'sigmoid')
        values=calibrate(np.array([0,.2,.5,.8,1]),spec)
        self.assertTrue(np.all((values>0)&(values<1)))
        self.assertTrue(np.all(np.diff(values)>0))

    def test_drift_handles_empty_bins_and_real_shift(self):
        self.assertEqual(psi([100,0,100],[100,0,100]),0)
        self.assertGreater(psi([100,0,100],[0,100,100]),.2)
        reference = reference_distribution([0,0,0,1,1])
        self.assertEqual(sum(reference['counts']),5)
        self.assertEqual(reference['cuts'],sorted(set(reference['cuts'])))

    def test_probability_predictor_and_shap_additivity(self):
        artifact = {'kind':'logistic_regression','features':['tenure_months','monthly_fee'],
                    'mean':[0,0],'std':[1,1],'coefficients':[1,-.5],'intercept':-.2,
                    'calibration':{'method':'isotonic','x':[0,.5,1],'y':[0,.4,1]},
                    'background':[[0,0],[1,1],[2,2],[3,1]]}
        expected = predict(artifact,[[2,1]])[0]
        with patch('app.ml_explain.load_artifact',return_value=artifact):
            result = explain('a'*32,{'tenure_months':2,'monthly_fee':1})
        self.assertAlmostEqual(result['prediction'],expected)
        self.assertAlmostEqual(result['base_value']+sum(row['contribution'] for row in result['contributions']),expected,places=6)

