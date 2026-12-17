/** Building a manual ("single") request for the Run tab: body, headers and {{variables}}. */

export const VALID_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const;
export type HttpMethod = (typeof VALID_METHODS)[number];

export function parseMethod(value: unknown): HttpMethod {
  if (typeof value === 'string' && VALID_METHODS.includes(value as HttpMethod)) return value as HttpMethod;
  return 'GET';
}

export const METHODS_WITH_BODY: readonly HttpMethod[] = ['POST', 'PUT', 'PATCH', 'DELETE'];

export const BODY_CONTENT_TYPES = [
  { value: 'application/json', label: 'JSON', placeholder: '{"key": "value"}' },
  { value: 'application/x-www-form-urlencoded', label: 'Form URL-encoded', placeholder: 'key=value&other=value' },
  { value: 'application/xml', label: 'XML', placeholder: '<root></root>' },
  { value: 'text/plain', label: 'Plain text', placeholder: '' },
] as const;
export type BodyContentType = (typeof BODY_CONTENT_TYPES)[number]['value'];

export type HeaderRow = { key: string; value: string };

/** Headers and body actually sent to the target. */
export interface SentRequestBody {
  headers?: Record<string, string>;
  body?: string;
}

export interface ManualRequest {
  url: string;
  method: HttpMethod;
  headers: HeaderRow[];
  contentType: BodyContentType;
  body: string;
}

// Same syntax the backend resolves for collection runs (perfeto/utils.py VAR_PATTERN).
const VAR_PATTERN = /\{\{\s*([A-Za-z0-9_.-]+)\s*\}\}/g;

const hasBody = (r: Pick<ManualRequest, 'method' | 'body'>) => METHODS_WITH_BODY.includes(r.method) && !!r.body.trim();

/** Variable holding the access token field; a secret name, so it is never written to browser storage. */
export const ACCESS_TOKEN_VARIABLE = 'accessToken';

/** Names of the {{variables}} used by the parts of the request that will be sent. */
export function findVariables(r: ManualRequest): string[] {
  const parts = [r.url, ...r.headers.flatMap(h => [h.key, h.value]), hasBody(r) ? r.body : ''];
  return [...new Set(parts.flatMap(p => [...p.matchAll(VAR_PATTERN)].map(m => m[1])))];
}

const isAuthorization = (name: string) => name.trim().toLowerCase() === 'authorization';

/**
 * Variables that must have a value before sending. An Authorization header is left out instead when its
 * variable is empty, so a login request that inherited one can run before there is a token.
 */
export function findMissingVariables(r: ManualRequest, values: Record<string, string>): string[] {
  const required = { ...r, headers: r.headers.filter(h => !isAuthorization(h.key)) };
  return findVariables(required).filter(name => !values[name]?.trim());
}

/** Replace {{variables}}; ones without a value are left as they are. */
export function resolveVariables(text: string, values: Record<string, string>): string {
  return text.replace(VAR_PATTERN, (match, name) => (Object.hasOwn(values, name) && values[name]) || match);
}

/** Resolve variables in a URL, so a value ending in "/" before "/path" does not give "//path". */
function resolveUrl(url: string, values: Record<string, string>): string {
  const joined = Object.fromEntries(Object.entries(values).map(([name, value]) => [name, value.trim().replace(/\/+$/, '')]));
  const resolved = url.replace(/\{\{[^{}]+\}\}(?=\/)/g, match => resolveVariables(match, joined));
  return withScheme(resolveVariables(resolved, values).trim());
}

/** Add the scheme when only a host was entered: https, or http for this machine. */
export function withScheme(url: string): string {
  if (!url || url.startsWith('{{') || /^[a-z][a-z0-9+.-]*:\/\//i.test(url)) return url;
  return `${/^(localhost|127\.0\.0\.1)(?=[:/?#]|$)/i.test(url) ? 'http' : 'https'}://${url}`;
}

/** Readable message from a FastAPI error `detail`: plain text, or the list returned for invalid input (422). */
export function apiErrorMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail) return detail;
  if (!Array.isArray(detail)) return fallback;
  const messages = detail.flatMap(d => {
    if (typeof d?.msg !== 'string') return [];
    const field = Array.isArray(d.loc) ? d.loc.filter((p: unknown) => p !== 'body').join('.') : '';
    return [field ? `${field}: ${d.msg}` : d.msg];
  });
  return messages.length ? `${fallback} ${messages.join('; ')}` : fallback;
}

/**
 * Resolve variables and assemble what is sent. Header rows win over the generated ones:
 * Content-Type from the selected body type, Authorization from the access token.
 */
export function buildManualRequest(r: ManualRequest, values: Record<string, string>): SentRequestBody & { url: string } {
  const resolve = (s: string) => resolveVariables(s, values);
  const headers: Record<string, string> = {};
  r.headers.forEach(h => {
    const key = resolve(h.key).trim();
    if (isAuthorization(key) && resolve(h.value).search(VAR_PATTERN) !== -1) return;
    if (key) headers[key] = resolve(h.value).trim();
  });
  const hasHeader = (name: string) => Object.keys(headers).some(k => k.toLowerCase() === name);
  const token = (values[ACCESS_TOKEN_VARIABLE] ?? '').trim().replace(/^bearer\s+/i, '');
  if (token && !hasHeader('authorization')) headers.Authorization = `Bearer ${token}`;
  const out: SentRequestBody & { url: string } = { url: resolveUrl(r.url, values) };
  if (hasBody(r)) {
    out.body = resolve(r.body);
    if (!hasHeader('content-type')) headers['Content-Type'] = r.contentType;
  }
  if (Object.keys(headers).length) out.headers = headers;
  return out;
}

/** Split saved headers into the body type selector and the remaining header rows. */
export function splitSavedHeaders(saved: Record<string, string>): { contentType: BodyContentType; headers: HeaderRow[] } {
  let contentType: BodyContentType = 'application/json';
  const headers: HeaderRow[] = [];
  Object.entries(saved).forEach(([key, value]) => {
    const known = key.toLowerCase() === 'content-type' && BODY_CONTENT_TYPES.find(t => t.value === value.trim().toLowerCase());
    if (known) contentType = known.value;
    else headers.push({ key, value });
  });
  return { contentType, headers };
}

/** Parse error message when a JSON body is malformed, otherwise null. */
export function getJsonBodyError(contentType: BodyContentType, body: string): string | null {
  if (contentType !== 'application/json' || !body.trim()) return null;
  try {
    JSON.parse(body);
    return null;
  } catch (e) {
    return e instanceof Error ? e.message : 'Invalid JSON';
  }
}

/** Variables whose values are never written to browser storage. */
export const isSecretVariable = (name: string) => /pass|pwd|secret|token|key|auth|credential/i.test(name);

const storageKey = (workspaceId: string, environment: string) => `perfeto_run_variables:${workspaceId}:${environment}`;

export function loadVariables(workspaceId: string, environment: string): Record<string, string> {
  try {
    const parsed: unknown = JSON.parse(localStorage.getItem(storageKey(workspaceId, environment)) ?? '{}');
    if (!parsed || typeof parsed !== 'object') return {};
    return Object.fromEntries(Object.entries(parsed).filter((e): e is [string, string] => typeof e[1] === 'string'));
  } catch {
    return {};
  }
}

export function saveVariables(workspaceId: string, environment: string, values: Record<string, string>): void {
  try {
    const safe = Object.fromEntries(Object.entries(values).filter(([name]) => !isSecretVariable(name)));
    localStorage.setItem(storageKey(workspaceId, environment), JSON.stringify(safe));
  } catch {
    // Storage unavailable: values still apply until the page is left.
  }
}
