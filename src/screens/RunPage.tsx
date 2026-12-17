import React, { useState, useMemo, useEffect, useCallback } from 'react';
import { useLocation } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { useToast } from '../context/ToastContext';
import { RunConfigPanel, RUN_MODES } from '../components/run/RunConfigPanel';
import {
  addTestType,
  buildRunOptions,
  describeRun,
  findOptionError,
  isScheduled,
  modeIncludes,
  type AdvancedLoad,
  type AdvancedSecurity,
} from '../components/run/runOptions';
import {
  apiErrorMessage,
  buildManualRequest,
  findMissingVariables,
  findVariables,
  loadVariables,
  parseMethod,
  saveVariables,
  splitSavedHeaders,
  type BodyContentType,
  type HeaderRow,
  type HttpMethod,
  type SentRequestBody,
} from '../components/run/manualRequest';
import { RunResponseSection } from '../components/run/RunResponseSection';
import { isRunPayloadScheduled, type RunResponse, type RunPageState, type RunMode } from '../types/api';

function getRunPageState(state: unknown): RunPageState {
  if (state && typeof state === 'object' && !Array.isArray(state)) {
    const s = state as Record<string, unknown>;
    return {
      initialScope: s.initialScope === 'single' ? 'single' : s.initialScope === 'collection' ? 'collection' : undefined,
      initialUrl: typeof s.initialUrl === 'string' ? s.initialUrl : undefined,
      initialMethod: typeof s.initialMethod === 'string' ? s.initialMethod : undefined,
      initialNamePath: typeof s.initialNamePath === 'string' ? s.initialNamePath : undefined,
      initialWorkspaceId: typeof s.initialWorkspaceId === 'string' ? s.initialWorkspaceId : undefined,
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
  const [requestBody, setRequestBody] = useState('');
  const [bodyContentType, setBodyContentType] = useState<BodyContentType>('application/json');
  const [requestHeaders, setRequestHeaders] = useState<HeaderRow[]>([]);
  const [loadingSaved, setLoadingSaved] = useState(false);
  const [sentRequest, setSentRequest] = useState<SentRequestBody>({});
  const [collectionName, setCollectionName] = useState<string>(initialCollection ?? '');
  const [vus, setVus] = useState<number>(5);
  const [duration, setDuration] = useState<number>(5);
  const [rampUpSeconds, setRampUpSeconds] = useState<number>(0);
  const [timeout, setTimeoutVal] = useState<number>(30);
  const [lastResult, setLastResult] = useState<RunResponse | null>(null);
  const [previousResult, setPreviousResult] = useState<RunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mode, setModeState] = useState<RunMode>(initialMode);
  const [advancedLoad, setAdvancedLoadState] = useState<AdvancedLoad>({
    enabled: false,
    stagesMode: false,
    stageProfile: '10s:5, 30s:20',
    stressMode: false,
    stressErrorRate: 2,
    stressStepVus: 5,
    stressStepDuration: 10,
    stressMaxDuration: 60,
    slaMonitoring: false,
    slaP95Ms: 200,
    slaErrorPct: 1,
    autoFail: false,
    scheduleEnabled: false,
    scheduleAt: '',
    scheduleCron: '',
  });
  const [advancedSecurity, setAdvancedSecurityState] = useState<AdvancedSecurity>({
    enabled: false,
    activeScan: false,
    injectionDetection: false,
    parameterFuzzing: false,
    dependencyScan: false,
    tlsValidation: false,
    includeWrites: false,
  });

  // An advanced pack belongs to its test type: switching it on adds the test, and removing the test switches it off.
  const setAdvancedLoad = (next: AdvancedLoad) => {
    setAdvancedLoadState(next);
    if (next.enabled) setModeState(m => addTestType(m, 'load'));
  };
  const setAdvancedSecurity = (next: AdvancedSecurity) => {
    setAdvancedSecurityState(next);
    if (next.enabled) setModeState(m => addTestType(m, 'security'));
  };
  // Permission to change data is given for one target at a time.
  useEffect(() => {
    setAdvancedSecurityState(v => (v.includeWrites ? { ...v, includeWrites: false } : v));
  }, [scope, collectionName, requestUrl, requestMethod, currentWorkspace?.id, currentEnvironment]);
  const setMode = useCallback((next: RunMode) => {
    setModeState(next);
    if (!modeIncludes(next, 'load')) setAdvancedLoadState(v => ({ ...v, enabled: false }));
    if (!modeIncludes(next, 'security')) setAdvancedSecurityState(v => ({ ...v, enabled: false }));
  }, []);
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();

  const collectionOptions = useMemo(() => collections.map(c => c.name), [collections]);
  const showLoadOptions = modeIncludes(mode, 'load');
  const runOptions = { mode, vus, duration, rampUp: rampUpSeconds, load: advancedLoad, security: advancedSecurity };

  useEffect(() => {
    if (scope === 'collection' && collectionOptions.length > 0 && !collectionOptions.includes(collectionName)) {
      setCollectionName(collectionOptions[0]);
    }
  }, [scope, collectionOptions, collectionName]);

  useEffect(() => {
    setLastResult(null);
    setError(null);
  }, [mode, scope, collectionName]);

  // Opening a saved request, also while already on this page, replaces the whole manual request.
  useEffect(() => {
    if (state.initialScope !== 'single' || state.initialUrl === undefined) return;
    setScope('single');
    setRequestUrl(state.initialUrl);
    setRequestMethod(parseMethod(state.initialMethod));
    if (state.initialMode) setMode(state.initialMode);
    setRequestBody('');
    setBodyContentType('application/json');
    setRequestHeaders([]);
    setLastResult(null);
    setPreviousResult(null);
    setError(null);
    if (!state.initialNamePath) return;

    let cancelled = false;
    setLoadingSaved(true);
    const query = new URLSearchParams({
      name_path: state.initialNamePath,
      workspace_id: state.initialWorkspaceId ?? 'default',
    });
    authFetch(`${API_BASE_URL}/api/collections/request?${query}`)
      .then(async res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const saved = (await res.json()) as { headers?: Record<string, string>; body?: string | null };
        if (cancelled) return;
        const { contentType, headers } = splitSavedHeaders(saved.headers ?? {});
        setBodyContentType(contentType);
        setRequestHeaders(headers);
        setRequestBody(saved.body ?? '');
      })
      .catch(() => {
        if (!cancelled) setError('Could not load the headers and body of the saved request.');
      })
      .finally(() => {
        if (!cancelled) setLoadingSaved(false);
      });
    return () => {
      cancelled = true;
      setLoadingSaved(false);
    };
  }, [state, authFetch, setMode]);

  const workspaceId = currentWorkspace?.id ?? 'default';
  const [variables, setVariables] = useState<Record<string, string>>({});
  useEffect(() => {
    setVariables(loadVariables(workspaceId, currentEnvironment));
  }, [workspaceId, currentEnvironment]);
  const setVariable = (name: string, value: string) => {
    const next = { ...variables, [name]: value };
    setVariables(next);
    saveVariables(workspaceId, currentEnvironment, next);
  };

  const manualRequest = {
    url: requestUrl,
    method: requestMethod,
    headers: requestHeaders,
    contentType: bodyContentType,
    body: requestBody,
  };
  const variableNames = findVariables(manualRequest);

  const startRun = async () => {
    if (running || loadingSaved) return;
    setLastResult(null);
    setError(null);
    const manual = scope === 'single' ? buildManualRequest(manualRequest, variables) : null;
    // Never send a literal {{password}} and the like: the target would treat it as a real value.
    const missing = manual ? findMissingVariables(manualRequest, variables) : [];
    if (missing.length) {
      setError(`Enter a value for ${missing.join(', ')} to run this request.`);
      return;
    }
    const optionError = findOptionError(runOptions, scope);
    if (optionError) {
      setError(optionError);
      return;
    }
    setRunning(true);
    setProgress(15);

    try {
      setSentRequest({ headers: manual?.headers, body: manual?.body });
      const body = {
        ...buildRunOptions(runOptions, scope),
        scope,
        workspace_id: currentWorkspace?.id ?? 'default',
        environment: currentEnvironment || undefined,
        collection_name: scope === 'collection' && collectionName ? collectionName : undefined,
        url: manual?.url,
        method: scope === 'single' ? requestMethod : undefined,
        headers: manual?.headers,
        body: manual?.body,
        timeout,
      };
      const res = await authFetch(`${API_BASE_URL}/api/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const raw = await res.json().catch(() => ({}));
      setProgress(90);

      if (!res.ok) {
        const msg = apiErrorMessage((raw as { detail?: unknown }).detail, 'Run failed.');
        setError(msg);
        setLastResult(null);
      } else {
        setPreviousResult(lastResult);
        setLastResult(raw as RunResponse);
        const status = (raw as RunResponse).ui_status;
        if (isRunPayloadScheduled((raw as RunResponse).payload)) addToast('Schedule saved', 'success');
        else addToast(status === 'passed' ? 'Run completed successfully' : status === 'warning' ? 'Run completed with warnings' : 'Run completed with failures', status === 'passed' ? 'success' : status === 'warning' ? 'info' : 'error');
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
          requestBody={requestBody}
          setRequestBody={setRequestBody}
          bodyContentType={bodyContentType}
          setBodyContentType={setBodyContentType}
          requestHeaders={requestHeaders}
          setRequestHeaders={setRequestHeaders}
          variableNames={variableNames}
          variables={variables}
          setVariable={setVariable}
          collectionName={collectionName}
          setCollectionName={setCollectionName}
          collectionOptions={collectionOptions}
          vus={vus}
          setVus={setVus}
          duration={duration}
          setDuration={setDuration}
          rampUpSeconds={rampUpSeconds}
          setRampUpSeconds={setRampUpSeconds}
          timeout={timeout}
          setTimeoutVal={setTimeoutVal}
          mode={mode}
          setMode={setMode}
          showLoadOptions={showLoadOptions}
          runStatus={runStatus}
          progress={progress}
          onRun={startRun}
          running={running || loadingSaved}
          currentEnvironment={currentEnvironment}
          advancedLoad={advancedLoad}
          setAdvancedLoad={setAdvancedLoad}
          advancedSecurity={advancedSecurity}
          setAdvancedSecurity={setAdvancedSecurity}
          plan={describeRun(runOptions, scope === 'single' ? requestMethod : null)}
          scheduled={isScheduled(runOptions, scope)}
        />
        <RunResponseSection
          error={error}
          lastResult={lastResult}
          previousResult={previousResult}
          scope={scope}
          collectionName={collectionName}
          mode={mode}
          showLoadOptions={showLoadOptions}
          vus={vus}
          duration={duration}
          requestUrl={requestUrl}
          requestMethod={requestMethod}
          sentRequest={sentRequest}
          currentEnvironment={currentEnvironment}
          onRetry={startRun}
          running={running}
          onToast={addToast}
        />
      </section>
    </div>
  );
};
