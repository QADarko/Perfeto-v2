import React from 'react';
import { useNavigate } from 'react-router-dom';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Table } from '../components/ui/Table';
import { useWorkspace } from '../context/WorkspaceContext';
import type { RequestSummary } from '../components/layout/WorkspaceSidebar';

export const CollectionsPage: React.FC = () => {
  const { collections, selectedCollection } = useWorkspace();
  const navigate = useNavigate();

  const currentRequests = React.useMemo(() => {
    const col = collections.find(c => c.name === selectedCollection);
    return col?.requests ?? [];
  }, [collections, selectedCollection]);

  const handleRunRequest = (req: RequestSummary, mode: string) => {
    navigate('/run', {
      state: {
        initialScope: 'single',
        initialUrl: req.url,
        initialMethod: req.method,
      },
    });
  };

  return (
    <div className="app-main__content">
        <section className="dashboard-welcome">
          <h1 className="page-title">Test collections</h1>
          <p className="text-muted">
            Select a collection in the sidebar to view and run its API requests. Use Quick run to execute functional, load, security, or full suite tests.
          </p>
        </section>

        {!selectedCollection ? (
          <Card>
            <p className="text-muted" style={{ margin: 0 }}>
              Select a collection from the sidebar, or use <strong>Import</strong> to add a Postman collection.
            </p>
          </Card>
        ) : (
          <Card>
            <h3 className="section-title" style={{ marginTop: 0 }}>
              {selectedCollection} — Requests
            </h3>
            {currentRequests.length === 0 ? (
              <p className="text-muted" style={{ margin: 0 }}>
                This collection has no requests.
              </p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <th>Method</th>
                    <th>Request</th>
                    <th>URL</th>
                    <th style={{ width: 280 }}>Quick run</th>
                  </tr>
                </thead>
                <tbody>
                  {currentRequests.map(req => (
                    <tr key={req.name_path}>
                      <td>
                        <span
                          className="method-badge"
                          style={{
                            backgroundColor:
                              req.method === 'GET'
                                ? 'var(--method-get)'
                                : req.method === 'POST'
                                  ? 'var(--method-post)'
                                  : req.method === 'PUT'
                                    ? 'var(--method-put)'
                                    : req.method === 'PATCH'
                                      ? 'var(--method-patch)'
                                      : req.method === 'DELETE'
                                        ? 'var(--method-delete)'
                                        : 'var(--color-text-muted)',
                          }}
                        >
                          {req.method}
                        </span>
                      </td>
                      <td>{req.name_path}</td>
                      <td style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis' }} title={req.url}>
                        {req.url}
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                          <Button
                            variant="primary"
                            type="button"
                            onClick={() => handleRunRequest(req, 'functional')}
                          >
                            Functional
                          </Button>
                          <Button variant="secondary" type="button">
                            Load
                          </Button>
                          <Button variant="secondary" type="button">
                            Security
                          </Button>
                          <Button variant="outline" type="button">
                            Suite
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Card>
        )}
      </div>
  );
};
