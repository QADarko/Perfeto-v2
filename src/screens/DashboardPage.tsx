import React, { useEffect, useState } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch, useAuth } from '../context/AuthContext';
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

type DashboardStats = {
  total_runs: number;
  success_rate_pct: number | null;
  avg_response_time_ms: number | null;
  active_vulnerabilities: number;
  last_load_p95_ms: number | null;
  last_load_rps: number | null;
  sla_status: 'green' | 'yellow' | 'red' | 'unknown';
  runs_last_7_days: number;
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

const slaStatusLabel: Record<DashboardStats['sla_status'], string> = {
  green: 'Healthy',
  yellow: 'Degraded',
  red: 'Breached',
  unknown: 'No data',
};

export const DashboardPage: React.FC = () => {
  const { collections, selectedCollection, currentWorkspace } = useWorkspace();
  const authFetch = useAuthenticatedFetch();
  const { isAuthenticated } = useAuth();
  const location = useLocation();
  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const workspaceId = currentWorkspace?.id ?? 'default';
  const navigate = useNavigate();

  useEffect(() => {
    if (!isAuthenticated || location.pathname !== '/dashboard') return;
    const ac = new AbortController();
    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const [reportsRes, statsRes] = await Promise.all([
          authFetch(`${API_BASE_URL}/api/reports?workspace_id=${encodeURIComponent(workspaceId)}`, { signal: ac.signal }),
          authFetch(`${API_BASE_URL}/api/dashboard/stats?workspace_id=${encodeURIComponent(workspaceId)}`, { signal: ac.signal }),
        ]);
        if (ac.signal.aborted) return;
        const reportsJson = await reportsRes.json().catch(() => ({}));
        const statsJson = await statsRes.json().catch(() => ({}));
        if (!reportsRes.ok) {
          setError((reportsJson.detail as string) || 'Failed to load reports');
          return;
        }
        setReports(Array.isArray(reportsJson) ? reportsJson : []);
        if (statsRes.ok) {
          setStats(statsJson as DashboardStats);
        } else {
          setStats(null);
        }
      } catch (e: any) {
        if (ac.signal.aborted || e?.name === 'AbortError') return;
        setError(e?.message || 'Network error');
      } finally {
        if (!ac.signal.aborted) setLoading(false);
      }
    };
    load();
    return () => ac.abort();
  }, [isAuthenticated, location.pathname, authFetch, workspaceId]);

  const lastReport = reports[0] ?? null;
  const lastStatus = lastReport?.status ?? '—';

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

        {stats ? (
          <section className="kpi-grid kpi-grid--dashboard">
            <KpiCard
              label="Total runs"
              value={String(stats.total_runs)}
              meta={stats.runs_last_7_days > 0 ? `${stats.runs_last_7_days} in last 7 days` : undefined}
            />
            <KpiCard
              label="Success rate"
              value={stats.success_rate_pct != null ? `${stats.success_rate_pct}%` : '—'}
            />
            <KpiCard
              label="Avg response time"
              value={stats.avg_response_time_ms != null ? `${Math.round(stats.avg_response_time_ms)} ms` : '—'}
            />
            <KpiCard
              label="Active vulnerabilities"
              value={String(stats.active_vulnerabilities)}
            />
            <KpiCard
              label="Last load"
              value={
                stats.last_load_p95_ms != null || stats.last_load_rps != null
                  ? [
                      stats.last_load_p95_ms != null ? `P95 ${stats.last_load_p95_ms} ms` : null,
                      stats.last_load_rps != null ? `${stats.last_load_rps} RPS` : null,
                    ]
                      .filter(Boolean)
                      .join(' · ')
                  : '—'
              }
            />
            <Card className="kpi-card sla-badge">
              <div className="kpi-card__label">SLA health</div>
              <div className="sla-badge__row">
                <div
                  className={`sla-badge__indicator sla-badge__indicator--${stats.sla_status}`}
                  title={stats.sla_status === 'green' ? 'P95 within target' : stats.sla_status === 'red' ? 'P95 above threshold' : 'P95 degraded'}
                  aria-label={`SLA status: ${slaStatusLabel[stats.sla_status]}`}
                />
                <span className="sla-badge__value">{slaStatusLabel[stats.sla_status]}</span>
              </div>
            </Card>
            <KpiCard
              label="Last run status"
              value={lastStatus === 'passed' ? 'Passed' : lastStatus === 'failed' ? 'Failed' : lastStatus === 'warning' ? 'Warning' : lastStatus}
            />
          </section>
        ) : (
          <section className="kpi-grid kpi-grid--dashboard">
            <KpiCard label="Total runs" value={String(reports.length)} />
            <KpiCard
              label="Last run status"
              value={lastStatus === 'passed' ? 'Passed' : lastStatus === 'failed' ? 'Failed' : lastStatus === 'warning' ? 'Warning' : lastStatus}
            />
          </section>
        )}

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
