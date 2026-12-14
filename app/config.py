import os

LAKE = os.getenv("LAKE_PATH", "/lake")
DSN = os.getenv("DATABASE_URL", "postgresql://churn:local-demo-change-me@postgres:5432/churn")
FEATURES = ["tenure_months", "monthly_fee", "sessions_30d", "usage_change", "support_tickets_30d", "payment_failures_30d", "days_since_login", "contract_months", "auto_renew"]
HORIZON_DAYS = 30

