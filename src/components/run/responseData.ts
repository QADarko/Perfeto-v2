/** Turning a saved response body into something readable: parsed JSON (even when cut off) and table rows. */

export interface ParsedBody {
  data: unknown;
  /** True when the saved text was cut off and only the readable part was kept. */
  truncated: boolean;
}

const closersFor = (stack: string[]) => [...stack].reverse().map(c => (c === '{' ? '}' : ']')).join('');

/** Parse a JSON body. If it was cut off, keep everything up to the last complete value. Null when it is not JSON. */
export function parseBody(text: string): ParsedBody | null {
  try {
    return { data: JSON.parse(text), truncated: false };
  } catch {
    // Possibly cut off: continue below.
  }
  if (!/^\s*[{[]/.test(text)) return null;

  const stack: string[] = [];
  let inString = false;
  let safeEnd = 0;
  let safeClosers = '';
  const markSafe = (end: number) => {
    safeEnd = end;
    safeClosers = closersFor(stack);
  };
  for (let i = 0; i < text.length; i += 1) {
    const c = text[i];
    if (inString) {
      if (c === '\\') i += 1;
      else if (c === '"') inString = false;
    } else if (c === '"') inString = true;
    else if (c === '{' || c === '[') {
      stack.push(c);
      markSafe(i + 1);
    } else if (c === '}' || c === ']') {
      stack.pop();
      markSafe(i + 1);
    } else if (c === ',') markSafe(i);
  }
  if (stack.length === 0) return null; // Complete but malformed, not cut off.
  try {
    return { data: JSON.parse(text.slice(0, safeEnd) + safeClosers), truncated: true };
  } catch {
    return null;
  }
}

type Row = Record<string, unknown>;

export interface ResponseTable {
  /** "records": one row per record. "fields": one row per field of a single object. */
  kind: 'records' | 'fields';
  columns: string[];
  rows: Row[];
  /** Columns left out because every row is empty there (still shown when a record is opened). */
  hiddenColumns: string[];
  /** Other fields found next to the list, e.g. totalCount. */
  extra: [string, unknown][];
}

const isRow = (v: unknown): v is Row => typeof v === 'object' && v !== null && !Array.isArray(v);
const isRecordList = (v: unknown): v is Row[] => Array.isArray(v) && v.length > 0 && v.every(isRow);
const isEmptyCell = (v: unknown) =>
  v === null || v === undefined || (typeof v === 'string' && !v.trim()) || (Array.isArray(v) && v.length === 0);

/** The main list of records in a response, e.g. under "items" or "data.items", and the fields around it. */
function findRecords(data: unknown, depth = 0): { rows: Row[]; extra: [string, unknown][] } | null {
  if (isRecordList(data)) return { rows: data, extra: [] };
  if (!isRow(data) || depth > 2) return null;
  const entries = Object.entries(data);
  const others = (key: string) => entries.filter(([k, v]) => k !== key && !isEmptyCell(v));
  const direct = entries.find(([, v]) => isRecordList(v));
  if (direct) return { rows: direct[1] as Row[], extra: others(direct[0]) };
  // Look inside a wrapper such as { data: { items: [...] } }, but not inside an ordinary record's details.
  const objects = entries.filter(([, v]) => isRow(v));
  if (objects.length !== 1) return null;
  const nested = findRecords(objects[0][1], depth + 1);
  return nested && { rows: nested.rows, extra: [...nested.extra, ...others(objects[0][0])] };
}

/** One object as a table of its fields, including empty ones. */
export function toFieldTable(data: Row): ResponseTable {
  return {
    kind: 'fields',
    columns: ['field', 'value'],
    rows: Object.entries(data).map(([field, value]) => ({ field, value })),
    hiddenColumns: [],
    extra: [],
  };
}

/** Any JSON value as a table: a list of records, a single object, or a plain list. Null when there is nothing to show. */
export function toTable(data: unknown): ResponseTable | null {
  const found = findRecords(data);
  if (found) {
    const all = [...new Set(found.rows.flatMap(r => Object.keys(r)))];
    const filled = all.filter(c => found.rows.some(r => !isEmptyCell(r[c])));
    const columns = filled.length ? filled : all;
    if (columns.length === 0) return null;
    return { kind: 'records', columns, rows: found.rows, hiddenColumns: all.filter(c => !columns.includes(c)), extra: found.extra };
  }
  if (isRow(data)) return Object.keys(data).length ? toFieldTable(data) : null;
  const values = Array.isArray(data) ? data : data === null || data === undefined ? [] : [data];
  if (values.length === 0) return null;
  return { kind: 'records', columns: ['value'], rows: values.map(value => ({ value })), hiddenColumns: [], extra: [] };
}

export function formatCell(value: unknown): string {
  if (isEmptyCell(value)) return '—';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (Array.isArray(value)) return value.some(v => typeof v === 'object' && v !== null) ? `${value.length} item${value.length === 1 ? '' : 's'}` : value.map(formatCell).join(', ');
  if (isRow(value)) {
    const filled = Object.entries(value).filter(([, v]) => !isEmptyCell(v));
    return filled.map(([k, v]) => `${humanizeKey(k)}: ${isRow(v) ? '…' : formatCell(v)}`).join(' · ') || '—';
  }
  return String(value);
}

/** "plateNumber" / "asset_id" -> "Plate number" / "Asset id". */
export function humanizeKey(key: string): string {
  const words = key.replace(/[_-]+/g, ' ').replace(/([a-z0-9])([A-Z])/g, '$1 $2').trim().toLowerCase();
  return words ? words[0].toUpperCase() + words.slice(1) : key;
}

const STATUS_TEXT: Record<number, string> = {
  200: 'OK', 201: 'Created', 202: 'Accepted', 204: 'No content',
  301: 'Moved', 302: 'Redirect', 304: 'Not modified',
  400: 'Bad request', 401: 'Unauthorized', 403: 'Forbidden', 404: 'Not found', 405: 'Method not allowed',
  409: 'Conflict', 415: 'Unsupported media type', 422: 'Invalid data', 429: 'Too many requests',
  500: 'Server error', 502: 'Bad gateway', 503: 'Unavailable', 504: 'Gateway timeout',
};

export const statusText = (status: number | null | undefined): string =>
  status == null ? 'No response' : [status, STATUS_TEXT[status]].filter(Boolean).join(' ');

export function formatBytes(bytes: number): string {
  return bytes < 1024 ? `${bytes} B` : `${(bytes / 1024).toFixed(1)} KB`;
}

/** "application/json; charset=utf-8" -> "JSON". */
export function contentTypeLabel(contentType: string | undefined): string {
  const mime = contentType?.split(';')[0].trim().toLowerCase();
  if (!mime) return '—';
  if (/[/+]json$/.test(mime)) return 'JSON';
  if (/[/+]xml$/.test(mime)) return 'XML';
  if (mime === 'text/html') return 'HTML';
  if (mime === 'text/plain') return 'Text';
  return mime;
}
