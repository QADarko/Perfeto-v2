import React from 'react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { StatusPill } from '../ui/StatusPill';
import type { RunMode } from '../../types/api';
import { AdvancedLoadPack, AdvancedSecurityPack } from './AdvancedPacks';
import { MAX_DURATION_S, type AdvancedLoad, type AdvancedSecurity, type PlanLine } from './runOptions';
import {
  ACCESS_TOKEN_VARIABLE,
  BODY_CONTENT_TYPES,
  METHODS_WITH_BODY,
  VALID_METHODS,
  getJsonBodyError,
  isSecretVariable,
  parseMethod,
  resolveVariables,
  type BodyContentType,
  type HeaderRow,
  type HttpMethod,
} from './manualRequest';

export const RUN_MODES: RunMode[] = [
  'api',
  'load',
  'security',
  'api+load',
  'api+security',
  'load+security',
  'api+load+security',
];

export interface RunConfigPanelProps {
  scope: 'collection' | 'single';
  setScope: (s: 'collection' | 'single') => void;
  requestUrl: string;
  setRequestUrl: (u: string) => void;
  requestMethod: HttpMethod;
  setRequestMethod: (m: HttpMethod) => void;
  requestBody: string;
  setRequestBody: (b: string) => void;
  bodyContentType: BodyContentType;
  setBodyContentType: (t: BodyContentType) => void;
  requestHeaders: HeaderRow[];
  setRequestHeaders: (h: HeaderRow[]) => void;
  /** Names of the {{variables}} the manual request uses. */
  variableNames: string[];
  variables: Record<string, string>;
  setVariable: (name: string, value: string) => void;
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
  advancedLoad: AdvancedLoad;
  setAdvancedLoad: (v: AdvancedLoad) => void;
  advancedSecurity: AdvancedSecurity;
  setAdvancedSecurity: (v: AdvancedSecurity) => void;
  /** What the run will do with the current settings. */
  plan: PlanLine[];
  /** The run is saved as a schedule instead of started. */
  scheduled: boolean;
}

const VariableFields: React.FC<{
  names: string[];
  values: Record<string, string>;
  setValue: (name: string, value: string) => void;
  environment: string;
}> = ({ names, values, setValue, environment }) => (
  <div style={{ gridColumn: '1 / -1' }}>
    <span className="field-label">Variables ({environment})</span>
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))', gap: 12, marginTop: 4 }}>
      {names.map(name => (
        <label key={name} className="field">
          <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)' }}>{`{{${name}}}`}</span>
          <input
            className="field-input"
            type={isSecretVariable(name) ? 'password' : 'text'}
            autoComplete="off"
            value={values[name] ?? ''}
            onChange={e => setValue(name, e.target.value)}
            placeholder={/url|host/i.test(name) ? 'https://api.example.com' : 'Value'}
          />
        </label>
      ))}
    </div>
    <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)' }}>
      Remembered in this browser for {environment}. Passwords, tokens and keys are not saved.
    </span>
  </div>
);

const HeaderFields: React.FC<{
  headers: HeaderRow[];
  setHeaders: (h: HeaderRow[]) => void;
}> = ({ headers, setHeaders }) => {
  const update = (index: number, patch: Partial<HeaderRow>) =>
    setHeaders(headers.map((h, i) => (i === index ? { ...h, ...patch } : h)));
  return (
    <div style={{ gridColumn: '1 / -1' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span className="field-label">Headers</span>
        <Button type="button" variant="ghost" onClick={() => setHeaders([...headers, { key: '', value: '' }])}>
          + Add header
        </Button>
      </div>
      {headers.map((h, i) => (
        <div key={i} style={{ display: 'flex', gap: 8, marginTop: 6 }}>
          <input
            className="field-input"
            aria-label="Header name"
            placeholder="Header name"
            value={h.key}
            onChange={e => update(i, { key: e.target.value })}
          />
          <input
            className="field-input"
            aria-label="Header value"
            placeholder="Value"
            value={h.value}
            onChange={e => update(i, { value: e.target.value })}
          />
          <Button
            type="button"
            variant="ghost"
            aria-label="Remove header"
            onClick={() => setHeaders(headers.filter((_, n) => n !== i))}
          >
            Remove
          </Button>
        </div>
      ))}
    </div>
  );
};

const RequestBodyFields: React.FC<{
  variables: Record<string, string>;
  body: string;
  setBody: (b: string) => void;
  contentType: BodyContentType;
  setContentType: (t: BodyContentType) => void;
}> = ({ variables, body, setBody, contentType, setContentType }) => {
  const jsonError = getJsonBodyError(contentType, resolveVariables(body, variables));
  return (
    <>
      <label className="field" style={{ gridColumnStart: 1 }}>
        <span className="field-label">Body type</span>
        <select
          className="field-select"
          value={contentType}
          onChange={e => setContentType(e.target.value as BodyContentType)}
        >
          {BODY_CONTENT_TYPES.map(t => (
            <option key={t.value} value={t.value}>{t.label}</option>
          ))}
        </select>
      </label>
      <label className="field" style={{ gridColumn: '1 / -1' }}>
        <span className="field-label">Request body (optional)</span>
        <textarea
          className="field-input"
          value={body}
          onChange={e => setBody(e.target.value)}
          placeholder={BODY_CONTENT_TYPES.find(t => t.value === contentType)?.placeholder}
          rows={8}
          maxLength={512_000}
          spellCheck={false}
          style={{ fontFamily: 'var(--font-mono, monospace)', resize: 'vertical' }}
        />
        {jsonError && (
          <span role="status" style={{ fontSize: 'var(--font-size-tiny)', color: 'var(--color-error, #e57373)' }}>
            Not valid JSON, will be sent as is: {jsonError}
          </span>
        )}
      </label>
    </>
  );
};

export const RunConfigPanel: React.FC<RunConfigPanelProps> = ({
  scope,
  setScope,
  requestUrl,
  setRequestUrl,
  requestMethod,
  setRequestMethod,
  requestBody,
  setRequestBody,
  bodyContentType,
  setBodyContentType,
  requestHeaders,
  setRequestHeaders,
  variableNames,
  variables,
  setVariable,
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
  advancedLoad,
  setAdvancedLoad,
  advancedSecurity,
  setAdvancedSecurity,
  plan,
  scheduled,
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
              max={MAX_DURATION_S}
              onChange={e => setDuration(Math.min(MAX_DURATION_S, Math.max(1, Number(e.target.value) || 1)))}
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
            {m.split('+').join(' + ')}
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
              type="text"
              value={requestUrl}
              onChange={e => setRequestUrl(e.target.value)}
              placeholder="https://api.example.com/endpoint"
            />
          </label>
          {variableNames.some(n => n !== ACCESS_TOKEN_VARIABLE) && (
            <VariableFields
              names={variableNames.filter(n => n !== ACCESS_TOKEN_VARIABLE)}
              values={variables}
              setValue={setVariable}
              environment={currentEnvironment || 'PROD'}
            />
          )}
          <label className="field" style={{ gridColumn: '1 / -1' }}>
            <span className="field-label">Access token (optional)</span>
            <input
              className="field-input"
              type="password"
              autoComplete="off"
              value={variables[ACCESS_TOKEN_VARIABLE] ?? ''}
              onChange={e => setVariable(ACCESS_TOKEN_VARIABLE, e.target.value)}
              placeholder="Paste the token from the login response"
            />
            <span className="text-muted" style={{ fontSize: 'var(--font-size-tiny)' }}>
              Sent as &quot;Authorization: Bearer …&quot; unless you add an Authorization header below. Not saved.
            </span>
          </label>
          <HeaderFields headers={requestHeaders} setHeaders={setRequestHeaders} />
          {METHODS_WITH_BODY.includes(requestMethod) && (
            <RequestBodyFields
              variables={variables}
              body={requestBody}
              setBody={setRequestBody}
              contentType={bodyContentType}
              setContentType={setBodyContentType}
            />
          )}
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

    <div className="run-plan" aria-live="polite">
      <strong>{scheduled ? 'This schedule will' : 'This run will'} perform:</strong>
      <ul>
        {plan.map(line => (
          <li key={line.text} className={line.warning ? 'run-plan__warning' : undefined}>{line.text}</li>
        ))}
      </ul>
    </div>

    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 16 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <span className={`run-status-dot run-status-dot--${runStatus}`} />
        <StatusPill status={runStatus} />
      </div>
      <Button type="button" size="large" onClick={onRun} loading={running} disabled={scope === 'collection' && !collectionName}>
        {scheduled ? 'Save schedule' : 'Run test'}
      </Button>
    </div>

    <AdvancedLoadPack value={advancedLoad} onChange={setAdvancedLoad} canSchedule={scope === 'collection'} />
    <AdvancedSecurityPack value={advancedSecurity} onChange={setAdvancedSecurity} />

    <div style={{ marginTop: 16 }}>
      <div className="progress-bar">
        <div className="progress-bar__value" style={{ width: `${progress}%` }} />
      </div>
    </div>
  </Card>
);
