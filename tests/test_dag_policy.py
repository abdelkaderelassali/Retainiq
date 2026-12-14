import json
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
try:
    from retention import should_train
except ModuleNotFoundError:
    raise unittest.SkipTest('Run in the Airflow image with dags on PYTHONPATH')


class DriftGateTests(unittest.TestCase):
    def context(self):
        return {'dag_run':SimpleNamespace(external_trigger=False),
                'prev_data_interval_start_success':datetime(2026,12,12,8),
                'logical_date':datetime(2026,12,12,10,15)}

    def test_drift_signal_requests_training(self):
        for expected in [False,True]:
            response = MagicMock()
            response.__enter__.return_value.read.return_value = json.dumps({'retrain_recommended':expected}).encode()
            with patch('retention.urllib.request.urlopen',return_value=response):
                self.assertEqual(should_train(**self.context()),expected)

    def test_manual_first_and_daily_runs_still_train(self):
        context = self.context();context['dag_run'].external_trigger=True
        self.assertTrue(should_train(**context))
        context = self.context();context['prev_data_interval_start_success']=None
        self.assertTrue(should_train(**context))
        context = self.context();context['logical_date']=datetime(2026,12,12,0,0)
        self.assertTrue(should_train(**context))

