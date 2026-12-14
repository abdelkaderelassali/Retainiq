ALTER TABLE predictions ADD COLUMN IF NOT EXISTS features JSONB NOT NULL DEFAULT '{}';
ALTER TABLE predictions ADD COLUMN IF NOT EXISTS raw_probability DOUBLE PRECISION;
CREATE TABLE IF NOT EXISTS drift_reports (
    run_id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    model_version TEXT,
    metrics JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS retention_campaigns (
    campaign_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    control_fraction DOUBLE PRECISION NOT NULL CHECK (control_fraction > 0 AND control_fraction < 1),
    horizon_days INTEGER NOT NULL DEFAULT 30,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO retention_campaigns(campaign_id,name,control_fraction)
VALUES ('retention-pilot','Campagne pilote de rétention',0.20) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS campaign_assignments (
    campaign_id TEXT NOT NULL REFERENCES retention_campaigns(campaign_id),
    customer_id TEXT NOT NULL,
    arm TEXT NOT NULL CHECK (arm IN ('treatment','control')),
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    baseline_snapshot_id TEXT NOT NULL,
    baseline_model_version TEXT NOT NULL,
    baseline_probability DOUBLE PRECISION NOT NULL,
    contacted_at TIMESTAMPTZ,
    outcome TEXT NOT NULL DEFAULT 'pending' CHECK (outcome IN ('pending','retained','churned','no_response')),
    outcome_recorded_at TIMESTAMPTZ,
    PRIMARY KEY(campaign_id,customer_id)
);
CREATE TABLE IF NOT EXISTS campaign_events (
    event_id UUID PRIMARY KEY,
    campaign_id TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('enrolled','contacted','outcome')),
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    FOREIGN KEY(campaign_id,customer_id) REFERENCES campaign_assignments(campaign_id,customer_id)
);
ALTER TABLE campaign_assignments ADD COLUMN IF NOT EXISTS simulated BOOLEAN NOT NULL DEFAULT FALSE;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='retention_api') THEN
        CREATE ROLE retention_api LOGIN PASSWORD 'api-local';
    END IF;
END $$;
GRANT CONNECT ON DATABASE churn TO retention_api;
GRANT USAGE ON SCHEMA public TO retention_api;
GRANT SELECT ON predictions,churn_cube,model_metrics,pipeline_runs,drift_reports,retention_campaigns,campaign_assignments,campaign_events TO retention_api;
GRANT INSERT,UPDATE ON campaign_assignments TO retention_api;
GRANT INSERT ON campaign_events TO retention_api;
GRANT SELECT ON drift_reports TO metrics_reader;
CREATE TABLE IF NOT EXISTS decision_plans (
    plan_id UUID PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    data JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS decision_runs (
    run_id UUID PRIMARY KEY,
    plan_id UUID NOT NULL UNIQUE REFERENCES decision_plans(plan_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    result JSONB NOT NULL
);
ALTER TABLE decision_plans ADD COLUMN IF NOT EXISTS input_snapshot JSONB NOT NULL DEFAULT '[]';
GRANT SELECT,INSERT ON decision_plans,decision_runs TO retention_api;
CREATE TABLE IF NOT EXISTS retention_tasks (
    task_id UUID PRIMARY KEY,
    event_key TEXT NOT NULL UNIQUE,
    customer_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL,
    model_version TEXT NOT NULL,
    risk DOUBLE PRECISION NOT NULL CHECK(risk BETWEEN 0 AND 1),
    source_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    simulated BOOLEAN NOT NULL DEFAULT TRUE,
    recommendation TEXT NOT NULL,
    features JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','done')),
    completed_at TIMESTAMPTZ
);
GRANT SELECT ON retention_tasks TO retention_api;
GRANT UPDATE(status,completed_at) ON retention_tasks TO retention_api;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='retention_events') THEN
        CREATE ROLE retention_events LOGIN PASSWORD 'events-local';
    END IF;
END $$;
GRANT CONNECT ON DATABASE churn TO retention_events;
GRANT USAGE ON SCHEMA public TO retention_events;
GRANT SELECT,INSERT ON retention_tasks TO retention_events;

