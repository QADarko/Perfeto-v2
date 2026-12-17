import type { RunPayload, ResponseView, SingleRunPayload, FunctionalRunPayload, FunctionalResult } from '../../types/api';
import { isRunPayloadSingle, isRunPayloadFunctional } from '../../types/api';

export function payloadToResponseView(
  payload: RunPayload,
  requestUrl?: string,
  requestMethod?: string
): ResponseView | null {
  if (isRunPayloadSingle(payload)) {
    const p = payload as SingleRunPayload;
    const body = p.body_preview ?? '';
    return {
      status: p.status,
      elapsed_ms: p.elapsed_ms,
      size_bytes: new Blob([body]).size,
      headers: p.headers ?? {},
      body,
      url: p.url,
      method: p.method ?? requestMethod,
      ok: p.ok,
      error: p.error,
      ttfb_ms: p.elapsed_ms,
    };
  }
  if (isRunPayloadFunctional(payload)) {
    const p = payload as FunctionalRunPayload;
    const first = p.results?.[0];
    if (!first) return null;
    return resultToResponseView(first, requestUrl, requestMethod);
  }
  const suite = payload as { api?: FunctionalRunPayload };
  if (suite.api?.results?.[0]) {
    return resultToResponseView(suite.api.results[0], requestUrl, requestMethod);
  }
  return null;
}

export function resultToResponseView(
  r: FunctionalResult,
  requestUrl?: string,
  requestMethod?: string
): ResponseView {
  const body = r.body_preview ?? '';
  const headers = r.response_headers ?? {};
  return {
    status: r.status,
    elapsed_ms: r.elapsed_ms,
    size_bytes: new Blob([body]).size,
    headers,
    body,
    url: r.url,
    method: r.method ?? requestMethod,
    ok: r.ok,
    error: r.error,
    ttfb_ms: r.elapsed_ms,
  };
}
