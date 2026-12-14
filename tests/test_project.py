import ast
import json
import unittest
from pathlib import Path


class ProjectTests(unittest.TestCase):
    def test_python_sources_parse(self):
        for folder in ["app", "dags", "tests", "infra/connect"]:
            for source in Path(folder).glob("*.py"):
                ast.parse(source.read_text(encoding="utf-8"), filename=str(source))

    def test_catalog_lineage_and_monitoring_json(self):
        catalog = json.loads(Path("docs/catalog.json").read_text(encoding="utf-8"))
        self.assertEqual({row["layer"] for row in catalog}, {"source", "Bronze", "Silver", "Gold"})
        for row in catalog:
            self.assertTrue(row["owner"])
            self.assertGreater(row["retention_policy_days"], 0)
        dashboard = json.loads(Path("infra/grafana/dashboards/retention.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(dashboard["panels"]), 5)

