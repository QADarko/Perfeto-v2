import React from 'react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { StatusPill } from '../ui/StatusPill';
import type { RunMode } from '../../types/api';

export const RUN_MODES: RunMode[] = [
  'api',
  'load',
  'security',
  'api+load',
  'api+security',
  'load+security',
  'api+load+security',
];

export const MODES_INCLUDE_LOAD: RunMode[] = ['load', 'api+load', 'load+security', 'api+load+security'];

export const VALID_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const;
export type HttpMethod = (typeof VALID_METHODS)[number];

export function parseMethod(value: unknown): HttpMethod {
  if (typeof value === 'string' && VALID_METHODS.includes(value as HttpMethod)) return value as HttpMethod;
  return 'GET';
}

export interface RunConfigPanelProps {
  scope: 'collection' | 'single';
  setScope: (s: 'collection' | 'single') => void;
  requestUrl: string;
  setRequestUrl: (u: string) => void;
  requestMethod: HttpMethod;
  setRequestMethod: (m: HttpMethod) => void;
  collectionName: string;
  setCollectionName: (n: string) => void;
  collectionOptions: string[];
  vus: number;
  setVus: (n: number) => void;
  duration: number;
  setDuration: (n: number) => void;
  rampUpSeconds: number;
  setRampUpSeconds: (n: number) => void;
  timeout: number;
  setTimeoutVal: (n: number) => void;
  mode: RunMode;
  setMode: (m: RunMode) => void;
  showLoadOptions: boolean;
  runStatus: 'queued' | 'running' | 'passed' | 'failed' | 'warning';
  progress: number;
  onRun: () => void;
  running: boolean;
  currentEnvironment: string | null;
  advancedLoadEnabled: boolean;
  setAdvancedLoadEnabled: (v: boolean) => void;
  loadNodes: number;
  setLoadNodes: (n: number) => void;
  scheduleAt: string;
  setScheduleAt: (v: string) => void;
  scheduleCron: string;
  setScheduleCron: (v: string) => void;
  scheduleEnabled: boolean;
  setScheduleEnabled: (v: boolean) => void;
  autoFailOnThreshold: boolean;
  setAutoFailOnThreshold: (v: boolean) => void;
  slaMonitoring: boolean;
  setSlaMonitoring: (v: boolean) => void;
  slaP95Ms: number;
  setSlaP95Ms: (n: number) => void;
  slaErrorPct: number;
  setSlaErrorPct: (n: number) => void;
  advancedSecurityEnabled: boolean;
  setAdvancedSecurityEnabled: (v: boolean) => void;
  securityActiveScan: boolean;
  setSecurityActiveScan: (v: boolean) => void;
  securityInjectionDetection: boolean;
  setSecurityInjectionDetection: (v: boolean) => void;
  securityParameterFuzzing: boolean;
  setSecurityParameterFuzzing: (v: boolean) => void;
  securityDependencyCveScan: boolean;
  setSecurityDependencyCveScan: (v: boolean) => void;
  securityTlsValidation: boolean;
  setSecurityTlsValidation: (v: boolean) => void;
  stageProfile: string;
  setStageProfile: (v: string) => void;
  spikeMode: boolean;
  setSpikeMode: (v: boolean) => void;
  stressMode: boolean;
  setStressMode: (v: boolean) => void;
  stressErrorRate: number;
  setStressErrorRate: (n: number) => void;
  stressStepVus: number;
  setStressStepVus: (n: number) => void;
  stressStepDuration: number;
  setStressStepDuration: (n: number) => void;
  stressMaxDuration: number;
  setStressMaxDuration: (n: number) => void;
}

export const RunConfigPanel: React.FC<RunConfigPanelProps> = ({
  scope,
  setScope,
  requestUrl,
  setRequestUrl,
  requestMethod,
  setRequestMethod,
  collectionName,
  setCollectionName,
  collectionOptions,
  vus,
  setVus,
  duration,
  setDuration,
  rampUpSeconds,
  setRampUpSeconds,
  timeout,
  setTimeoutVal,
  mode,
  setMode,
  showLoadOptions,
  runStatus,
  progress,
  onRun,
  running,
  currentEnvironment,
  advancedLoadEnabled,
  setAdvancedLoadEnabled,
  loadNodes,
  setLoadNodes,
  scheduleAt,
  setScheduleAt,
  scheduleCron,
  setScheduleCron,
  scheduleEnabled,
  setScheduleEnabled,
  autoFailOnThreshold,
  setAutoFailOnThreshold,
  slaMonitoring,
  setSlaMonitoring,
  slaP95Ms,
  setSlaP95Ms,
  slaErrorPct,
  setSlaErrorPct,
  advancedSecurityEnabled,
  setAdvancedSecurityEnabled,
  securityActiveScan,
  setSecurityActiveScan,
  securityInjectionDetection,
  setSecurityInjectionDetection,
  securityParameterFuzzing,
  setSecurityParameterFuzzing,
  securityDependencyCveScan,
  setSecurityDependencyCveScan,
  securityTlsValidation,
  setSecurityTlsValidation,
  stageProfile,
  setStageProfile,
  spikeMode,
  setSpikeMode,
  stressMode,
  setStressMode,
  stressErrorRate,
  setStressErrorRate,
  stressStepVus,
  setStressStepVus,
  stressStepDuration,
  setStressStepDuration,
  stressMaxDuration,
  setStressMaxDuration,
}) => (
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
          <label className="field">
            <span className="field-label">Ramp-up (s)</span>
            <input
              className="field-input"
              type="number"
              value={rampUpSeconds}
              min={0}
              max={300}
              onChange={e => setRampUpSeconds(Math.min(300, Math.max(0, Number(e.target.value) || 0)))}
            />
            <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)' }}>0 = all VUs from start</span>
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
      <Button type="button" size="large" onClick={onRun} loading={running} disabled={scope === 'collection' && !collectionName}>
        Run test
      </Button>
    </div>

    <div style={{ marginTop: 24, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 16 }}>
      <div style={{ gridColumn: '1 / -1' }}>
        <h4 className="section-title" style={{ margin: 0, fontSize: 'var(--font-size-small)' }}>Advanced load pack</h4>
        <p className="text-muted" style={{ marginTop: 4, fontSize: 'var(--font-size-tiny)' }}>
          Distributed load nodes, scheduling, and SLA monitoring.
        </p>
      </div>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={advancedLoadEnabled} onChange={e => setAdvancedLoadEnabled(e.target.checked)} disabled={!showLoadOptions} />
        Enable advanced load
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={spikeMode} onChange={e => setSpikeMode(e.target.checked)} disabled={!advancedLoadEnabled || !showLoadOptions} />
        Spike / stages mode
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={stressMode} onChange={e => setStressMode(e.target.checked)} disabled={!advancedLoadEnabled || !showLoadOptions} />
        Stress mode
      </label>
      <label className="field" style={{ gridColumn: '1 / -1' }}>
        <span className="field-label">Stage profile</span>
        <input
          className="field-input"
          type="text"
          placeholder="10s:5, 30s:50, 10s:10"
          value={stageProfile}
          onChange={e => setStageProfile(e.target.value)}
          disabled={!advancedLoadEnabled || !spikeMode || !showLoadOptions}
        />
        <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)' }}>Format: duration:vus</span>
      </label>
      <label className="field">
        <span className="field-label">Load nodes</span>
        <input
          className="field-input"
          type="number"
          value={loadNodes}
          min={1}
          max={20}
          onChange={e => setLoadNodes(Math.min(20, Math.max(1, Number(e.target.value) || 1)))}
          disabled={!advancedLoadEnabled || !showLoadOptions}
        />
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={scheduleEnabled} onChange={e => setScheduleEnabled(e.target.checked)} disabled={!advancedLoadEnabled || !showLoadOptions} />
        Enable scheduling
      </label>
      <label className="field">
        <span className="field-label">Stress error % max</span>
        <input
          className="field-input"
          type="number"
          value={stressErrorRate}
          min={0}
          step={0.1}
          onChange={e => setStressErrorRate(Math.max(0, Number(e.target.value) || 0))}
          disabled={!advancedLoadEnabled || !stressMode || !showLoadOptions}
        />
      </label>
      <label className="field">
        <span className="field-label">Stress step VUs</span>
        <input
          className="field-input"
          type="number"
          value={stressStepVus}
          min={1}
          onChange={e => setStressStepVus(Math.max(1, Number(e.target.value) || 1))}
          disabled={!advancedLoadEnabled || !stressMode || !showLoadOptions}
        />
      </label>
      <label className="field">
        <span className="field-label">Stress step duration (s)</span>
        <input
          className="field-input"
          type="number"
          value={stressStepDuration}
          min={1}
          onChange={e => setStressStepDuration(Math.max(1, Number(e.target.value) || 1))}
          disabled={!advancedLoadEnabled || !stressMode || !showLoadOptions}
        />
      </label>
      <label className="field">
        <span className="field-label">Stress max duration (s)</span>
        <input
          className="field-input"
          type="number"
          value={stressMaxDuration}
          min={1}
          onChange={e => setStressMaxDuration(Math.max(1, Number(e.target.value) || 1))}
          disabled={!advancedLoadEnabled || !stressMode || !showLoadOptions}
        />
      </label>
      <label className="field">
        <span className="field-label">Schedule at (ISO)</span>
        <input
          className="field-input"
          type="datetime-local"
          placeholder="2026-02-19T10:00"
          value={scheduleAt}
          onChange={e => setScheduleAt(e.target.value)}
          disabled={!advancedLoadEnabled || !scheduleEnabled}
        />
        <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)' }}>Uses local time, converted to UTC.</span>
      </label>
      <label className="field">
        <span className="field-label">Schedule cron</span>
        <input
          className="field-input"
          type="text"
          placeholder="0 9 * * 1-5"
          value={scheduleCron}
          onChange={e => setScheduleCron(e.target.value)}
          disabled={!advancedLoadEnabled || !scheduleEnabled}
        />
        <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)' }}>Runs on backend schedule (cron syntax).</span>
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={slaMonitoring} onChange={e => setSlaMonitoring(e.target.checked)} disabled={!advancedLoadEnabled} />
        SLA monitoring mode
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={autoFailOnThreshold} onChange={e => setAutoFailOnThreshold(e.target.checked)} disabled={!advancedLoadEnabled} />
        Auto-fail on threshold breach
      </label>
      <label className="field">
        <span className="field-label">SLA P95 max (ms)</span>
        <input
          className="field-input"
          type="number"
          value={slaP95Ms}
          min={1}
          onChange={e => setSlaP95Ms(Math.max(1, Number(e.target.value) || 1))}
          disabled={!advancedLoadEnabled || !slaMonitoring}
        />
      </label>
      <label className="field">
        <span className="field-label">SLA error % max</span>
        <input
          className="field-input"
          type="number"
          value={slaErrorPct}
          min={0}
          step={0.1}
          onChange={e => setSlaErrorPct(Math.max(0, Number(e.target.value) || 0))}
          disabled={!advancedLoadEnabled || !slaMonitoring}
        />
      </label>
    </div>

    <div style={{ marginTop: 24, display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: 16 }}>
      <div style={{ gridColumn: '1 / -1' }}>
        <h4 className="section-title" style={{ margin: 0, fontSize: 'var(--font-size-small)' }}>Advanced security pack</h4>
        <p className="text-muted" style={{ marginTop: 4, fontSize: 'var(--font-size-tiny)' }}>
          Active scanning, injection detection, fuzzing, dependency CVE scan.
        </p>
      </div>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={advancedSecurityEnabled} onChange={e => setAdvancedSecurityEnabled(e.target.checked)} />
        Enable advanced security
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={securityActiveScan} onChange={e => setSecurityActiveScan(e.target.checked)} disabled={!advancedSecurityEnabled} />
        Active scanning
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={securityInjectionDetection} onChange={e => setSecurityInjectionDetection(e.target.checked)} disabled={!advancedSecurityEnabled} />
        Injection detection
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={securityParameterFuzzing} onChange={e => setSecurityParameterFuzzing(e.target.checked)} disabled={!advancedSecurityEnabled} />
        Parameter fuzzing
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={securityDependencyCveScan} onChange={e => setSecurityDependencyCveScan(e.target.checked)} disabled={!advancedSecurityEnabled} />
        Dependency CVE scan
      </label>
      <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <input type="checkbox" checked={securityTlsValidation} onChange={e => setSecurityTlsValidation(e.target.checked)} disabled={!advancedSecurityEnabled} />
        TLS certificate validation
      </label>
    </div>

    <div style={{ marginTop: 16 }}>
      <div className="progress-bar">
        <div className="progress-bar__value" style={{ width: `${progress}%` }} />
      </div>
    </div>
  </Card>
);
