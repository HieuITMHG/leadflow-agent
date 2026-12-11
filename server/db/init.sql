CREATE TABLE IF NOT EXISTS lead_events (
    id BIGSERIAL PRIMARY KEY,
    idempotency_key VARCHAR(64) UNIQUE NOT NULL,
    correlation_id VARCHAR(64) NOT NULL,
    source VARCHAR(32) NOT NULL,
    email VARCHAR(255),
    phone VARCHAR(32),
    status VARCHAR(32) NOT NULL DEFAULT 'PROCESSING', -- PROCESSING | COMPLETED | FAILED
    crm_contact_id VARCHAR(64),
    assigned_owner_id VARCHAR(64),
    ai_score INT,
    ai_tier VARCHAR(16),
    ai_reason TEXT,
    error_step VARCHAR(64),
    error_message TEXT,
    normalized_payload JSONB,
    submitted_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lead_events_status ON lead_events(status);
CREATE INDEX IF NOT EXISTS idx_lead_events_correlation_id ON lead_events(correlation_id);

CREATE TABLE IF NOT EXISTS routing_state (
    queue_name VARCHAR(64) PRIMARY KEY,
    last_assigned_index INT NOT NULL DEFAULT -1,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO routing_state (queue_name, last_assigned_index)
VALUES ('default_sales_queue', -1)
ON CONFLICT (queue_name) DO NOTHING;