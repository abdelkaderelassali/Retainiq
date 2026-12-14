"""Pure business rules, also used by the generator and unit tests."""
import math
from datetime import date, timedelta


def sigmoid(value):
    return 1 / (1 + math.exp(-value))


def churn_probability(row):
    return sigmoid(-1.5 - .045 * row["tenure_months"]
                   - .018 * row["sessions_30d"] - 2.0 * row["usage_change"]
                   + .42 * row["support_tickets_30d"]
                   + .85 * row["payment_failures_30d"]
                   + .085 * row["days_since_login"]
                   - .055 * row["contract_months"] - .5 * row["auto_renew"])


def risk_signals(row):
    signals = []
    if row["payment_failures_30d"] > 0:
        signals.append("Failed payments: offer billing assistance")
    if row["usage_change"] < -.25:
        signals.append("Usage declined: offer onboarding support")
    if row["days_since_login"] > 14:
        signals.append("Inactive for over two weeks: check in")
    if row["support_tickets_30d"] >= 3:
        signals.append("Repeated support requests: review service issues")
    return signals or ["No rule-based signal; review account context"]


def retention_value(probability, monthly_fee, success_rate=.2, margin=.7, months=6, cost=10):
    """Scenario value, NOT a measured causal effect or a revenue forecast."""
    return probability * success_rate * monthly_fee * margin * months - cost


def label_is_mature(observation_date, as_of, horizon=30):
    return date.fromisoformat(observation_date) + timedelta(days=horizon) <= date.fromisoformat(as_of)

