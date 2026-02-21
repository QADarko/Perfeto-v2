import React, { useEffect, useMemo, useState } from 'react';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { Card } from '../components/ui/Card';
import { TrendResponse, TrendPoint } from '../types/api';
import { formatDateTimeUTC } from '../utils/reportFormat';

const TYPE_OPTIONS = ['all', 'functional', 'load', 'security', 'suite', 'single'];

function toDayKey(dateStr?: string | null): string | null {
  if (!dateStr) return null;
  const d = new Date(dateStr);
  if (Number.isNaN(d.getTime())) return null;
  return d.toISOString().slice(0, 10);
}

export const TrendsPage: React.FC = () => {
  const { currentWorkspace, collections } = useWorkspace();
  const authFetch = useAuthenticatedFetch();
  const [trend, setTrend] = useState<TrendResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [typeFilter, setTypeFilter] = useState('all');
  const [collectionFilter, setCollectionFilter] = useState('all');
  const workspaceId = currentWorkspace?.id ?? 'default';

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      const params = new URLSearchParams();
      params.set('workspace_id', workspaceId);
      if (typeFilter !== 'all') params.set('report_type', typeFilter);
      if (collectionFilter !== 'all') params.set('collection', collectionFilter);
      try {
        const res = await authFetch(`${API_BASE_URL}/api/trends?${params.toString()}`);
        const json = await res.json().catch(() => null);
        if (!res.ok || !json) {
          setTrend({ points: [], regressions: [], summary: { total_points: 0, regressions: 0 } });
          return;
        }
        setTrend(json as TrendResponse);
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [authFetch, workspaceId, typeFilter, collectionFilter]);

  const collectionOptions = useMemo(() => {
    const names = collections.map(c => c.name);
    return ['all', ...names];
  }, [collections]);

  const heatmap = useMemo(() => {
    if (!trend?.points?.length) return [];
    const byDay: Record<string, number[]> = {};
    trend.points.forEach((p: TrendPoint) => {
      const day = toDayKey(p.started_at);
      if (!day) return;
      const p95 = p.metrics?.load_p95_ms;
      if (typeof p95 === 'number') {
        byDay[day] = byDay[day] || [];
        byDay[day].push(p95);
      }
    });
    const days = Object.keys(byDay).sort().slice(-14);
    return days.map(day => {
      const vals = byDay[day] || [];
      const avg = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 0;
      return { day, avg };
    });
  }, [trend]);

  const maxHeat = Math.max(...heatmap.map(h => h.avg), 0);

  return (
    <div className="app-main__content">
      <section className="dashboard-welcome">
        <h1 className="page-title">Trends</h1>
        <p className="text-muted">Compare runs, detect regressions, and monitor performance drift.</p>
      </section>

      <Card style={{ marginBottom: 24 }}>
        <h3 className="section-title" style={{ marginTop: 0 }}>Filters</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))', gap: 12 }}>
          <label className="field">
            <span className="field-label">Type</span>
            <select className="field-select" value={typeFilter} onChange={e => setTypeFilter(e.target.value)}>
              {TYPE_OPTIONS.map(opt => (
                <option key={opt} value={opt}>{opt === 'all' ? 'All' : opt}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span className="field-label">Collection</span>
            <select className="field-select" value={collectionFilter} onChange={e => setCollectionFilter(e.target.value)}>
              {collectionOptions.map(opt => (
                <option key={opt} value={opt}>{opt === 'all' ? 'All' : opt}</option>
              ))}
            </select>
          </label>
        </div>
      </Card>

      <Card style={{ marginBottom: 24 }}>
        <h3 className="section-title" style={{ marginTop: 0 }}>Summary</h3>
        {loading ? (
          <p className="text-muted">Loading trends…</p>
        ) : (
          <div className="kpi-grid">
            <div className="kpi-card report-kpi">
              <div className="kpi-card__label">Total points</div>
              <div className="kpi-card__value">{trend?.summary?.total_points ?? 0}</div>
            </div>
            <div className="kpi-card report-kpi">
              <div className="kpi-card__label">Regressions</div>
              <div className="kpi-card__value">{trend?.summary?.regressions ?? 0}</div>
            </div>
            <div className="kpi-card report-kpi">
              <div className="kpi-card__label">Avg load P95</div>
              <div className="kpi-card__value">{trend?.summary?.avg_load_p95_ms ?? '—'}</div>
            </div>
            <div className="kpi-card report-kpi">
              <div className="kpi-card__label">Avg load RPS</div>
              <div className="kpi-card__value">{trend?.summary?.avg_load_rps ?? '—'}</div>
            </div>
          </div>
        )}
      </Card>

      <Card style={{ marginBottom: 24 }}>
        <h3 className="section-title" style={{ marginTop: 0 }}>Performance drift heatmap</h3>
        {heatmap.length === 0 ? (
          <p className="text-muted">No load data to render heatmap.</p>
        ) : (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(120px, 1fr))', gap: 8 }}>
            {heatmap.map(cell => {
              const intensity = maxHeat > 0 ? Math.min(1, cell.avg / maxHeat) : 0;
              const bg = `rgba(248, 113, 113, ${0.1 + intensity * 0.6})`;
              return (
                <div
                  key={cell.day}
                  style={{
                    padding: '8px 10px',
                    borderRadius: 10,
                    background: bg,
                    border: '1px solid var(--color-border-card)',
                    fontSize: 'var(--font-size-tiny)',
                  }}
                >
                  <div style={{ fontWeight: 700 }}>{cell.day}</div>
                  <div className="text-muted">Avg P95: {Math.round(cell.avg)} ms</div>
                </div>
              );
            })}
          </div>
        )}
      </Card>

      <Card>
        <h3 className="section-title" style={{ marginTop: 0 }}>Trend points</h3>
        {loading ? (
          <p className="text-muted">Loading…</p>
        ) : (
          <div className="report-section__content">
            <table className="table">
              <thead>
                <tr>
                  <th>Started</th>
                  <th>Type</th>
                  <th>Collection</th>
                  <th>Status</th>
                  <th>API failed</th>
                  <th>Load P95</th>
                  <th>Load RPS</th>
                  <th>Security weak</th>
                  <th>Quality gate</th>
                </tr>
              </thead>
              <tbody>
                {(trend?.points ?? []).slice().reverse().map(p => (
                  <tr key={p.id}>
                    <td>{formatDateTimeUTC(p.started_at)}</td>
                    <td>{p.type}</td>
                    <td>{p.collection ?? '—'}</td>
                    <td>{p.status ?? '—'}</td>
                    <td>{p.metrics?.api_failed ?? '—'}</td>
                    <td>{p.metrics?.load_p95_ms ?? '—'}</td>
                    <td>{p.metrics?.load_rps ?? '—'}</td>
                    <td>{p.metrics?.security_weak ?? '—'}</td>
                    <td>{p.quality_gate ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
