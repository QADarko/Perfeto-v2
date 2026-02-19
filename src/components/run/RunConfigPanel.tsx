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

    <div style={{ marginTop: 16 }}>
      <div className="progress-bar">
        <div className="progress-bar__value" style={{ width: `${progress}%` }} />
      </div>
    </div>
  </Card>
);
