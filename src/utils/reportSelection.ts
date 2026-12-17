import type { ReportSummary } from '../components/reports/ReportListSection';

export const ALL_TYPES = 'all';

export function filterReports(reports: ReportSummary[], type: string): ReportSummary[] {
  return type === ALL_TYPES ? reports : reports.filter(r => r.type === type);
}

/** The report to show: the wanted one when it is in the filtered list, otherwise the newest of that list. */
export function pickReport(reports: ReportSummary[], type: string, wantedId: string | null): ReportSummary | null {
  const visible = filterReports(reports, type);
  return visible.find(r => r.id === wantedId) ?? visible[0] ?? null;
}

/** The run before this one that can be compared with it: same target and same tests. */
export function findPreviousReport(reports: ReportSummary[], selected: ReportSummary | null): ReportSummary | null {
  const index = selected ? reports.findIndex(r => r.id === selected.id) : -1;
  if (!selected || index === -1) return null;
  const key = (r: ReportSummary) => JSON.stringify([r.type, r.primary_collection ?? null, r.parts ?? []]);
  return reports.slice(index + 1).find(r => key(r) === key(selected)) ?? null;
}
