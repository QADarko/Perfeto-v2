/**
 * User-facing labels for report types so it's clear what kind of test was run.
 */
export type ReportTypeKey = 'functional' | 'load' | 'security' | 'suite' | 'single' | string;

export const REPORT_TYPE_LABEL: Record<string, string> = {
  functional: 'API test (collection)',
  load: 'Load test',
  security: 'Security test',
  suite: 'Combo (several tests)',
  single: 'API test (single request)',
};

const PART_LABEL: Record<string, string> = { api: 'API', load: 'Load', security: 'Security' };

/** `parts` are the tests a combined run contains. */
export function getReportTypeLabel(type: ReportTypeKey, parts: string[] = []): string {
  if (type === 'suite' && parts.length) return `Combo (${parts.map(p => PART_LABEL[p] ?? p).join(' + ')})`;
  return REPORT_TYPE_LABEL[type] ?? type;
}
