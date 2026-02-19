import React, { useState, useMemo, useEffect } from 'react';
import { useLocation } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { useToast } from '../context/ToastContext';
import { RunConfigPanel, RUN_MODES, MODES_INCLUDE_LOAD, parseMethod, type HttpMethod } from '../components/run/RunConfigPanel';
import { RunResponseSection } from '../components/run/RunResponseSection';
import type { RunResponse, RunPageState, RunMode } from '../types/api';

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
        <RunConfigPanel
          scope={scope}
          setScope={setScope}
          requestUrl={requestUrl}
          setRequestUrl={setRequestUrl}
          requestMethod={requestMethod}
          setRequestMethod={setRequestMethod}
          collectionName={collectionName}
          setCollectionName={setCollectionName}
          collectionOptions={collectionOptions}
          vus={vus}
          setVus={setVus}
          duration={duration}
          setDuration={setDuration}
          timeout={timeout}
          setTimeoutVal={setTimeoutVal}
          mode={mode}
          setMode={setMode}
          showLoadOptions={showLoadOptions}
          runStatus={runStatus}
          progress={progress}
          onRun={startRun}
          running={running}
          currentEnvironment={currentEnvironment}
        />
        <RunResponseSection
          error={error}
          lastResult={lastResult}
          scope={scope}
          collectionName={collectionName}
          mode={mode}
          showLoadOptions={showLoadOptions}
          vus={vus}
          duration={duration}
          requestUrl={requestUrl}
          currentEnvironment={currentEnvironment}
          onRetry={startRun}
          running={running}
        />
      </section>
    </div>
  );
};
