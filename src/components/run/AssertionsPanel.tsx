import React, { useState } from 'react';
import { Button } from '../ui/Button';
import type { ResponseView } from '../../types/api';
import type { AssertionSpec } from '../../types/api';

export interface AssertionsPanelProps {
  view: ResponseView;
  assertions: AssertionSpec[];
  onAssertionsChange: (specs: AssertionSpec[]) => void;
  onCopySpec?: () => void;
}

export const AssertionsPanel: React.FC<AssertionsPanelProps> = ({
  view,
  assertions,
  onAssertionsChange,
  onCopySpec,
}) => {
  const [jsonPath, setJsonPath] = useState('$.data');
  const [maxMs, setMaxMs] = useState(String(view.elapsed_ms + 50));
  const [headerName, setHeaderName] = useState('content-type');

  const add = (spec: AssertionSpec) => {
    onAssertionsChange([...assertions, spec]);
  };

  const remove = (index: number) => {
    onAssertionsChange(assertions.filter((_, i) => i !== index));
  };

  return (
    <div className="assertions-panel" style={{ marginTop: 16 }}>
      <h4 style={{ margin: '0 0 10px', fontSize: 'var(--font-size-body)' }}>Assertions (test spec)</h4>
      <p style={{ color: 'var(--color-text-muted)', fontSize: 'var(--font-size-small)', margin: '0 0 12px' }}>
        One-click add; stored as JSON for Playwright/Pytest later.
      </p>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 12 }}>
        <Button type="button" variant="outline" size="small" onClick={() => add({ type: 'status', expected: view.status ?? 200 })}>
          Status is {view.status ?? 200}
        </Button>
        <Button type="button" variant="outline" size="small" onClick={() => add({ type: 'max_ms', max_ms: view.elapsed_ms + 100 })}>
          Response time &lt; {view.elapsed_ms + 100} ms
        </Button>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <input
            type="text"
            placeholder="$.path"
            value={jsonPath}
            onChange={e => setJsonPath(e.target.value)}
            style={{ width: 120, padding: '6px 8px', borderRadius: 6, border: '1px solid var(--color-border-card)', fontSize: 12 }}
          />
          <Button type="button" variant="outline" size="small" onClick={() => add({ type: 'jsonpath_exists', path: jsonPath.trim() || '$.data' })}>
            JSON path exists
          </Button>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <input
            type="text"
            placeholder="Header name"
            value={headerName}
            onChange={e => setHeaderName(e.target.value)}
            style={{ width: 120, padding: '6px 8px', borderRadius: 6, border: '1px solid var(--color-border-card)', fontSize: 12 }}
          />
          <Button type="button" variant="outline" size="small" onClick={() => add({ type: 'header_exists', name: headerName.trim() || 'content-type' })}>
            Header exists
          </Button>
        </div>
      </div>
      <div style={{ marginBottom: 8 }}>
        <label style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>Max response time (ms)</label>
        <input
          type="number"
          min={1}
          value={maxMs}
          onChange={e => setMaxMs(e.target.value)}
          style={{ marginLeft: 8, width: 80, padding: '4px 8px', borderRadius: 6, border: '1px solid var(--color-border-card)' }}
        />
        <Button type="button" variant="outline" size="small" style={{ marginLeft: 8 }} onClick={() => add({ type: 'max_ms', max_ms: parseInt(maxMs, 10) || 500 })}>
          Add max_ms
        </Button>
      </div>
      {assertions.length > 0 && (
        <div style={{ marginTop: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
            <strong style={{ fontSize: 12 }}>Current spec ({assertions.length})</strong>
            {onCopySpec && (
              <Button type="button" variant="ghost" size="small" onClick={onCopySpec}>
                Copy JSON spec
              </Button>
            )}
          </div>
          <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
            {assertions.map((a, i) => (
              <li key={i} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '4px 0', fontSize: 12 }}>
                <span style={{ color: 'var(--color-text-muted)' }}>
                  {a.type === 'status' && `status === ${a.expected}`}
                  {a.type === 'max_ms' && `elapsed_ms < ${a.max_ms}`}
                  {a.type === 'jsonpath_exists' && `jsonpath_exists ${a.path}`}
                  {a.type === 'header_exists' && `header_exists ${a.name}`}
                  {a.type === 'header_eq' && `header ${a.name} === ${a.value}`}
                  {a.type === 'jsonpath_eq' && `jsonpath ${a.path} === ${String(a.value)}`}
                  {a.type === 'jsonpath_contains' && `jsonpath ${a.path} contains ${a.substring}`}
                </span>
                <button type="button" onClick={() => remove(i)} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--color-error)', fontSize: 11 }}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};
