-- Reference DDL for the registry. The API also creates these tables at startup (SQLAlchemy create_all),
-- so this file documents the schema and can be applied by hand to an empty database.
CREATE TABLE IF NOT EXISTS agent_versions (
  id VARCHAR(36) PRIMARY KEY,
  tenant_id VARCHAR(64) NOT NULL,
  agent_name VARCHAR(64) NOT NULL,
  version VARCHAR(32) NOT NULL,
  state VARCHAR(16) NOT NULL,
  manifest JSONB NOT NULL,
  manifest_hash VARCHAR(64) NOT NULL,
  submitted_by VARCHAR(64) NOT NULL,
  approved_by VARCHAR(64),
  approved_hash VARCHAR(64),
  published_at TIMESTAMPTZ,
  deprecated_reason TEXT,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL,
  CONSTRAINT uq_agent_version UNIQUE (tenant_id, agent_name, version)
);
CREATE INDEX IF NOT EXISTS ix_agent_versions_tenant_id ON agent_versions (tenant_id);
CREATE TABLE IF NOT EXISTS transition_events (
  id SERIAL PRIMARY KEY,
  tenant_id VARCHAR(64) NOT NULL,
  agent_name VARCHAR(64) NOT NULL,
  version VARCHAR(32) NOT NULL,
  from_state VARCHAR(16) NOT NULL,
  to_state VARCHAR(16) NOT NULL,
  actor VARCHAR(64) NOT NULL,
  role VARCHAR(16) NOT NULL,
  outcome VARCHAR(32) NOT NULL,
  checks JSONB NOT NULL DEFAULT '[]',
  reason TEXT,
  request_id VARCHAR(64) NOT NULL DEFAULT '',
  purpose VARCHAR(120) NOT NULL DEFAULT '',
  created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_transition_events_tenant_id ON transition_events (tenant_id);
CREATE TABLE IF NOT EXISTS idempotency_records (
  tenant_id VARCHAR(64) NOT NULL,
  key VARCHAR(128) NOT NULL,
  operation VARCHAR(64) NOT NULL,
  request_hash VARCHAR(64) NOT NULL,
  status_code INTEGER NOT NULL,
  response JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (tenant_id, key)
);
CREATE TABLE IF NOT EXISTS catalog_entries (
  tenant_id VARCHAR(64) NOT NULL,
  agent_name VARCHAR(64) NOT NULL,
  version VARCHAR(32) NOT NULL,
  manifest_hash VARCHAR(64) NOT NULL,
  registered_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (tenant_id, agent_name, version)
);
CREATE TABLE IF NOT EXISTS active_releases (
  tenant_id VARCHAR(64) NOT NULL,
  agent_name VARCHAR(64) NOT NULL,
  version VARCHAR(32),
  manifest_hash VARCHAR(64),
  revision INTEGER NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (tenant_id, agent_name)
);
CREATE TABLE IF NOT EXISTS release_events (
  id SERIAL PRIMARY KEY,
  tenant_id VARCHAR(64) NOT NULL,
  agent_name VARCHAR(64) NOT NULL,
  operation VARCHAR(16) NOT NULL,
  outcome VARCHAR(32) NOT NULL,
  from_version VARCHAR(32),
  to_version VARCHAR(32),
  revision INTEGER NOT NULL,
  manifest_hash VARCHAR(64),
  from_manifest_hash VARCHAR(64),
  actor VARCHAR(64) NOT NULL,
  role VARCHAR(16) NOT NULL,
  reason TEXT,
  request_id VARCHAR(64) NOT NULL,
  purpose VARCHAR(120) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_release_events_tenant_id ON release_events (tenant_id);
