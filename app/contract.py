"""Shared feature domain for lake quality and the live event scorer."""
RANGES = {"tenure_months": (0, 1200), "monthly_fee": (0, 100000), "sessions_30d": (0, 100000),
          "usage_change": (-1, 10), "support_tickets_30d": (0, 10000), "payment_failures_30d": (0, 100),
          "days_since_login": (0, 10000), "contract_months": (1, 120), "auto_renew": (0, 1)}
