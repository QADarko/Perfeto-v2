import React, { useState, useMemo, useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { useToast } from '../context/ToastContext';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { StatusPill } from '../components/ui/StatusPill';
import type { RunResponse, RunPageState, RunMode } from '../types/api';
import { isRunPayloadLoad, isRunPayloadSuite } from '../types/api';

const RUN_MODES: RunMode[] = [
  'api',
  'load',
  'security',
  'api+load',
  'api+security',
  'load+security',
  'api+load+security',
];

const MODES_INCLUDE_LOAD: RunMode[] = ['load', 'api+load', 'load+security', 'api+load+security'];

function getRunPageState(state: unknown): RunPageState {
  if (state && typeof state === 'object' && !Array.isArray(state)) {
    const s = state as Record<string, unknown>;
    return {
      initialScope: s.initialScope === 'single' ? 'single' : s.initialScope === 'collection' ? 'collection' : undefined,
      initialUrl: typeof s.initialUrl === 'string' ? s.initialUrl : undefined,
      initialMethod: typeof s.initialMethod === 'string' ? s.initialMethod : undefined,
      initialMode: RUN_MODES.includes(s.initialMode as RunMode) ? (s.initialMode as RunMode) : undefined,
      initialCollectionName: typeof s.initialCollectionName === 'string' ? s.initialCollectionName : undefined,
    };
  }
  return {};
}

const VALID_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const;
type HttpMethod = (typeof VALID_METHODS)[number];

function parseMethod(value: unknown): HttpMethod {
  if (typeof value === 'string' && VALID_METHODS.includes(value as HttpMethod)) return value as HttpMethod;
  return 'GET';
}

export const RunPage: React.FC = () => {
  const location = useLocation();
  const { currentWorkspace, currentEnvironment, collections, selectedCollection } = useWorkspace();
  const state = useMemo(() => getRunPageState(location.state), [location.state]);

  const initialScope: 'collection' | 'single' = state.initialScope ?? 'collection';
  const initialUrl = state.initialUrl ?? 'https://api.example.com/endpoint';
  const initialMethod = parseMethod(state.initialMethod);
  const initialMode: RunMode = state.initialMode ?? 'api';
  const initialCollection = state.initialCollectionName ?? selectedCollection ?? (collections[0]?.name ?? null);

  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const [scope, setScope] = useState<'collection' | 'single'>(initialScope);
  const [requestUrl, setRequestUrl] = useState(initialUrl);
  const [requestMethod, setRequestMethod] = useState<HttpMethod>(initialMethod);
  const [collectionName, setCollectionName] = useState<string>(initialCollection ?? '');
  const [vus, setVus] = useState<number>(5);
  const [duration, setDuration] = useState<number>(5);
  const [timeout, setTimeoutVal] = useState<number>(30);
  const [lastResult, setLastResult] = useState<RunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<RunMode>(initialMode);
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();

  const collectionOptions = useMemo(() => collections.map(c => c.name), [collections]);
  const showLoadOptions = MODES_INCLUDE_LOAD.includes(mode);

  useEffect(() => {
    if (scope === 'collection' && collectionOptions.length > 0 && !collectionOptions.includes(collectionName)) {
      setCollectionName(collectionOptions[0]);
    }
  }, [scope, collectionOptions, collectionName]);

  useEffect(() => {
    setLastResult(null);
    setError(null);
  }, [mode, scope, collectionName]);

  const startRun = async () => {
    if (running) return;
    setLastResult(null);
    setError(null);
    setRunning(true);
    setProgress(0);

    try {
      setProgress(15);
      const body = {
        scope,
        mode,
        workspace_id: currentWorkspace?.id ?? 'default',
        environment: currentEnvironment || undefined,
        collection_name: scope === 'collection' && collectionName ? collectionName : undefined,
        url: scope === 'single' ? requestUrl : undefined,
        method: scope === 'single' ? requestMethod : undefined,
        timeout,
        vus: showLoadOptions ? vus : undefined,
        duration: showLoadOptions ? duration : undefined,
      };
      const res = await authFetch(`${API_BASE_URL}/api/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const raw = await res.json().catch(() => ({}));
      setProgress(90);

      if (!res.ok) {
        const msg = typeof (raw as { detail?: string }).detail === 'string' ? (raw as { detail: string }).detail : 'Run failed.';
        setError(msg);
        setLastResult(null);
      } else {
        setLastResult(raw as RunResponse);
        const status = (raw as RunResponse).ui_status;
        addToast(status === 'passed' ? 'Run completed successfully' : status === 'warning' ? 'Run completed with warnings' : 'Run completed with failures', status === 'passed' ? 'success' : status === 'warning' ? 'info' : 'error');
      }
    } catch (e: unknown) {
      const message = e instanceof Error ? e.message : 'Network error.';
      const isDev = (import.meta as any).env?.DEV;
      if (message === 'Failed to fetch' || message.toLowerCase().includes('fetch')) {
        setError(isDev ? `Backend unreachable at ${API_BASE_URL}. Start the server (e.g. npm run dev:backend) and click Retry.` : 'Service temporarily unavailable. Please try again.');
      } else if (message.toLowerCase().includes('auth') || message.includes('401')) {
        setError('Session expired. Sign in again.');
      } else {
        setError(message);
      }
      setLastResult(null);
    } finally {
      setRunning(false);
      setProgress(100);
    }
  };

  const runStatus: 'queued' | 'running' | 'passed' | 'failed' | 'warning' =
    running ? 'running' : lastResult ? (lastResult.ui_status as 'passed' | 'failed' | 'warning') : 'queued';

  return (
    <div className="app-main__content">
      <section style={{ marginTop: 24, display: 'flex', flexDirection: 'column', gap: 24 }}>
        <Card>
          <h3 className="section-title" style={{ marginTop: 0 }}>
            Run configuration
          </h3>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(160px, 1fr))', gap: 16, marginTop: 8 }}>
            <label className="field">
              <span className="field-label">Scope</span>
              <select
                className="field-select"
                value={scope}
                onChange={e => setScope(e.target.value === 'single' ? 'single' : 'collection')}
              >
                <option value="collection">Collection (automation)</option>
                <option value="single">Manual API test</option>
              </select>
            </label>
            <label className="field">
              <span className="field-label">Environment</span>
              <div className="badge-pill badge-pill--env" style={{ marginTop: 4, display: 'inline-block' }}>
                {currentEnvironment || 'PROD'}
              </div>
              <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)', display: 'block', marginTop: 4 }}>
                Change in header
              </span>
            </label>
            {showLoadOptions && (
              <>
                <label className="field">
                  <span className="field-label">VUs</span>
                  <input
                    className="field-input"
                    type="number"
                    value={vus}
                    min={1}
                    max={20}
                    onChange={e => setVus(Math.min(20, Math.max(1, Number(e.target.value) || 1)))}
                  />
                  <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)' }}>Max 20 (safety cap)</span>
                </label>
                <label className="field">
                  <span className="field-label">Duration (s)</span>
                  <input
                    className="field-input"
                    type="number"
                    value={duration}
                    min={1}
                    onChange={e => setDuration(Math.max(1, Number(e.target.value) || 1))}
                  />
                </label>
              </>
            )}
            <label className="field">
              <span className="field-label">Timeout (s)</span>
              <input
                className="field-input"
                type="number"
                value={timeout}
                min={1}
                onChange={e => setTimeoutVal(Math.max(1, Number(e.target.value) || 1))}
              />
            </label>
          </div>

          <div style={{ marginTop: 16, display: 'flex', gap: 12, flexWrap: 'wrap' }}>
            <span className="field-label">Test types</span>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              {RUN_MODES.map(m => (
                <Button
                  key={m}
                  type="button"
                  variant={mode === m ? 'primary' : 'outline'}
                  onClick={() => setMode(m)}
                >
                  {m.replace('+', ' + ')}
                </Button>
              ))}
            </div>
          </div>

          <div style={{ marginTop: 16, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 16 }}>
            {scope === 'single' ? (
              <>
                <label className="field">
                  <span className="field-label">Method</span>
                  <select
                    className="field-select"
                    value={requestMethod}
                    onChange={e => setRequestMethod(parseMethod(e.target.value))}
                  >
                    {VALID_METHODS.map(m => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </select>
                </label>
                <label className="field" style={{ gridColumn: 'span 2' }}>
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
              <label className="field" style={{ gridColumn: 'span 2' }}>
                <span className="field-label">Collection</span>
                <select
                  className="field-select"
                  value={collectionName}
                  onChange={e => setCollectionName(e.target.value)}
                >
                  {collectionOptions.length === 0 ? (
                    <option value="">No collections — import first</option>
                  ) : (
                    collectionOptions.map(name => (
                      <option key={name} value={name}>{name}</option>
                    ))
                  )}
                </select>
              </label>
            )}
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 24 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span className={`run-status-dot run-status-dot--${runStatus}`} />
              <StatusPill status={runStatus} />
            </div>
            <Button type="button" size="large" onClick={startRun} loading={running} disabled={scope === 'collection' && !collectionName}>
              Run test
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
            <div style={{ marginBottom: 12 }}>
              <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-error)', marginTop: 0, marginBottom: 8 }}>
                {error}
              </p>
              <Button type="button" variant="outline" onClick={startRun} disabled={running}>
                Retry
              </Button>
            </div>
          )}
          {lastResult ? (
            <div>
              <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', marginTop: 0, marginBottom: 8 }}>
                You ran: {mode.replace('+', ' + ')} • Env: {currentEnvironment || 'PROD'}
                {scope === 'collection' && collectionName ? ` • Collection: ${collectionName}` : ''}
                {showLoadOptions ? ` • VUs: ${vus} • Duration: ${duration}s` : ''}
              </p>
              <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 12, flexWrap: 'wrap' }}>
                <StatusPill status={lastResult.ui_status as 'passed' | 'failed' | 'warning'} />
                <span style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
                  {scope === 'single' ? `Single request (${requestUrl || 'URL'})` : `Collection: ${collectionName || '—'}`}
                </span>
              </div>
              {(() => {
                const p = lastResult.payload;
                const load = isRunPayloadLoad(p) ? p : isRunPayloadSuite(p) && p.load ? p.load : null;
                if (load && (load.samples != null || load.rps != null)) {
                  return (
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(100px, 1fr))', gap: 12, marginBottom: 16 }}>
                      {load.samples != null && <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}><div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Samples</div><div style={{ fontWeight: 700 }}>{load.samples}</div></div>}
                      {load.rps != null && <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}><div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Throughput</div><div style={{ fontWeight: 700 }}>{load.rps} RPS</div></div>}
                      {load.p50_ms != null && <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}><div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>P50</div><div style={{ fontWeight: 700 }}>{load.p50_ms} ms</div></div>}
                      {load.p95_ms != null && <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}><div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>P95</div><div style={{ fontWeight: 700 }}>{load.p95_ms} ms</div></div>}
                      {load.p99_ms != null && <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}><div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>P99</div><div style={{ fontWeight: 700 }}>{load.p99_ms} ms</div></div>}
                      {load.failed != null && <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}><div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Errors</div><div style={{ fontWeight: 700 }}>{load.failed}</div></div>}
                      {load.error_rate_pct != null && <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}><div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Error %</div><div style={{ fontWeight: 700 }}>{load.error_rate_pct}%</div></div>}
                    </div>
                  );
                }
                return null;
              })()}
              <pre
                style={{
                  margin: 0,
                  padding: '12px 14px',
                  borderRadius: 12,
                  border: '1px solid var(--color-border-card)',
                  background: 'var(--color-panel-secondary)',
                  fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace',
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
              No runs yet. Configure scope and start a run to see the response here.
            </p>
          ) : null}
        </Card>
      </section>
    </div>
  );
};
