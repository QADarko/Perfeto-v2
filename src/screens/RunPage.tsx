import React, { useState } from 'react';
import { useLocation } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { StatusPill } from '../components/ui/StatusPill';

export const RunPage: React.FC = () => {
  const location = useLocation();
  const state = (location.state as any) || {};

  const initialScope: 'collection' | 'single' = state.initialScope === 'single' ? 'single' : 'collection';
  const initialUrl: string = state.initialUrl || 'https://api.example.com/endpoint';
  const validMethods = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const;
  const initialMethod = validMethods.includes(state.initialMethod) ? state.initialMethod : 'GET';

  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const [scope, setScope] = useState<'collection' | 'single'>(initialScope);
  const [requestUrl, setRequestUrl] = useState(initialUrl);
  const [requestMethod, setRequestMethod] = useState<'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'>(initialMethod);
  const [collectionName, setCollectionName] = useState('Default collection');
  const [vus, setVus] = useState<number>(5);
  const [duration, setDuration] = useState<number>(5);
  const [timeout, setTimeoutVal] = useState<number>(30);
  const [lastResult, setLastResult] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<
    'api' | 'load' | 'security' | 'api+load' | 'api+security' | 'load+security' | 'api+load+security'
  >('api');
  const authFetch = useAuthenticatedFetch();

  const startRun = async () => {
    if (running) return;
    setRunning(true);
    setProgress(0);
    setError(null);

    try {
      setProgress(15);
      const res = await authFetch(`${API_BASE_URL}/api/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(
          {
            scope,
            mode,
            url: scope === 'single' ? requestUrl : undefined,
            method: scope === 'single' ? requestMethod : undefined,
            timeout,
            vus,
            duration,
          },
        ),
      });
      const json = await res.json().catch(() => ({}));
      setProgress(90);

      if (!res.ok) {
        setError((json.detail as string) || 'Run failed.');
        setLastResult(null);
      } else {
        setLastResult(json);
      }
    } catch (e: any) {
      setError(e?.message || 'Network error.');
      setLastResult(null);
    } finally {
      setRunning(false);
      setProgress(100);
    }
  };

  const status: 'queued' | 'running' | 'passed' =
    running ? 'running' : progress === 100 && lastResult ? 'passed' : 'queued';

  return (
    <div className="app-main__content">
      <section style={{ marginTop: 24, display: 'flex', flexDirection: 'column', gap: 24 }}>
        <Card>
          <h3 className="section-title" style={{ marginTop: 0 }}>
            Run configuration
          </h3>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 16, marginTop: 8 }}>
            <label className="field">
              <span className="field-label">Scope</span>
              <select
                className="field-select"
                value={scope}
                onChange={e => setScope(e.target.value === 'single' ? 'single' : 'collection')}
              >
                <option value="collection">Collection</option>
                <option value="single">Single request</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Environment</span>
              <select className="field-select">
                <option>PROD</option>
                <option>STAGE</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">VUs</span>
              <input
                className="field-input"
                type="number"
                value={vus}
                min={1}
                onChange={e => setVus(Number(e.target.value) || 1)}
              />
            </label>
            <label className="field">
              <span className="field-label">Duration (s)</span>
              <input
                className="field-input"
                type="number"
                value={duration}
                min={1}
                onChange={e => setDuration(Number(e.target.value) || 1)}
              />
            </label>
            <label className="field">
              <span className="field-label">Timeout (s)</span>
              <input
                className="field-input"
                type="number"
                value={timeout}
                min={1}
                onChange={e => setTimeoutVal(Number(e.target.value) || 1)}
              />
            </label>
          </div>

          <div style={{ marginTop: 16, display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            <span className="field-label">Test types</span>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <Button
                type="button"
                variant={mode === 'api' ? 'primary' : 'outline'}
                onClick={() => setMode('api')}
              >
                API
              </Button>
              <Button
                type="button"
                variant={mode === 'load' ? 'primary' : 'outline'}
                onClick={() => setMode('load')}
              >
                Load
              </Button>
              <Button
                type="button"
                variant={mode === 'security' ? 'primary' : 'outline'}
                onClick={() => setMode('security')}
              >
                Security
              </Button>
              <Button
                type="button"
                variant={mode === 'api+load' ? 'primary' : 'outline'}
                onClick={() => setMode('api+load')}
              >
                API + Load
              </Button>
              <Button
                type="button"
                variant={mode === 'api+security' ? 'primary' : 'outline'}
                onClick={() => setMode('api+security')}
              >
                API + Security
              </Button>
              <Button
                type="button"
                variant={mode === 'load+security' ? 'primary' : 'outline'}
                onClick={() => setMode('load+security')}
              >
                Load + Security
              </Button>
              <Button
                type="button"
                variant={mode === 'api+load+security' ? 'primary' : 'outline'}
                onClick={() => setMode('api+load+security')}
              >
                API + Load + Security
              </Button>
            </div>
          </div>

          <div style={{ marginTop: 16, display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 16 }}>
            {scope === 'single' ? (
              <>
                <label className="field">
                  <span className="field-label">Method</span>
                  <select
                    className="field-select"
                    value={requestMethod}
                    onChange={e =>
                      setRequestMethod((e.target.value as any) || 'GET')
                    }
                  >
                    <option value="GET">GET</option>
                    <option value="POST">POST</option>
                    <option value="PUT">PUT</option>
                    <option value="PATCH">PATCH</option>
                    <option value="DELETE">DELETE</option>
                  </select>
                </label>
                <label className="field">
                  <span className="field-label">Request URL</span>
                  <input
                    className="field-input"
                    type="url"
                    value={requestUrl}
                    onChange={e => setRequestUrl(e.target.value)}
                    placeholder="https://api.example.com/endpoint"
                  />
                </label>
              </>
            ) : (
              <label className="field">
                <span className="field-label">Collection</span>
                <select
                  className="field-select"
                  value={collectionName}
                  onChange={e => setCollectionName(e.target.value)}
                >
                  <option value="Default collection">Default collection</option>
                  <option value="Smoke tests">Smoke tests</option>
                  <option value="Regression">Regression</option>
                </select>
              </label>
            )}
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 24 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span className={`run-status-dot run-status-dot--${status}`} />
              <StatusPill status={status === 'queued' ? 'queued' : status === 'running' ? 'running' : 'passed'} />
            </div>
            <Button type="button" onClick={startRun} loading={running}>
              Start run
            </Button>
          </div>

          <div style={{ marginTop: 16 }}>
            <div className="progress-bar">
              <div className="progress-bar__value" style={{ width: `${progress}%` }} />
            </div>
          </div>
        </Card>

        <Card>
          <h3 className="section-title" style={{ marginTop: 0 }}>
            Response
          </h3>
          {error && (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-error)', marginTop: 0 }}>
              {error}
            </p>
          )}
          {lastResult ? (
            <div>
              <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 12, flexWrap: 'wrap' }}>
                <StatusPill status={lastResult.ui_status === 'failed' ? 'failed' : 'passed'} />
                <span style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
                  Scope:{' '}
                  {scope === 'single' ? `Single request (${requestUrl || 'URL not set'})` : `Collection (${collectionName})`}
                </span>
              </div>
              <pre
                style={{
                  margin: 0,
                  padding: '12px 14px',
                  borderRadius: 12,
                  border: '1px solid var(--color-border-subtle)',
                  background: 'var(--color-panel-secondary)',
                  fontFamily:
                    'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace',
                  fontSize: '12px',
                  maxHeight: 260,
                  overflow: 'auto',
                }}
              >
                {JSON.stringify(lastResult.payload, null, 2)}
              </pre>
            </div>
          ) : !error ? (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', margin: 0 }}>
              No runs yet. Configure a scope and start a run to see the response summary here.
            </p>
          ) : null}
        </Card>
      </section>
    </div>
  );
};

