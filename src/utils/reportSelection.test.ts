import { expect, test } from 'vitest';
import type { ReportSummary } from '../components/reports/ReportListSection';
import { getReportTypeLabel } from './reportLabels';
import { filterReports, findPreviousReport, pickReport } from './reportSelection';

const report = (id: string, type: string, target = 'A', parts: string[] = []): ReportSummary => ({
  id, filename: `${id}.json`, type, primary_collection: target, parts,
});
// Newest first, as the API returns them.
const reports = [
  report('s2', 'security'),
  report('c2', 'suite', 'A', ['api', 'load']),
  report('l1', 'load'),
  report('c1', 'suite', 'A', ['api', 'security']),
  report('s1', 'security', 'B'),
  report('s0', 'security'),
  report('c0', 'suite', 'A', ['api', 'load']),
];

test('switching the type never keeps a report of another type', () => {
  expect(pickReport(reports, 'load', 's2')?.id).toBe('l1');
  expect(pickReport(reports, 'suite', 's2')?.id).toBe('c2');
  expect(pickReport(reports, 'single', 's2')).toBeNull();
});

test('a report that fits the type stays selected', () => {
  expect(pickReport(reports, 'security', 's1')?.id).toBe('s1');
  expect(pickReport(reports, 'all', 'l1')?.id).toBe('l1');
  expect(pickReport(reports, 'all', null)?.id).toBe('s2');
  expect(filterReports(reports, 'all')).toHaveLength(reports.length);
});

test('the previous run has the same target and the same tests', () => {
  expect(findPreviousReport(reports, reports[0])?.id).toBe('s0');
  expect(findPreviousReport(reports, reports[1])?.id).toBe('c0');
  expect(findPreviousReport(reports, reports[2])).toBeNull();
  expect(findPreviousReport(reports, null)).toBeNull();
});

test('a combined run is labelled with the tests it contains', () => {
  expect(getReportTypeLabel('suite', ['api', 'security'])).toBe('Combo (API + Security)');
  expect(getReportTypeLabel('suite')).toBe('Combo (several tests)');
  expect(getReportTypeLabel('load', [])).toBe('Load test');
});
