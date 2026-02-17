import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { useToast } from '../context/ToastContext';
import { Card } from '../components/ui/Card';
import { KpiCard } from '../components/ui/KpiCard';
import { Table } from '../components/ui/Table';
import { Button } from '../components/ui/Button';
import { PieChart } from '../components/ui/PieChart';
import { BarChart } from '../components/ui/BarChart';
import { formatDuration, formatDateTimeUTC } from '../utils/reportFormat';
import type { FunctionalRunPayload, LoadRunPayload, SecurityRunPayload, SuiteRunPayload } from '../types/api';

type ReportDetails = FunctionalRunPayload | LoadRunPayload | SecurityRunPayload | SuiteRunPayload;

const SEC_HEADERS = [
  'strict-transport-security',
  'content-security-policy',
  'x-frame-options',
  'x-content-type-options',
  'referrer-policy',
  'permissions-policy',
];

type ReportSummary = {
  id: string;
  filename: string;
  type: string;
  started_at?: string;
  finished_at?: string;
  primary_collection?: string | null;
};

export const ReportsPage: React.FC = () => {
  const { currentWorkspace } = useWorkspace();
  const [searchParams] = useSearchParams();
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [selected, setSelected] = useState<ReportSummary | null>(null);
  const [details, setDetails] = useState<ReportDetails | null>(null);
  const [filterType, setFilterType] = useState<string>('all');
  const [error, setError] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetails, setLoadingDetails] = useState(false);
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();
  const selectedIdRef = useRef<string | null>(null);
  const workspaceId = currentWorkspace?.id ?? 'default';

  useEffect(() => {
    const load = async () => {
      setLoadingList(true);
      setError(null);
      try {
        const url = `${API_BASE_URL}/api/reports?workspace_id=${encodeURIComponent(workspaceId)}`;
        const res = await authFetch(url);
        const json = await res.json().catch(() => ({}));
        if (!res.ok) {
          setError((json.detail as string) || 'Unable to load reports.');
          return;
        }
        const list = Array.isArray(json) ? json : [];
        setReports(list);
        const preferredId = searchParams.get('selected');
        const preferred = list.find((r: ReportSummary) => r.id === preferredId);
        setSelected(preferred ?? list[0] ?? null);
      } catch (e: any) {
        setError(e?.message || 'Network error while loading reports.');
      } finally {
        setLoadingList(false);
      }
    };
    load();
  }, [authFetch, workspaceId, searchParams]);

  const filteredReports = useMemo(() => {
    if (filterType === 'all') return reports;
    return reports.filter(r => r.type === filterType);
  }, [reports, filterType]);

  useEffect(() => {
    if (!selected) {
      selectedIdRef.current = null;
      setDetails(null);
      return;
    }
    const reportId = selected.id;
    selectedIdRef.current = reportId;
    setDetails(null);
    setLoadingDetails(true);
    const loadDetails = async () => {
      try {
        const url = `${API_BASE_URL}/api/reports/${reportId}?workspace_id=${encodeURIComponent(workspaceId)}`;
        const res = await authFetch(url);
        const json = await res.json().catch(() => null);
        if (!res.ok || json == null) return;
        if (selectedIdRef.current === reportId) setDetails(json as ReportDetails);
      } catch {
        // ignore
      } finally {
        if (selectedIdRef.current === reportId) setLoadingDetails(false);
      }
    };
    loadDetails();
  }, [selected, authFetch, workspaceId]);

  const exportJson = () => {
    if (!selected || !details) return;
    const blob = new Blob([JSON.stringify(details, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${selected.filename.replace(/\.json$/i, '')}_export.json`;
    a.click();
    URL.revokeObjectURL(url);
    addToast('Report exported', 'success');
  };

  const exportPrint = () => {
    window.print();
  };

  const renderFunctionalBlock = (d: FunctionalRunPayload, opts?: { barColor?: string }) => {
    const results = d.results || [];
    const barItems = results
      .map((r: any) => ({ label: (r.name_path || '').split('/').pop() || r.name_path || '—', value: Number(r.elapsed_ms) || 0 }))
      .filter((x: { label: string; value: number }) => x.label);
    const barColor = opts?.barColor ?? 'var(--color-accent-primary)';
    return (
      <>
        <div className="kpi-grid">
          <KpiCard label="Total" value={d.count ?? '—'} />
          <KpiCard label="Passed" value={d.passed ?? '—'} />
          <KpiCard label="Failed" value={d.failed ?? '—'} />
          <KpiCard label="Duration" value={formatDuration(d.started_at, d.finished_at)} />
          <KpiCard label="Avg ms" value={d.avg_ms != null ? `${d.avg_ms}` : '—'} />
          <KpiCard label="P95 ms" value={d.p95_ms != null ? `${d.p95_ms}` : '—'} />
          <KpiCard label="P99 ms" value={d.p99_ms != null ? `${d.p99_ms}` : '—'} />
        </div>
        <div key="api-charts" className="report-charts-row">
          <PieChart key="api-pie" passed={Number(d.passed) || 0} failed={Number(d.failed) || 0} label="API results" />
          {barItems.length > 0 && <BarChart items={barItems} title="Response time by request" valueLabel="ms" barColor={barColor} />}
        </div>
        <h3 className="report-details-title">Details</h3>
        <Table>
          <thead>
            <tr>
              <th>Request</th>
              <th>Method</th>
              <th>Status</th>
              <th>ms</th>
              <th>OK</th>
              <th>Error</th>
              {results.some((r: any) => r.assertions?.length) && <th>Assertions</th>}
            </tr>
          </thead>
          <tbody>
            {results.map((r: any, idx: number) => (
              <tr key={`${r.name_path ?? ''}-${idx}`}>
                <td>{r.name_path}</td>
                <td>{r.method}</td>
                <td>{r.status}</td>
                <td>{r.elapsed_ms}</td>
                <td>{r.ok ? '✅' : '❌'}</td>
                <td>{r.error || ''}</td>
                {results.some((x: any) => x.assertions?.length) && (
                  <td style={{ fontSize: 'var(--font-size-tiny)' }}>
                    {(r.assertions || []).map((a: any, i: number) => (a.ok ? '✅' : '❌') + (a.message ? ` ${a.message}` : '')).join('; ') || '—'}
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </Table>
      </>
    );
  };

  const renderLoadBlock = (d: LoadRunPayload, opts?: { barColor?: string }) => {
    const byRequest = d.by_request || {};
    const rows = Object.entries(byRequest) as [string, any][];
    const barItems = rows.map(([name, stats]) => ({
      label: name.split('/').pop() || name,
      value: stats.p95_ms ?? stats.avg_ms ?? 0,
    }));
    const barColor = opts?.barColor ?? 'var(--brand-load)';
    return (
      <>
        <div className="kpi-grid">
          <KpiCard label="VUs" value={d.vus ?? '—'} />
          <KpiCard label="Samples" value={d.samples ?? '—'} />
          <KpiCard label="RPS" value={d.rps != null ? d.rps : '—'} />
          <KpiCard label="Error %" value={d.error_rate_pct != null ? `${d.error_rate_pct}%` : '—'} />
          <KpiCard label="P50 ms" value={d.p50_ms != null ? `${d.p50_ms}` : '—'} />
          <KpiCard label="P95 ms" value={d.p95_ms != null ? `${d.p95_ms}` : '—'} />
          <KpiCard label="P99 ms" value={d.p99_ms != null ? `${d.p99_ms}` : '—'} />
          <KpiCard label="Duration" value={formatDuration(d.started_at, d.finished_at)} />
          <KpiCard label="Failed" value={d.failed ?? '—'} />
        </div>
        <div key="load-charts" className="report-charts-row">
          <PieChart key="load-pie" passed={Number(d.ok) || 0} failed={Number(d.failed) || 0} label="Samples" />
          {barItems.length > 0 && <BarChart items={barItems} title="P95 latency by request" valueLabel="ms" barColor={barColor} />}
        </div>
        <h3 className="report-details-title">Details by request</h3>
        <Table>
          <thead>
            <tr>
              <th>Request</th>
              <th>Samples</th>
              <th>Avg ms</th>
              <th>P50 ms</th>
              <th>P95 ms</th>
              <th>Failed</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([name, stats]) => (
              <tr key={name}>
                <td>{name}</td>
                <td>{stats.samples ?? '—'}</td>
                <td>{stats.avg_ms != null ? stats.avg_ms : '—'}</td>
                <td>{stats.p50_ms != null ? stats.p50_ms : '—'}</td>
                <td>{stats.p95_ms != null ? stats.p95_ms : '—'}</td>
                <td>{stats.failed ?? 0}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </>
    );
  };

  const renderSecurityBlock = (d: SecurityRunPayload) => {
    const findings = d.findings || [];
    const total = findings.length || 1;
    // Support both f.https (perfeto) and f.https_ok (legacy) per finding
    const compliant = findings.filter((f: any) => (f.https === true || f.https_ok === true) && (f.missing_headers || []).length === 0).length;
    const compliancePct = Math.round((100 * compliant) / total);
    const barItems = findings.map((f: any) => {
      const missing = (f.missing_headers || []).length;
      const isHttps = f.https === true || f.https_ok === true;
      const score = isHttps ? Math.max(0, 100 - missing * 15) : 0;
      return { label: (f.name_path || '—').split('/').pop() || f.name_path || '—', value: score };
    });
    return (
      <>
        <div className="kpi-grid">
          <KpiCard label="Endpoints" value={d.count ?? '—'} />
          <KpiCard label="HTTPS OK" value={d.https_ok ?? '—'} />
          <KpiCard label="Compliant" value={compliant} />
          <KpiCard label="Compliance %" value={`${compliancePct}%`} />
          <KpiCard label="Weak / missing" value={d.weak_or_missing ?? '—'} />
          <KpiCard label="Duration" value={formatDuration(d.started_at, d.finished_at)} />
        </div>
        <div key="security-charts" className="report-charts-row">
          <PieChart key="security-pie" passed={compliant} failed={total - compliant} label="Security compliance" />
          {barItems.length > 0 && <BarChart items={barItems} title="Security score by endpoint" valueLabel="%" barColor="var(--status-passed)" />}
        </div>
        <h3 className="report-details-title">Security findings</h3>
        <Table>
          <thead>
            <tr>
              <th>Request</th>
              <th>HTTPS</th>
              <th>Score</th>
              {SEC_HEADERS.map(h => (
                <th key={h} style={{ fontSize: 'var(--font-size-tiny)' }}>{h.replace(/-/g, ' ')}</th>
              ))}
              <th>Missing</th>
            </tr>
          </thead>
          <tbody>
            {findings.map((f: any, idx: number) => {
              const missing = f.missing_headers || [];
              const present = f.present_headers || {};
              const isHttps = f.https === true || f.https_ok === true;
              const score = isHttps ? Math.max(0, 100 - missing.length * 15) : 0;
              return (
                <tr key={`${f.name_path ?? ''}-${idx}`}>
                  <td>{f.name_path ?? '—'}</td>
                  <td>{isHttps ? '✅' : '❌'}</td>
                  <td>{score}%</td>
                  {SEC_HEADERS.map(h => (
                    <td key={h}>{h in present ? '✅' : '❌'}</td>
                  ))}
                  <td style={{ fontSize: 'var(--font-size-tiny)' }}>{missing.length ? missing.join(', ') : '—'}</td>
                </tr>
              );
            })}
          </tbody>
        </Table>
      </>
    );
  };

  return (
    <div className="app-main__content">
      <section>
        <Card>
          <h3 className="section-title" style={{ marginTop: 0 }}>
            Reports history
          </h3>
          {error && (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-error)', marginTop: 0 }}>
              {error}
            </p>
          )}
          {loadingList && (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', marginTop: 0 }}>Loading reports…</p>
          )}

          <div style={{ display: 'flex', gap: 12, marginTop: 8, marginBottom: 12, flexWrap: 'wrap' }}>
            <span className="field-label">Filter type</span>
            <select
              className="field-select"
              style={{ maxWidth: 220 }}
              value={filterType}
              onChange={e => setFilterType(e.target.value)}
            >
              <option value="all">All</option>
              <option value="functional">API</option>
              <option value="load">Load</option>
              <option value="security">Security</option>
              <option value="suite">Suite</option>
            </select>
          </div>

          <Table>
            <thead>
              <tr>
                <th>Type</th>
                <th>Collection</th>
                <th>Started</th>
                <th>Finished</th>
                <th>File</th>
              </tr>
            </thead>
            <tbody>
              {filteredReports.map(r => (
                <tr
                  key={r.id}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setSelected(r)}
                >
                  <td>{r.type}</td>
                  <td>{r.primary_collection ?? '—'}</td>
                  <td>{formatDateTimeUTC(r.started_at)}</td>
                  <td>{formatDateTimeUTC(r.finished_at)}</td>
                  <td>{r.filename}</td>
                </tr>
              ))}
            </tbody>
          </Table>
        </Card>
      </section>

      <section>
        <Card>
          <h3 className="section-title" style={{ marginTop: 0 }}>
            Selected report
          </h3>
          {loadingDetails && selected ? (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', margin: 0 }}>Loading report…</p>
          ) : selected && details ? (
            <div key={selected.id} className="report-view">
              <div className="report-view__summary">
                <span className="badge-pill">Type: {selected.type}</span>
                <span className="badge-pill">Collection: {selected.primary_collection ?? '—'}</span>
                <span className="badge-pill">Started: {formatDateTimeUTC(selected.started_at)}</span>
                <span className="badge-pill">Finished: {formatDateTimeUTC(selected.finished_at)}</span>
                {details && (
                  <span className="no-print">
                    <Button type="button" variant="outline" size="small" onClick={exportJson}>
                      Export JSON
                    </Button>
                    <Button type="button" variant="outline" size="small" onClick={exportPrint}>
                      Print / Save as PDF
                    </Button>
                  </span>
                )}
              </div>
              {details && details.type === 'functional' && (
                <Card className="report-section report-section--api">
                  <h3 className="report-section-title">API summary</h3>
                  {renderFunctionalBlock(details, { barColor: 'var(--brand-api)' })}
                </Card>
              )}
              {details && details.type === 'load' && (
                <Card className="report-section report-section--load">
                  <h3 className="report-section-title">Load summary</h3>
                  {renderLoadBlock(details, { barColor: 'var(--brand-load)' })}
                </Card>
              )}
              {details && details.type === 'security' && (
                <Card className="report-section report-section--security">
                  <h3 className="report-section-title">Security summary</h3>
                  {renderSecurityBlock(details)}
                </Card>
              )}
              {details && !['functional', 'load', 'security', 'suite'].includes(details.type) && (
                <p className="text-muted" style={{ marginTop: 12 }}>
                  Report type &quot;{details.type}&quot; has no dedicated view. Use Export JSON to inspect.
                </p>
              )}
              {details && details.type === 'suite' && (
                <>
                  {details.api && (
                    <Card key="suite-api" className="report-section report-section--api">
                      <h3 className="report-section-title">API results</h3>
                      {renderFunctionalBlock(details.api, { barColor: 'var(--brand-api)' })}
                    </Card>
                  )}
                  {details.load && (
                    <Card key="suite-load" className="report-section report-section--load">
                      <h3 className="report-section-title">Load results</h3>
                      {renderLoadBlock(details.load, { barColor: 'var(--brand-load)' })}
                    </Card>
                  )}
                  {details.security && (
                    <Card key="suite-security" className="report-section report-section--security">
                      <h3 className="report-section-title">Security results</h3>
                      {renderSecurityBlock(details.security)}
                    </Card>
                  )}
                </>
              )}
            </div>
          ) : selected && !details && !loadingDetails ? (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', margin: 0 }}>Could not load report.</p>
          ) : !selected ? (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', margin: 0 }}>
              Select a report from the history to see its summary.
            </p>
          ) : null}
        </Card>
      </section>
    </div>
  );
};

