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
  const [rampUpSeconds, setRampUpSeconds] = useState<number>(0);
  const [timeout, setTimeoutVal] = useState<number>(30);
  const [lastResult, setLastResult] = useState<RunResponse | null>(null);
  const [previousResult, setPreviousResult] = useState<RunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<RunMode>(initialMode);
  const [advancedLoadEnabled, setAdvancedLoadEnabled] = useState(false);
  const [loadNodes, setLoadNodes] = useState(2);
  const [scheduleEnabled, setScheduleEnabled] = useState(false);
  const [scheduleAt, setScheduleAt] = useState('');
  const [scheduleCron, setScheduleCron] = useState('');
  const [autoFailOnThreshold, setAutoFailOnThreshold] = useState(false);
  const [slaMonitoring, setSlaMonitoring] = useState(false);
  const [slaP95Ms, setSlaP95Ms] = useState(200);
  const [slaErrorPct, setSlaErrorPct] = useState(1);
  const [stageProfile, setStageProfile] = useState('10s:5, 30s:50');
  const [spikeMode, setSpikeMode] = useState(false);
  const [stressMode, setStressMode] = useState(false);
  const [stressErrorRate, setStressErrorRate] = useState(2);
  const [stressStepVus, setStressStepVus] = useState(10);
  const [stressStepDuration, setStressStepDuration] = useState(10);
  const [stressMaxDuration, setStressMaxDuration] = useState(120);
  const [advancedSecurityEnabled, setAdvancedSecurityEnabled] = useState(false);
  const [securityActiveScan, setSecurityActiveScan] = useState(false);
  const [securityInjectionDetection, setSecurityInjectionDetection] = useState(false);
  const [securityParameterFuzzing, setSecurityParameterFuzzing] = useState(false);
  const [securityDependencyCveScan, setSecurityDependencyCveScan] = useState(false);
  const [securityTlsValidation, setSecurityTlsValidation] = useState(false);

  useEffect(() => {
    if (autoFailOnThreshold && !slaMonitoring) {
      setSlaMonitoring(true);
    }
  }, [autoFailOnThreshold, slaMonitoring]);

  useEffect(() => {
    if (!scheduleEnabled) {
      setScheduleAt('');
      setScheduleCron('');
    }
  }, [scheduleEnabled]);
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
      if (advancedLoadEnabled && !showLoadOptions) {
        setError('Advanced load options require a load-enabled mode.');
        setRunning(false);
        return;
      }
      if (advancedSecurityEnabled && !(mode.includes('security'))) {
        setError('Advanced security options require a security-enabled mode.');
        setRunning(false);
        return;
      }
      if (advancedLoadEnabled && spikeMode && stressMode) {
        setError('Choose either spike/stages mode or stress mode, not both.');
        setRunning(false);
        return;
      }
      if (advancedLoadEnabled && spikeMode && !stageProfile.trim()) {
        setError('Stage profile is required for spike/stages mode.');
        setRunning(false);
        return;
      }
      if (advancedLoadEnabled && scheduleEnabled && scheduleAt.trim() && scheduleCron.trim()) {
        setError('Provide either Schedule at or Schedule cron, not both.');
        setRunning(false);
        return;
      }
      const stages = (advancedLoadEnabled && spikeMode && !stressMode && stageProfile.trim())
        ? stageProfile.split(',').map(seg => {
          const part = seg.trim();
          if (!part) return null;
          const [durRaw, vusRaw] = part.split(':').map(x => x.trim());
          const dur = Number((durRaw || '').replace(/s$/i, ''));
          const vusStage = Number(vusRaw);
          if (!Number.isFinite(dur) || !Number.isFinite(vusStage)) return null;
          return { duration_s: Math.max(1, Math.round(dur)), vus: Math.max(1, Math.round(vusStage)) };
        }).filter(Boolean)
        : undefined;
      if (advancedLoadEnabled && spikeMode && (!stages || stages.length === 0)) {
        setError('Stage profile format invalid. Example: 10s:5, 30s:50');
        setRunning(false);
        return;
      }
      const scheduleAtValue = advancedLoadEnabled && scheduleEnabled && scheduleAt.trim()
        ? (() => {
          const raw = scheduleAt.trim();
          if (raw.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(raw)) return raw;
          const d = new Date(raw);
          if (Number.isNaN(d.getTime())) return raw;
          return d.toISOString();
        })()
        : undefined;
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
        ramp_up_s: showLoadOptions && rampUpSeconds > 0 ? rampUpSeconds : undefined,
        load_nodes: advancedLoadEnabled ? loadNodes : undefined,
        schedule_at: scheduleAtValue,
        schedule_cron: advancedLoadEnabled && scheduleEnabled && scheduleCron.trim() ? scheduleCron.trim() : undefined,
        auto_fail_on_threshold: advancedLoadEnabled ? autoFailOnThreshold : undefined,
        sla_monitoring: advancedLoadEnabled ? slaMonitoring : undefined,
        sla_p95_ms_max: advancedLoadEnabled && slaMonitoring ? slaP95Ms : undefined,
        sla_error_pct_max: advancedLoadEnabled && slaMonitoring ? slaErrorPct : undefined,
        stages: stages && stages.length ? stages : undefined,
        spike_mode: advancedLoadEnabled ? spikeMode : undefined,
        stress_mode: advancedLoadEnabled ? stressMode : undefined,
        stress_error_rate_pct: advancedLoadEnabled && stressMode ? stressErrorRate : undefined,
        stress_step_vus: advancedLoadEnabled && stressMode ? stressStepVus : undefined,
        stress_step_duration_s: advancedLoadEnabled && stressMode ? stressStepDuration : undefined,
        stress_max_duration_s: advancedLoadEnabled && stressMode ? stressMaxDuration : undefined,
        security_active_scan: advancedSecurityEnabled ? securityActiveScan : undefined,
        security_injection_detection: advancedSecurityEnabled ? securityInjectionDetection : undefined,
        security_parameter_fuzzing: advancedSecurityEnabled ? securityParameterFuzzing : undefined,
        security_dependency_cve_scan: advancedSecurityEnabled ? securityDependencyCveScan : undefined,
        security_tls_validation: advancedSecurityEnabled ? securityTlsValidation : undefined,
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
        setPreviousResult(lastResult);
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
          running={running}
          currentEnvironment={currentEnvironment}
          advancedLoadEnabled={advancedLoadEnabled}
          setAdvancedLoadEnabled={setAdvancedLoadEnabled}
          loadNodes={loadNodes}
          setLoadNodes={setLoadNodes}
          scheduleEnabled={scheduleEnabled}
          setScheduleEnabled={setScheduleEnabled}
          scheduleAt={scheduleAt}
          setScheduleAt={setScheduleAt}
          scheduleCron={scheduleCron}
          setScheduleCron={setScheduleCron}
          autoFailOnThreshold={autoFailOnThreshold}
          setAutoFailOnThreshold={setAutoFailOnThreshold}
          slaMonitoring={slaMonitoring}
          setSlaMonitoring={setSlaMonitoring}
          slaP95Ms={slaP95Ms}
          setSlaP95Ms={setSlaP95Ms}
          slaErrorPct={slaErrorPct}
          setSlaErrorPct={setSlaErrorPct}
          stageProfile={stageProfile}
          setStageProfile={setStageProfile}
          spikeMode={spikeMode}
          setSpikeMode={setSpikeMode}
          stressMode={stressMode}
          setStressMode={setStressMode}
          stressErrorRate={stressErrorRate}
          setStressErrorRate={setStressErrorRate}
          stressStepVus={stressStepVus}
          setStressStepVus={setStressStepVus}
          stressStepDuration={stressStepDuration}
          setStressStepDuration={setStressStepDuration}
          stressMaxDuration={stressMaxDuration}
          setStressMaxDuration={setStressMaxDuration}
          advancedSecurityEnabled={advancedSecurityEnabled}
          setAdvancedSecurityEnabled={setAdvancedSecurityEnabled}
          securityActiveScan={securityActiveScan}
          setSecurityActiveScan={setSecurityActiveScan}
          securityInjectionDetection={securityInjectionDetection}
          setSecurityInjectionDetection={setSecurityInjectionDetection}
          securityParameterFuzzing={securityParameterFuzzing}
          setSecurityParameterFuzzing={setSecurityParameterFuzzing}
          securityDependencyCveScan={securityDependencyCveScan}
          setSecurityDependencyCveScan={setSecurityDependencyCveScan}
          securityTlsValidation={securityTlsValidation}
          setSecurityTlsValidation={setSecurityTlsValidation}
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
          currentEnvironment={currentEnvironment}
          onRetry={startRun}
          running={running}
          onToast={addToast}
        />
      </section>
    </div>
  );
};
