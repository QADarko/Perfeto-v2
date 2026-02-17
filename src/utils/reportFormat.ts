/**
 * Format duration in milliseconds for display (compact).
 */
export function formatDurationMs(ms: number): string {
  if (typeof ms !== 'number' || Number.isNaN(ms) || ms < 0) return '—';
  if (ms < 1000) return `${Math.round(ms)} ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(1)} s`;
  const m = Math.floor(ms / 60_000);
  const s = Math.round((ms % 60_000) / 1000);
  return s ? `${m} m ${s} s` : `${m} m`;
}

/**
 * Format ISO duration range for display (compact).
 */
export function formatDuration(startedAt?: string | null, finishedAt?: string | null): string {
  if (!startedAt || !finishedAt) return '—';
  try {
    const start = new Date(startedAt).getTime();
    const end = new Date(finishedAt).getTime();
    const ms = Math.max(0, end - start);
    return formatDurationMs(ms);
  } catch {
    return '—';
  }
}

/**
 * Short time for table cells (e.g. "12:13:31" from ISO).
 */
export function formatTimeShort(iso?: string | null): string {
  if (!iso) return '—';
  try {
    const d = new Date(iso);
    return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });
  } catch {
    return String(iso);
  }
}

/**
 * Format ISO timestamp as readable UTC (e.g. "12 Feb 2026, 12:13:38 UTC").
 */
export function formatDateTimeUTC(iso?: string | null): string {
  if (!iso) return '—';
  try {
    const d = new Date(iso);
    const day = d.getUTCDate();
    const month = d.toLocaleString('en-GB', { month: 'short', timeZone: 'UTC' });
    const year = d.getUTCFullYear();
    const time = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false, timeZone: 'UTC' });
    return `${day} ${month} ${year}, ${time} UTC`;
  } catch {
    return '—';
  }
}
