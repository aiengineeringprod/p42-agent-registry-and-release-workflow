export type Role = "reader" | "author" | "reviewer" | "operator";

export interface CheckView {
  check: string;
  title: string;
  passed: boolean;
  detail: string;
}

export interface VersionSummary {
  agent: string;
  version: string;
  state: string;
  owner: string;
  risk_tier: string;
  manifest_hash: string;
  submitted_by: string;
  approved_by: string | null;
  updated_at: string;
}

export interface TransitionView {
  from_state: string;
  to_state: string;
  actor: string;
  role: string;
  outcome: string;
  reason: string | null;
  checks: CheckView[];
  at: string;
}

export interface CatalogView {
  status: "registered" | "not_registered" | "unavailable";
  attempts: number;
  registered_hash: string | null;
}

export interface NextTransition {
  to_state: string;
  required_role: Role;
  caller_may_apply: boolean;
  would_pass: boolean;
  checks: CheckView[];
}

export interface VersionDetail extends VersionSummary {
  manifest: Record<string, unknown>;
  transitions: TransitionView[];
  catalog: CatalogView | null;
  next_transitions: NextTransition[];
}

export interface AgentSummary {
  name: string;
  owner: string;
  latest_version: string;
  latest_state: string;
  version_count: number;
}

export interface DiffEntry {
  path: string;
  change: "added" | "removed" | "changed" | "reordered";
  before: unknown;
  after: unknown;
}

export interface DiffResponse {
  agent: string;
  base: string;
  target: string;
  base_hash: string;
  target_hash: string;
  identical: boolean;
  changes: DiffEntry[];
}

export interface AuditEvent {
  agent: string;
  version: string;
  from_state: string;
  to_state: string;
  actor: string;
  role: string;
  outcome: string;
  reason: string | null;
  checks: CheckView[];
  at: string;
  request_id: string;
}

export interface MeView {
  tenant_id: string;
  caller_id: string;
  role: Role;
  may: string[];
}

export interface ValidateResponse {
  valid: boolean;
  manifest_hash: string;
  checks: CheckView[];
}

export interface SeedResult {
  seeded: boolean;
  agents: number;
  versions: number;
}

export interface FixtureEntry {
  id: string;
  title: string;
  expected_failure: string | null;
  manifest: Record<string, unknown>;
}

export interface ErrorEnvelope {
  error: { code: string; message: string; details?: Record<string, unknown> | null };
  request_id: string;
}

export interface TransitionResult {
  agent: string;
  version: string;
  from_state: string;
  to_state: string;
  outcome: string;
  checks: CheckView[];
  manifest_hash: string;
}
