import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { KpiCard } from '../components/ui/KpiCard';
import { Card } from '../components/ui/Card';
import { Table } from '../components/ui/Table';
import { Button } from '../components/ui/Button';
import { StatusPill } from '../components/ui/StatusPill';
import { formatDurationMs, formatDateTimeUTC } from '../utils/reportFormat';

type ReportSummary = {
  id: string;
  filename: string;
  type: string;
  started_at?: string;
  finished_at?: string;
  primary_collection?: string | null;
  status?: string | null;
};

function parseDurationMs(started?: string, finished?: string): number | null {
  if (!started || !finished) return null;
  try {
    const a = new Date(started).getTime();
    const b = new Date(finished).getTime();
    if (Number.isNaN(a) || Number.isNaN(b)) return null;
    return Math.max(0, b - a);
  } catch {
    return null;
  }
}

export const DashboardPage: React.FC = () => {
  const { collections, selectedCollection, currentWorkspace } = useWorkspace();
  const authFetch = useAuthenticatedFetch();
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const workspaceId = currentWorkspace?.id ?? 'default';
  const navigate = useNavigate();

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const url = `${API_BASE_URL}/api/reports?workspace_id=${encodeURIComponent(workspaceId)}`;
        const res = await authFetch(url);
        const json = await res.json().catch(() => ({}));
        if (!res.ok) {
          setError((json.detail as string) || 'Failed to load reports');
          return;
        }
        setReports(Array.isArray(json) ? json : []);
      } catch (e: any) {
        setError(e?.message || 'Network error');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [authFetch, workspaceId]);

  const totalRuns = reports.length;
  const lastReport = reports[0] ?? null;
  const lastStatus = lastReport?.status ?? '—';
  const loadReports = reports.filter(r => r.type === 'load');
  const avgP95 = (() => {
    // Would need full report to get P95; show count of load runs for now
    if (loadReports.length === 0) return '—';
    return `${loadReports.length} load run(s)`;
  })();
  const failedEndpoints = (() => {
    const functional = reports.filter(r => r.type === 'functional');
    const failed = functional.filter(r => r.status === 'failed');
    return failed.length;
  })();

  return (
    <div className="app-main__content">
        <section className="dashboard-welcome">
          <h1 className="page-title">Dashboard</h1>
          <p className="text-muted">
            Workspace overview. Use the sidebar to manage collections or Import a Postman collection to run API, load, and security tests.
          </p>
        </section>

        {error && (
          <p className="text-muted" style={{ color: 'var(--color-error, #e57373)' }}>{error}</p>
        )}
        {loading && (
          <p className="text-muted" style={{ marginBottom: 16 }}>Loading…</p>
        )}

        <section className="kpi-grid">
          <KpiCard label="Total runs" value={String(totalRuns)} />
          <KpiCard label="Last run status" value={lastStatus === 'passed' ? 'Passed' : lastStatus === 'failed' ? 'Failed' : lastStatus === 'warning' ? 'Warning' : lastStatus} />
          <KpiCard label="Load runs" value={avgP95} />
          <KpiCard label="Failed (API runs)" value={String(failedEndpoints)} />
        </section>

        <section style={{ marginTop: 24 }}>
          <Card>
            <h3 className="section-title" style={{ marginTop: 0 }}>
              Collections in this workspace
            </h3>
            {collections.length === 0 ? (
              <p className="text-muted" style={{ margin: 0 }}>
                No collections yet. Click <strong>Import</strong> in the sidebar to add a Postman collection.
              </p>
            ) : (
              <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
                {collections.map(col => (
                  <li
                    key={col.name}
                    style={{
                      padding: '8px 0',
                      borderBottom: '1px solid var(--color-border-card)',
                      fontSize: 'var(--font-size-body)',
                    }}
                  >
                    <strong>{col.name}</strong>
                    <span style={{ color: 'var(--color-text-muted)', marginLeft: 8 }}>
                      ({col.requests.length} requests)
                    </span>
                    {selectedCollection === col.name && (
                      <span className="badge-pill" style={{ marginLeft: 8 }}>Selected</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </section>

        <section style={{ marginTop: 32 }}>
          <Card>
            <h3 className="section-title" style={{ marginTop: 0 }}>
              Recent runs
            </h3>
            {loading ? (
              <p className="text-muted" style={{ margin: 0 }}>Loading…</p>
            ) : reports.length === 0 ? (
              <p className="text-muted" style={{ margin: 0 }}>No runs yet. Run API, load, or security tests from the Run page.</p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <th>Project</th>
                    <th>Type</th>
                    <th>Status</th>
                    <th>Started</th>
                    <th>Duration</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {reports.slice(0, 20).map(r => {
                    const durMs = parseDurationMs(r.started_at, r.finished_at);
                    const status = (r.status === 'failed' || r.status === 'warning') ? r.status : 'passed';
                    return (
                      <tr key={r.id}>
                        <td>{r.primary_collection ?? '—'}</td>
                        <td>{r.type === 'functional' ? 'API' : r.type === 'suite' ? 'Suite' : r.type === 'single' ? 'Single request' : r.type}</td>
                        <td><StatusPill status={status} /></td>
                        <td>{r.started_at ? formatDateTimeUTC(r.started_at) : '—'}</td>
                        <td>{durMs != null ? formatDurationMs(durMs) : '—'}</td>
                        <td>
                          <Button
                            type="button"
                            variant="outline"
                            size="small"
                            onClick={() => navigate(`/reports?selected=${encodeURIComponent(r.id)}`)}
                          >
                            View report
                          </Button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </Table>
            )}
          </Card>
        </section>
      </div>
  );
};
