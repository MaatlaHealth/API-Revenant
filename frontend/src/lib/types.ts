// Shapes returned by the management API (docs/api-contracts.md).
// Values that come from imported evidence are typed `unknown` and rendered as text.

export type Json = unknown;
export type Side = "legacy" | "replacement";
export type Confidence = "observed" | "inferred";
export type Effect = "read_only" | "state_changing" | "unknown";

export interface Page<T> {
  items: T[];
  total: number;
}

export interface WorkflowStep {
  key: string;
  title: string;
  complete: boolean;
  available: boolean;
  blocked_by: string | null;
}

export interface Project {
  id: string;
  slug: string;
  name: string;
  description: string;
  legacy_name: string;
  replacement_name: string;
  replacement_base_url: string | null;
  is_demo: boolean;
  status: string;
  evidence_version: number;
  evidence: {
    files: number;
    legacy_files: number;
    replacement_files: number;
    failed_files: number;
    endpoints: number;
    fixtures: number;
  };
  workflow: WorkflowStep[];
  created_at: string;
  updated_at: string;
}

export interface Activity {
  id: string;
  actor: string;
  action: string;
  target_type: string;
  target_id: string | null;
  metadata: Record<string, Json>;
  created_at: string;
}

export interface EvidenceFile {
  id: string;
  side: Side;
  kind: string;
  filename: string;
  size_bytes: number;
  sha256: string;
  parse_status: string;
  parse_report: {
    problems?: Json[];
    warnings?: Json[];
    unresolved_refs?: Json[];
    endpoints?: number;
    facts?: number;
  };
  fact_count: number;
  created_at: string;
}

export interface EvidenceList extends Page<EvidenceFile> {
  evidence_version: number;
  evidence_fingerprint: string;
}

export interface MissingEvidence {
  code: string;
  message: string;
  side: Side | null;
  endpoint_id: string | null;
}

export interface Endpoint {
  id: string;
  side: Side;
  method: string;
  path_template: string;
  operation_id: string | null;
  summary: string | null;
  from_specification: boolean;
  parameters: Record<string, Json>[];
  request_schema: Json;
  response_schemas: Record<string, Json>;
}

export interface Fact {
  id: string;
  fact_type: string;
  subject: string;
  value: Json;
  basis: string;
  locator: string;
  evidence_file: { id: string; filename: string; side: Side };
}

export interface Fixture {
  id: string;
  side: Side;
  name: string;
  endpoint_id: string | null;
  request: { method: string; path: string; query: Json; headers: Json; body: Json };
  expected_response: { status: number; headers: Json; body: Json };
  recorded_at: string | null;
  variable_fields: string[];
  pair_with_name: string | null;
}

export interface EvidenceRef {
  type: string;
  filename?: string;
  locator?: string;
  subject?: string;
  name?: string;
  basis?: string;
  file_removed?: boolean;
}

export interface Reconstruction {
  id: string;
  sequence: number;
  status: string;
  created_at: string;
  created_by: string;
  evidence_version: number;
  stale: boolean;
  evidence_files_not_analysed: number;
  inventory_size: number;
  inventory_diff: {
    previous_size: number | null;
    size: number;
    added: Json[];
    removed: Json[];
  };
  summary: {
    endpoints: { legacy: number; replacement: number; paired: number; unpaired_legacy: number };
    mappings: { total: number; observed: number; inferred: number };
    gaps: { total: number; advisory: number; blocking: number };
    invariants: { total: number; inferred: number; observed: number };
    behaviours: { total: number; with_evidence: number };
  };
}

export interface ContractSide {
  endpoint_id: string;
  method: string;
  path: string;
  summary: string | null;
  parameters: Record<string, Json>[];
  request_fields: Record<string, Json>[];
  responses: Record<string, Record<string, Json>[]>;
  status_codes: string[];
  auth: Record<string, Json>[];
  fixtures: number;
}

export interface Difference {
  category: string;
  legacy: Json;
  replacement: Json;
  differences: string[];
  mapping_key: string | null;
  direction?: string;
}

export interface Comparison {
  reconstruction_id: string;
  stale: boolean;
  pairs: {
    legacy: ContractSide;
    replacement: ContractSide;
    confidence: Confidence;
    score: number;
    paired_recordings: number;
    differences: Difference[];
  }[];
  unpaired_legacy: ContractSide[];
  unpaired_replacement: ContractSide[];
  project: Difference[];
}

export interface Mapping {
  id: string;
  key: string;
  category: string;
  legacy_ref: string | null;
  replacement_ref: string | null;
  transformation: Json;
  confidence: Confidence;
  rule_name: string;
  rationale: string;
  evidence_refs: EvidenceRef[];
  requires_approval: boolean;
  status: "proposed" | "approved" | "rejected" | "superseded";
  origin: string;
  created_at: string;
  decisions?: { decision: string; actor: string; note: string; created_at: string }[];
}

export interface MappingList extends Page<Mapping> {
  reconstruction_id: string;
  stale: boolean;
}

export interface Operation {
  id: string;
  legacy: { method: string; path: string };
  replacement: { method: string; path: string } | null;
  proposed_effect: Effect;
  declared_effect: Effect | null;
  effective_effect: Effect;
  declared_by: string | null;
  declared_at: string | null;
  note: string;
  rationale: string;
  evidence_markers: { endpoint: string; effect: string }[];
}

export interface Gap {
  id: string;
  key: string;
  endpoint: string | null;
  category: string;
  title: string;
  description: string;
  evidence_refs: EvidenceRef[];
  missing: string;
  severity: "advisory" | "blocking";
  resolution: "open" | "accepted_risk";
  resolution_note: string;
}

export interface Invariant {
  id: string;
  key: string;
  endpoint: string | null;
  kind: string;
  definition: Json;
  confidence: Confidence;
  evidence_refs: EvidenceRef[];
  status: "active" | "proposed" | "rejected";
}

export type BehaviourState =
  | "verified"
  | "failed"
  | "not_executed"
  | "unresolved"
  | "not_assessed";

export interface Behaviour {
  id: string;
  key: string;
  kind: string;
  endpoint: string | null;
  description: string;
  has_evidence: boolean;
  scope: "in_scope" | "out_of_scope";
  scope_note: string;
  unsupported_reason: string | null;
  state: BehaviourState;
  state_reason: string;
  partially_verified: boolean;
  checks_executed: number;
  checks_planned_executable: number;
}

export interface BehaviourList extends Page<Behaviour> {
  inventory_size: number;
  stale: boolean;
  verification_run_id: string | null;
}

export interface Adapter {
  id: string;
  version: number;
  reconstruction_id: string;
  document_sha256: string;
  mapping_count: number;
  routes: number;
  excluded_routes: Json[];
  warnings: string[];
  compiled_by: string;
  notes: string;
  created_at: string;
  document?: Json;
}

export interface InboundKey {
  id: string;
  label: string;
  status: string;
  created_at: string;
  revoked_at: string | null;
  // Present once, in the response that created a server-generated key.
  generated_value?: string | null;
}

export interface OutboundCredential {
  name: string;
  version: number;
  status: string;
  created_at: string;
  retired_at: string | null;
}

export interface TraceCounters {
  writer: string;
  queue_depth: number;
  queue_capacity: number;
  in_flight: number;
  generated: number;
  accepted: number;
  persisted: number;
  dropped: { queue_full: number; persist_failed: number; shutdown: number };
  last_persist_error: string | null;
  writer_restarts: number;
}

export interface Runtime {
  desired_state: string;
  status: string;
  adapter_version: number | null;
  generation: number;
  last_error: string | null;
  last_loaded_at: string | null;
  legacy_hosts: string[];
  path_entry: string;
  health: {
    status: string;
    adapter: { loaded: boolean; version: number | null; generation: number | null };
    error: string | null;
    database: string;
    lease: {
      state: string;
      detail: string;
      epoch: number | null;
      last_renewed_at: string | null;
      valid_for_seconds: number | null;
    };
    requests: { accepting: boolean; in_flight: number; lifetime_seconds: number };
    upstream: { last_outcome: string | null; last_checked_at: string | null };
    traces: TraceCounters;
  };
}

export interface RuntimeEvent {
  id: string;
  request_id: string | null;
  kind: string;
  entry: string | null;
  original_host: string | null;
  method: string | null;
  legacy_path: string | null;
  legacy_query: string | null;
  query_credential_removed: boolean;
  upstream_path: string | null;
  route_id: string | null;
  legacy_status: number | null;
  upstream_status: number | null;
  duration_ms: number | null;
  upstream_ms: number | null;
  outcome: string | null;
  created_at: string;
  trace: Record<string, Json> | null;
}

export interface Permissions {
  allow_replay_traffic: boolean;
  allow_generated_traffic: boolean;
  allow_state_changing_traffic: boolean;
}

export interface VerificationTarget extends Permissions {
  declared: boolean;
  base_url?: string;
  label?: string;
  sandbox_headers?: Record<string, string>;
  reset_request?: { path: string } | null;
  updated_at?: string;
}

export interface UnknownOperation {
  legacy: string;
  replacement: string;
  reason: string;
}

export interface PlannedCheck {
  behaviour: string;
  group: string;
  layer: string;
  category: string;
  name: string;
  oracle: string;
  traffic_source: string | null;
  effect: Effect | null;
  would_run: boolean;
  outcome_if_not_run: string | null;
  reason: string | null;
}

export interface VerificationPlan {
  adapter_version: number;
  permissions: Permissions;
  target_declared: boolean;
  items: PlannedCheck[];
  total: number;
  would_run: number;
  unknown_operations: UnknownOperation[];
}

export interface Compatibility {
  value: number | null;
  value_excluding_evidence_overlap: number | null;
  behaviours_tested: number;
  behaviours_total: number;
  tested_share: number | null;
  checks_executed: number;
  checks_planned_executable: number;
  checks_unresolved: number;
  low_tested_share: boolean;
}

export interface Coverage {
  value: number | null;
  numerator: number;
  denominator: number;
}

export interface StateCounts {
  verified: { total: number; fully: number; partially: number };
  failed: number;
  not_executed: { total: number; skipped: number; error: number };
  unresolved: number;
  not_assessed: number;
  total: number;
}

export type Totals = Record<"passed" | "failed" | "skipped" | "error" | "unresolved", number>;

export interface RunBrief {
  id: string;
  sequence: number;
  status: "queued" | "running" | "completed" | "errored";
  incomplete: boolean;
  error: string | null;
  layers: string[];
  created_at: string;
  finished_at: string | null;
  evidence_version: number;
  inventory_size: number;
  evidence_changed_since_run: boolean;
  behavioural_compatibility?: Compatibility;
  evidence_coverage?: Coverage;
  behaviour_states?: StateCounts;
}

export type SentCounts = Record<"read_only" | "state_changing" | "unknown", number>;

export interface RunSummary extends RunBrief {
  adapter_version: number;
  started_at: string | null;
  provenance: {
    reconstruction_id: string;
    evidence_version: number;
    evidence_fingerprint: string;
    inventory_size: number;
    evidence_changed_since_run: boolean;
  };
  target: (Permissions & { label?: string }) | null;
  state_changing_traffic: {
    enabled: boolean;
    requests_sent: { recorded: SentCounts; generated: SentCounts };
    checks_blocked: Record<string, number>;
    unknown_operations: UnknownOperation[];
    target_reset: { declared: boolean; performed: boolean; outcome: string | null };
  };
  formula_version: string;
  weights: Record<string, number>;
  statement: string;
  behavioural_compatibility: Compatibility;
  evidence_coverage: Coverage;
  behaviour_states: StateCounts;
  check_totals: Totals;
  by_category: Record<string, Totals>;
  by_group: {
    group: string;
    endpoint: string | null;
    behavioural_compatibility: number | null;
    behaviours: number;
    check_totals: Totals;
  }[];
  partially_verified: {
    behaviour: string;
    checks_executed: number;
    checks_planned_executable: number;
    not_run: { check: string; outcome: string; reason: string | null }[];
  }[];
  unresolved: { behaviour: string; reason: string; evidence_needed: string | null }[];
  not_assessed: { behaviour: string; reason: string }[];
}

export interface CheckResult {
  id: string;
  position: number;
  behaviour: string;
  group: string;
  layer: string;
  category: string;
  traffic_source: string | null;
  effect: Effect | null;
  name: string;
  outcome: "passed" | "failed" | "unresolved" | "skipped" | "error";
  oracle: string;
  evidence_overlap: boolean;
  ignored_fields: number;
  detail: Record<string, Json>;
  duration_ms: number;
}
