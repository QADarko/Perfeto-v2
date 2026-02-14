import React, { useEffect, useMemo, useRef, useState } from 'react';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { Card } from '../components/ui/Card';
import { KpiCard } from '../components/ui/KpiCard';
import { Table } from '../components/ui/Table';
import { PieChart } from '../components/ui/PieChart';
import { formatDuration, formatDateTimeUTC } from '../utils/reportFormat';

type ReportSummary = {
  id: string;
  filename: string;
  type: string;
  started_at?: string;
  finished_at?: string;
  primary_collection?: string | null;
};

export const ReportsPage: React.FC = () => {
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [selected, setSelected] = useState<ReportSummary | null>(null);
  const [details, setDetails] = useState<any | null>(null);
  const [filterType, setFilterType] = useState<string>('all');
  const [error, setError] = useState<string | null>(null);
  const authFetch = useAuthenticatedFetch();
  const selectedIdRef = useRef<string | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await authFetch(`${API_BASE_URL}/api/reports`);
        const json = await res.json().catch(() => ({}));
        if (!res.ok) {
          setError((json.detail as string) || 'Unable to load reports.');
          return;
        }
        setReports(Array.isArray(json) ? json : []);
        if (Array.isArray(json) && json.length) setSelected(json[0]);
      } catch (e: any) {
        setError(e?.message || 'Network error while loading reports.');
      }
    };
    load();
  }, [authFetch]);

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
    setDetails(null); // clear so we don't show previous report's content (avoids double pie when switching)
    const loadDetails = async () => {
      try {
        const res = await authFetch(`${API_BASE_URL}/api/reports/${reportId}`);
        const json = await res.json().catch(() => null);
        if (!res.ok || json == null) return;
        if (selectedIdRef.current === reportId) setDetails(json);
      } catch {
        // ignore
      }
    };
    loadDetails();
  }, [selected, authFetch]);

  const exportJson = () => {
    if (!selected || !details) return;
    const blob = new Blob([JSON.stringify(details, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${selected.filename.replace(/\.json$/i, '')}_export.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const exportPrint = () => {
    window.print();
  };

  const renderFunctionalBlock = (d: any) => (
    <>
      <div className="kpi-grid">
        <KpiCard label="Total" value={d.count ?? '—'} />
        <KpiCard label="Passed" value={d.passed ?? '—'} />
        <KpiCard label="Failed" value={d.failed ?? '—'} />
        <KpiCard label="Duration" value={formatDuration(d.started_at, d.finished_at)} />
      </div>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 24, marginTop: 16, flexWrap: 'wrap' }}>
        <PieChart passed={Number(d.passed) || 0} failed={Number(d.failed) || 0} label="API results" />
      </div>
      <h3 className="section-title">Details</h3>
      <Table>
        <thead>
          <tr>
            <th>Request</th>
            <th>Method</th>
            <th>Status</th>
            <th>ms</th>
            <th>OK</th>
            <th>Error</th>
          </tr>
        </thead>
        <tbody>
          {(d.results || []).map((r: any, idx: number) => (
            <tr key={idx}>
              <td>{r.name_path}</td>
              <td>{r.method}</td>
              <td>{r.status}</td>
              <td>{r.elapsed_ms}</td>
              <td>{r.ok ? '✅' : '❌'}</td>
              <td>{r.error || ''}</td>
            </tr>
          ))}
        </tbody>
      </Table>
    </>
  );

  const renderLoadBlock = (d: any) => {
    const byRequest = d.by_request || {};
    const rows = Object.entries(byRequest) as [string, any][];
    return (
      <>
        <div className="kpi-grid">
          <KpiCard label="VUs" value={d.vus ?? '—'} />
          <KpiCard label="Samples" value={d.samples ?? '—'} />
          <KpiCard label="P95" value={d.p95_ms != null ? `${d.p95_ms} ms` : '—'} />
          <KpiCard label="Duration" value={formatDuration(d.started_at, d.finished_at)} />
          <KpiCard label="Failed" value={d.failed ?? '—'} />
        </div>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 24, marginTop: 16, flexWrap: 'wrap' }}>
          <PieChart passed={Number(d.ok) || 0} failed={Number(d.failed) || 0} label="Samples" />
        </div>
        <h3 className="section-title">Details by request</h3>
        <Table>
          <thead>
            <tr>
              <th>Request</th>
              <th>Samples</th>
              <th>Avg ms</th>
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
                <td>{stats.p95_ms != null ? stats.p95_ms : '—'}</td>
                <td>{stats.failed ?? 0}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </>
    );
  };

  const renderSecurityBlock = (d: any) => {
    const findings = d.findings || [];
    return (
      <>
        <div className="kpi-grid">
          <KpiCard label="Endpoints" value={d.count ?? '—'} />
          <KpiCard label="HTTPS OK" value={d.https_ok ?? '—'} />
          <KpiCard label="Weak / missing" value={d.weak_or_missing ?? '—'} />
          <KpiCard label="Duration" value={formatDuration(d.started_at, d.finished_at)} />
        </div>
        <h3 className="section-title">Security findings</h3>
        <Table>
          <thead>
            <tr>
              <th>Request</th>
              <th>HTTPS</th>
              <th>Missing security headers</th>
            </tr>
          </thead>
          <tbody>
            {findings.map((f: any, idx: number) => (
              <tr key={idx}>
                <td>{f.name_path ?? '—'}</td>
                <td>{f.https ? '✅' : '❌'}</td>
                <td>{(f.missing_headers || []).length ? f.missing_headers.join(', ') : '—'}</td>
              </tr>
            ))}
          </tbody>
        </Table>
      </>
    );
  };

  return (
    <div className="app-main__content">
      <section style={{ marginTop: 24 }}>
        <Card>
          <h3 className="section-title" style={{ marginTop: 0 }}>
            Reports history
          </h3>
          {error && (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-error)', marginTop: 0 }}>
              {error}
            </p>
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

      <section style={{ marginTop: 24 }}>
        <Card>
          <h3 className="section-title" style={{ marginTop: 0 }}>
            Selected report
          </h3>
          {selected ? (
            <div key={selected.id}>
              <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12, marginBottom: 12 }}>
                <span className="badge-pill">Type: {selected.type}</span>
                <span className="badge-pill">Collection: {selected.primary_collection ?? '—'}</span>
                <span className="badge-pill">Started: {formatDateTimeUTC(selected.started_at)}</span>
                <span className="badge-pill">Finished: {formatDateTimeUTC(selected.finished_at)}</span>
                {details && (
                  <span className="no-print" style={{ marginLeft: 'auto', display: 'flex', gap: 8 }}>
                    <button type="button" className="field-select" style={{ padding: '6px 12px', cursor: 'pointer' }} onClick={exportJson}>
                      Export JSON
                    </button>
                    <button type="button" className="field-select" style={{ padding: '6px 12px', cursor: 'pointer' }} onClick={exportPrint}>
                      Print / Save as PDF
                    </button>
                  </span>
                )}
              </div>
              {details && details.type === 'functional' && renderFunctionalBlock(details)}
              {details && details.type === 'load' && renderLoadBlock(details)}
              {details && details.type === 'security' && renderSecurityBlock(details)}
              {details && details.type === 'suite' && (
                <>
                  <div className="kpi-grid">
                    {details.api && (
                      <>
                        <KpiCard label="API Passed" value={details.api.passed ?? '—'} />
                        <KpiCard label="API Failed" value={details.api.failed ?? '—'} />
                      </>
                    )}
                    {details.load && (
                      <>
                        <KpiCard label="Load P95" value={details.load.p95_ms != null ? `${details.load.p95_ms} ms` : '—'} />
                        <KpiCard label="Load Failed" value={details.load.failed ?? '—'} />
                      </>
                    )}
                    {details.security && (
                      <KpiCard label="Security weak" value={details.security.weak_or_missing ?? '—'} />
                    )}
                  </div>
                  {details.api && (
                    <div style={{ marginTop: 24 }}>
                      <h3 className="section-title">API results</h3>
                      <div style={{ marginBottom: 16 }}>
                        <PieChart passed={Number(details.api.passed) || 0} failed={Number(details.api.failed) || 0} label="API" />
                      </div>
                      <Table>
                        <thead>
                          <tr>
                            <th>Request</th>
                            <th>Method</th>
                            <th>Status</th>
                            <th>ms</th>
                            <th>OK</th>
                            <th>Error</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(details.api.results || []).map((r: any, idx: number) => (
                            <tr key={idx}>
                              <td>{r.name_path}</td>
                              <td>{r.method}</td>
                              <td>{r.status}</td>
                              <td>{r.elapsed_ms}</td>
                              <td>{r.ok ? '✅' : '❌'}</td>
                              <td>{r.error || ''}</td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  )}
                  {details.load && (
                    <div style={{ marginTop: 24 }}>
                      <h3 className="section-title">Load results</h3>
                      {(() => {
                        const byRequest = details.load.by_request || {};
                        const rows = Object.entries(byRequest) as [string, any][];
                        return (
                          <Table>
                            <thead>
                              <tr>
                                <th>Request</th>
                                <th>Samples</th>
                                <th>Avg ms</th>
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
                                  <td>{stats.p95_ms != null ? stats.p95_ms : '—'}</td>
                                  <td>{stats.failed ?? 0}</td>
                                </tr>
                              ))}
                            </tbody>
                          </Table>
                        );
                      })()}
                    </div>
                  )}
                  {details.security && (
                    <div style={{ marginTop: 24 }}>
                      <h3 className="section-title">Security results</h3>
                      <Table>
                        <thead>
                          <tr>
                            <th>Request</th>
                            <th>HTTPS</th>
                            <th>Missing security headers</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(details.security.findings || []).map((f: any, idx: number) => (
                            <tr key={idx}>
                              <td>{f.name_path ?? '—'}</td>
                              <td>{f.https ? '✅' : '❌'}</td>
                              <td>{(f.missing_headers || []).length ? f.missing_headers.join(', ') : '—'}</td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  )}
                </>
              )}
            </div>
          ) : (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', margin: 0 }}>
              Select a report from the history to see its summary.
            </p>
          )}
        </Card>
      </section>
    </div>
  );
};

