/**
 * Typed API contracts for /api/run and report payloads.
 */

export type RunMode =
  | 'api'
  | 'load'
  | 'security'
  | 'api+load'
  | 'api+security'
  | 'load+security'
  | 'api+load+security';

export type UiStatus = 'passed' | 'failed' | 'warning';

export interface RunResponse {
  ui_status: UiStatus;
  payload: RunPayload;
}

export type RunPayload =
  | SingleRunPayload
  | FunctionalRunPayload
  | LoadRunPayload
  | SecurityRunPayload
  | SuiteRunPayload
  | ScheduledRunPayload;

export interface SingleRunPayload {
  type: 'single';
  url: string;
  method?: string;
  started_at?: string;
  finished_at?: string;
  report_id?: string;
  ok: boolean;
  status: number | null;
  elapsed_ms: number;
  error: string | null;
  headers: Record<string, string>;
  body_preview: string;
}

export interface FunctionalRunPayload {
  type: 'functional';
  started_at?: string;
  finished_at?: string;
  report_id?: string;
  count: number;
  passed: number;
  failed: number;
  results: FunctionalResult[];
  avg_ms?: number | null;
  p95_ms?: number | null;
  p99_ms?: number | null;
}

export interface FunctionalResult {
  name_path: string;
  method: string;
  url: string;
  elapsed_ms: number;
  status: number | null;
  ok: boolean;
  error: string | null;
  assertions?: Array< { ok: boolean; message?: string }>;
  response_headers?: Record<string, string>;
  body_preview?: string;
}

export interface LoadRunPayload {
  type: 'load';
  started_at?: string;
  finished_at?: string;
  report_id?: string;
  vus?: number;
  duration_s?: number;
  ramp_up_s?: number;
  samples?: number;
  failed?: number;
  ok?: number;
  rps?: number;
  error_rate_pct?: number;
  p50_ms?: number;
  p90_ms?: number;
  p95_ms?: number;
  p99_ms?: number;
  stages?: Array<{ index: number; vus: number; duration_s: number; samples: number; failed: number; error_rate_pct: number }>;
  stress?: { enabled: boolean; error_rate_pct?: number | null; stopped_early?: boolean };
  sla?: {
    p95_ms_max?: number | null;
    error_pct_max?: number | null;
    breach_p95?: boolean;
    breach_error_pct?: boolean;
    breached?: boolean;
  };
  by_request?: Record<string, { samples: number; avg_ms: number; p50_ms?: number; p90_ms?: number; p95_ms?: number; failed?: number }>;
  error_groups?: { status: number | null; error: string; count: number }[];
}

export interface SecurityRunPayload {
  type: 'security';
  started_at?: string;
  finished_at?: string;
  report_id?: string;
  count?: number;
  https_ok?: number;
  weak_or_missing?: number;
  findings?: SecurityFinding[];
  /** Issues found by all advanced checks together. */
  advanced_issues?: number;
  advanced?: Partial<Record<AdvancedCheckName, AdvancedCheck>>;
  owasp_summary?: Array<{ tag: string; count: number }>;
}

export type AdvancedCheckName =
  | 'active_scan'
  | 'injection_detection'
  | 'parameter_fuzzing'
  | 'tls_validation'
  | 'dependency_cve_scan';

export interface AdvancedCheck {
  enabled: boolean;
  findings?: Array<{ name_path?: string; url?: string; title?: string; detail?: string | null; owasp?: string }>;
  note?: string | null;
  /** Checks that send extra requests. */
  requests_sent?: number;
  checked?: string[];
  skipped?: Array<{ name_path: string; reason: string }>;
  /** TLS validation. */
  hosts?: Array<{ host: string; valid: boolean | null; expired: boolean; days_remaining: number | null; error: string | null }>;
  /** Visible software versions. */
  software?: string[];
}

export interface SecurityFinding {
  name_path: string;
  status?: number | null;
  error?: string | null;
  https: boolean;
  https_ok?: boolean; // legacy
  missing_headers?: string[];
  present_headers?: Record<string, string | boolean>;
  posture?: { cors?: string; cors_value?: string; cors_warning?: string };
  leak_scan?: Array<{ type: string; snippet: string }>;
  verbose_error?: boolean;
  rate_limit_detected?: boolean;
  jwt_validation?: { jwt_invalid: boolean; jwt_expired: boolean };
  owasp?: string[];
  tls?: { valid?: boolean; expired?: boolean; days_remaining?: number };
}

export interface SuiteRunPayload {
  type: 'suite';
  started_at: string | null;
  finished_at: string;
  report_id?: string;
  api?: FunctionalRunPayload;
  load?: LoadRunPayload;
  security?: SecurityRunPayload;
}

export interface ScheduledRunPayload {
  type: 'scheduled';
  schedule_id: string;
  schedule_at?: string | null;
  schedule_cron?: string | null;
  next_run_at?: string | null;
  status?: string;
  created_at?: string;
  workspace_id?: string;
}

/** Navigation state when opening Run page from Collections (e.g. Quick run). */
export interface RunPageState {
  initialScope?: 'collection' | 'single';
  initialUrl?: string;
  initialMethod?: string;
  /** Saved request to load headers and body from, and the workspace it belongs to. */
  initialNamePath?: string;
  initialWorkspaceId?: string;
  initialMode?: RunMode;
  initialCollectionName?: string;
}

export interface TrendPoint {
  id: string;
  filename: string;
  type: string;
  started_at?: string | null;
  finished_at?: string | null;
  collection?: string | null;
  status?: string | null;
  metrics: Record<string, number | string | null | undefined>;
  quality_gate?: string | null;
}

export interface TrendRegression {
  id: string;
  metric: string;
  previous?: number | null;
  current?: number | null;
  delta?: number | null;
}

export interface TrendSummary {
  total_points: number;
  regressions: number;
  avg_load_p95_ms?: number | null;
  avg_load_rps?: number | null;
}

export interface TrendResponse {
  points: TrendPoint[];
  regressions: TrendRegression[];
  summary: TrendSummary;
}

export interface ScheduleItem {
  id: string;
  name?: string | null;
  workspace_id?: string | null;
  run_type?: string | null;
  collection_name?: string | null;
  environment?: string | null;
  schedule_at?: string | null;
  schedule_cron?: string | null;
  timezone?: string | null;
  enabled?: boolean;
  created_at?: string | null;
  next_run_at?: string | null;
  last_run_at?: string | null;
  last_status?: string | null;
  last_report_id?: string | null;
  last_error?: string | null;
  status?: string | null;
  payload?: Record<string, any> | null;
}

export function isRunPayloadSingle(p: RunPayload): p is SingleRunPayload {
  return (p as SingleRunPayload).type === 'single';
}
export function isRunPayloadFunctional(p: RunPayload): p is FunctionalRunPayload {
  return (p as FunctionalRunPayload).type === 'functional';
}
export function isRunPayloadLoad(p: RunPayload): p is LoadRunPayload {
  return (p as LoadRunPayload).type === 'load';
}
export function isRunPayloadSecurity(p: RunPayload): p is SecurityRunPayload {
  return (p as SecurityRunPayload).type === 'security';
}
export function isRunPayloadSuite(p: RunPayload): p is SuiteRunPayload {
  return (p as SuiteRunPayload).type === 'suite';
}
export function isRunPayloadScheduled(p: RunPayload): p is ScheduledRunPayload {
  return (p as ScheduledRunPayload).type === 'scheduled';
}

/** Normalized response view for Run tab: single request or one functional result. */
export interface ResponseView {
  status: number | null;
  elapsed_ms: number;
  size_bytes: number;
  headers: Record<string, string>;
  body: string;
  url?: string;
  method?: string;
  ok: boolean;
  error: string | null;
  /** TTFB if available; else same as elapsed_ms for single request. */
  ttfb_ms?: number | null;
}

/** Assertion spec (JSON test spec) for later Playwright/Pytest code gen. */
export type AssertionSpec =
  | { type: 'status'; expected: number }
  | { type: 'max_ms'; max_ms: number }
  | { type: 'jsonpath_exists'; path: string }
  | { type: 'jsonpath_eq'; path: string; value: string | number | boolean }
  | { type: 'jsonpath_contains'; path: string; substring: string }
  | { type: 'header_exists'; name: string }
  | { type: 'header_eq'; name: string; value: string };
