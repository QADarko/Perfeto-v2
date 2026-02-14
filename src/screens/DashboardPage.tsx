import React from 'react';
import { KpiCard } from '../components/ui/KpiCard';
import { Card } from '../components/ui/Card';
import { Table } from '../components/ui/Table';
import { StatusPill } from '../components/ui/StatusPill';
import { useWorkspace } from '../context/WorkspaceContext';

const mockRuns = [
  { id: 1, project: 'Default', type: 'API', status: 'passed', startedAt: '10:15', duration: '22s' },
  { id: 2, project: 'Default', type: 'Load', status: 'failed', startedAt: '09:40', duration: '60s' },
  { id: 3, project: 'Default', type: 'Suite', status: 'passed', startedAt: 'Yesterday', duration: '90s' },
] as const;

export const DashboardPage: React.FC = () => {
  const { collections, selectedCollection } = useWorkspace();

  return (
    <div className="app-main__content">
        <section className="dashboard-welcome">
          <h1 className="page-title">Dashboard</h1>
          <p className="text-muted">
            Workspace overview. Use the sidebar to manage collections or Import a Postman collection to run API, load, and security tests.
          </p>
        </section>

        <section className="kpi-grid">
          <KpiCard label="Total runs" value={128} />
          <KpiCard label="Last run status" value="Passed" />
          <KpiCard label="Avg P95 (load)" value="420 ms" />
          <KpiCard label="Failed endpoints" value={3} />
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
                      borderBottom: '1px solid var(--color-border-subtle)',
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
            <Table>
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Type</th>
                  <th>Status</th>
                  <th>Started</th>
                  <th>Duration</th>
                </tr>
              </thead>
              <tbody>
                {mockRuns.map(run => (
                  <tr key={run.id}>
                    <td>{run.project}</td>
                    <td>{run.type}</td>
                    <td>
                      <StatusPill status={run.status === 'failed' ? 'failed' : 'passed'} />
                    </td>
                    <td>{run.startedAt}</td>
                    <td>{run.duration}</td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card>
        </section>
      </div>
  );
};
