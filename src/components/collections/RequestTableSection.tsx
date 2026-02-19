import React from 'react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { Table } from '../ui/Table';
import type { RequestSummary } from '../layout/WorkspaceSidebar';

export type RunRequestMode = 'api' | 'load' | 'security' | 'api+load+security';

export interface RequestTableSectionProps {
  selectedCollection: string | null;
  currentRequests: RequestSummary[];
  onAddRequest: () => void;
  onEditRequest: (namePath: string) => void;
  onRunRequest: (req: RequestSummary, mode: RunRequestMode) => void;
}

const METHOD_STYLES: Record<string, string> = {
  GET: 'var(--method-get)',
  POST: 'var(--method-post)',
  PUT: 'var(--method-put)',
  PATCH: 'var(--method-patch)',
  DELETE: 'var(--method-delete)',
};

export const RequestTableSection: React.FC<RequestTableSectionProps> = ({
  selectedCollection,
  currentRequests,
  onAddRequest,
  onEditRequest,
  onRunRequest,
}) => {
  if (!selectedCollection) {
    return (
      <Card>
        <p className="text-muted" style={{ margin: 0 }}>
          Select a collection from the sidebar, or use <strong>Import</strong> to add a Postman collection.
        </p>
      </Card>
    );
  }

  return (
    <Card>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
        <h3 className="section-title" style={{ margin: 0 }}>
          {selectedCollection} — Requests
        </h3>
        <Button
          type="button"
          variant="primary"
          onClick={onAddRequest}
        >
          Add API request
        </Button>
      </div>
      {currentRequests.length === 0 ? (
        <p className="text-muted" style={{ margin: 0 }}>
          This collection has no requests. Click <strong>Add API request</strong> to create one, or Import a Postman collection.
        </p>
      ) : (
        <Table>
          <thead>
            <tr>
              <th>Method</th>
              <th>Request</th>
              <th>URL</th>
              <th style={{ width: 280 }}>Quick run</th>
              <th style={{ width: 100 }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {currentRequests.map(req => (
              <tr key={req.name_path}>
                <td>
                  <span
                    className="method-badge"
                    style={{
                      backgroundColor: METHOD_STYLES[req.method] ?? 'var(--color-text-muted)',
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
                    <Button variant="primary" type="button" onClick={() => onRunRequest(req, 'api')}>
                      Functional
                    </Button>
                    <Button variant="secondary" type="button" onClick={() => onRunRequest(req, 'load')}>
                      Load
                    </Button>
                    <Button variant="secondary" type="button" onClick={() => onRunRequest(req, 'security')}>
                      Security
                    </Button>
                    <Button variant="outline" type="button" onClick={() => onRunRequest(req, 'api+load+security')}>
                      Suite
                    </Button>
                  </div>
                </td>
                <td>
                  <Button type="button" variant="ghost" onClick={() => onEditRequest(req.name_path)}>
                    Edit
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </Table>
      )}
    </Card>
  );
};
