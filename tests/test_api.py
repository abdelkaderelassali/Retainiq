import unittest
from unittest.mock import patch

try:
    from app.api import customers, filters, intent, predictions, safe_cell, understand
except ModuleNotFoundError:
    raise unittest.SkipTest("API tests require psycopg2; run in the API container")


class ApiTests(unittest.TestCase):
    def test_french_intents_with_accents(self):
        self.assertEqual(intent("Évolution du churn par cohorte"), "history")
        self.assertEqual(intent("Quels clients risquent de partir ?"), "retention")
        self.assertEqual(intent("Comparer le risque par offre"), "plans")
        self.assertEqual(intent("Risque par région"), "regions")
        self.assertEqual(intent("Précision du modèle"), "model")
        with self.assertRaises(ValueError):
            intent("Écris un poème")

    def test_questions_with_filters_customers_and_negation(self):
        plans, regions = ("Essential", "Plus", "Premium"), ("Casablanca", "Rabat", "Marrakech", "Tangier")
        ask = lambda question: understand(question, plans, regions)
        self.assertEqual(ask("Quel est le risque à Rabat ?"), ("retention", {"region": "Rabat"}))
        self.assertEqual(ask("Combien de clients Premium à risque ?"), ("retention", {"plan": "Premium"}))
        self.assertEqual(ask("Clients Plus à Tanger"), ("retention", {"plan": "Plus", "region": "Tangier"}))
        self.assertEqual(ask("Montre-moi le client L000000164"), ("customer", {"customer_id": "L000000164"}))
        self.assertEqual(ask("client l164"), ("customer", {"customer_id": "L000000164"}))
        self.assertEqual(ask("Quels clients ne sont pas à risque ?"), ("safe", {}))
        self.assertEqual(ask("Clients Essential les plus fidèles"), ("safe", {"plan": "Essential"}))
        self.assertEqual(ask("Comment évolue le churn dans le temps ?"), ("history", {}))
        self.assertEqual(ask("Quelle région a le plus de churn ?"), ("regions", {}))
        self.assertEqual(ask("Le modèle est-il fiable ?"), ("model", {}))
        self.assertEqual(ask("Quels clients sont le plus à risque ?"), ("retention", {}))
        self.assertEqual(ask("Clients de l'offre plus"), ("retention", {"plan": "Plus"}))
        self.assertEqual(ask("Dans cette offre, quels clients faut-il appeler ?"), ("retention", {}))
        self.assertEqual(ask("Comparer le risque par offre"), ("plans", {}))

    def test_filters_are_bound_parameters(self):
        malicious = "Premium'; DROP TABLE predictions; --"
        sql, values = filters({"plan": [malicious], "positive_only": ["1"]})
        self.assertNotIn(malicious, sql)
        self.assertIn(malicious, values)
        self.assertIn("retention_value > 0", sql)

    def test_invalid_probability_rejected(self):
        for value in ["NaN", "Infinity", "-1", "1.01"]:
            with self.assertRaises(ValueError):
                filters({"min_risk": [value]})

    def test_contact_capacity_bounds(self):
        for value in ["0", "-1", "1001", "oops"]:
            with self.assertRaises(ValueError):
                predictions({"limit": [value]})
        with patch("app.api.query", return_value=[]) as query:
            predictions({"limit": ["25"], "plan": ["Plus"]})
            self.assertEqual(query.call_args.args[1], ["Plus", 0., 25])

    def test_export_neutralizes_spreadsheet_formulas(self):
        self.assertEqual(safe_cell("=1+1"), "'=1+1")
        self.assertEqual(safe_cell(-2), -2)
        self.assertEqual(safe_cell("Casablanca"), "Casablanca")

    def test_server_pagination_and_search(self):
        with patch("app.api.query", side_effect=[[{"total": 45}], [{"customer_id": "L123"}]]) as query:
            result = customers({"page": ["2"], "page_size": ["20"], "search": ["L123"], "sort": ["value"]})
            self.assertEqual(result["total"], 45)
            self.assertEqual(result["page"], 2)
            sql, values = query.call_args.args
            self.assertIn("retention_value DESC", sql)
            self.assertIn("raw_probability DESC NULLS LAST", sql)
            self.assertEqual(values[-2:], [20, 20])
            self.assertNotIn("L123", sql)
            self.assertIn("%L123%", values)

    def test_pagination_and_sort_bounds(self):
        for params in [{"page": ["0"]}, {"page_size": ["25"]}, {"sort": ["risk; DROP TABLE predictions"]}]:
            with self.assertRaises(ValueError):
                customers(params)

