/**
 * Compute percentile from sorted values (0..1).
 */
export function percentile(values: number[], p: number): number | null {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const k = Math.min(Math.max(Math.round((sorted.length - 1) * p), 0), sorted.length - 1);
  return sorted[k];
}

export function computeStats(values: number[]): { avg: number; p50: number; p95: number; p99: number } | null {
  if (!values.length) return null;
  const avg = values.reduce((a, b) => a + b, 0) / values.length;
  return {
    avg: Math.round(avg),
    p50: percentile(values, 0.5) ?? 0,
    p95: percentile(values, 0.95) ?? 0,
    p99: percentile(values, 0.99) ?? 0,
  };
}
