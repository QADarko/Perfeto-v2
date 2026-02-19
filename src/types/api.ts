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
  | SuiteRunPayload;

export interface SingleRunPayload {
  type: 'single';
  url: string;
  method?: string;
  started_at?: string;
  finished_at?: string;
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
}

export interface LoadRunPayload {
  type: 'load';
  started_at?: string;
  finished_at?: string;
  vus?: number;
  samples?: number;
  failed?: number;
  ok?: number;
  rps?: number;
  error_rate_pct?: number;
  p50_ms?: number;
  p95_ms?: number;
  p99_ms?: number;
  by_request?: Record<string, { samples: number; avg_ms: number; p50_ms?: number; p95_ms?: number; failed?: number }>;
}

export interface SecurityRunPayload {
  type: 'security';
  started_at?: string;
  finished_at?: string;
  count?: number;
  https_ok?: number;
  weak_or_missing?: number;
  findings?: SecurityFinding[];
}

export interface SecurityFinding {
  name_path: string;
  https: boolean;
  https_ok?: boolean; // legacy
  missing_headers?: string[];
  present_headers?: Record<string, string | boolean>;
}

export interface SuiteRunPayload {
  type: 'suite';
  started_at: string | null;
  finished_at: string;
  api?: FunctionalRunPayload;
  load?: LoadRunPayload;
  security?: SecurityRunPayload;
}

/** Navigation state when opening Run page from Collections (e.g. Quick run). */
export interface RunPageState {
  initialScope?: 'collection' | 'single';
  initialUrl?: string;
  initialMethod?: string;
  initialMode?: RunMode;
  initialCollectionName?: string;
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
