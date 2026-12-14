CREATE USER airflow WITH PASSWORD 'airflow-local';
CREATE DATABASE airflow OWNER airflow;
CREATE TABLE customer_snapshots (
    event_id BIGSERIAL PRIMARY KEY,
    snapshot_id TEXT NOT NULL UNIQUE,
    payload JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE pipeline_runs (
    run_id TEXT PRIMARY KEY,
    completed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    input_count BIGINT NOT NULL,
    valid_count BIGINT NOT NULL,
    rejected_count BIGINT NOT NULL,
    metrics JSONB NOT NULL
);
CREATE TABLE predictions (
    snapshot_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    observation_date DATE NOT NULL,
    plan TEXT NOT NULL,
    region TEXT NOT NULL,
    monthly_fee DOUBLE PRECISION NOT NULL,
    churn_probability DOUBLE PRECISION NOT NULL,
    risk_band TEXT NOT NULL,
    retention_value DOUBLE PRECISION NOT NULL,
    signals TEXT NOT NULL,
    model_version TEXT NOT NULL,
    scored_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE churn_cube (
    observation_date DATE NOT NULL,
    plan TEXT NOT NULL,
    region TEXT NOT NULL,
    customers BIGINT NOT NULL,
    average_fee DOUBLE PRECISION,
    observed_churn_rate DOUBLE PRECISION,
    PRIMARY KEY (observation_date, plan, region)
);
CREATE TABLE model_metrics (
    run_id TEXT PRIMARY KEY,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    metrics JSONB NOT NULL
);
CREATE ROLE dashboard_reader LOGIN PASSWORD 'reader-local';
GRANT CONNECT ON DATABASE churn TO dashboard_reader;
GRANT USAGE ON SCHEMA public TO dashboard_reader;
GRANT SELECT ON predictions, churn_cube, model_metrics, pipeline_runs TO dashboard_reader;
CREATE ROLE metrics_reader LOGIN PASSWORD 'metrics-local';
GRANT CONNECT ON DATABASE churn TO metrics_reader;
GRANT USAGE ON SCHEMA public TO metrics_reader;
GRANT SELECT ON customer_snapshots, predictions, pipeline_runs TO metrics_reader;

