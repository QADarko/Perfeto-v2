/**
 * User-facing labels for report types so it's clear what kind of test was run.
 */
export type ReportTypeKey = 'functional' | 'load' | 'security' | 'suite' | 'single' | string;

export const REPORT_TYPE_LABEL: Record<string, string> = {
  functional: 'API test',
  load: 'Load test',
  security: 'Security test',
  suite: 'Combo (API + Load + Security)',
  single: 'API test (single request)',
};

export function getReportTypeLabel(type: ReportTypeKey): string {
  return REPORT_TYPE_LABEL[type] ?? type;
}
