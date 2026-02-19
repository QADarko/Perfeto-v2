import React from 'react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { StatusPill } from '../ui/StatusPill';
import { QualityGateScores, type Scores } from '../reports/QualityGateScores';
import type { RunResponse, RunPayload } from '../../types/api';
import { isRunPayloadLoad, isRunPayloadSuite } from '../../types/api';

export interface RunResponseSectionProps {
  error: string | null;
  lastResult: RunResponse | null;
  scope: 'collection' | 'single';
  collectionName: string;
  mode: string;
  showLoadOptions: boolean;
  vus: number;
  duration: number;
  requestUrl: string;
  currentEnvironment: string | null;
  onRetry: () => void;
  running: boolean;
}

function LoadKpis({ payload }: { payload: RunPayload }) {
  const load = isRunPayloadLoad(payload) ? payload : isRunPayloadSuite(payload) && payload.load ? payload.load : null;
  if (!load || (load.samples == null && load.rps == null)) return null;
  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(100px, 1fr))', gap: 12, marginBottom: 16 }}>
      {load.samples != null && (
        <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Samples</div>
          <div style={{ fontWeight: 700 }}>{load.samples}</div>
        </div>
      )}
      {load.rps != null && (
        <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Throughput</div>
          <div style={{ fontWeight: 700 }}>{load.rps} RPS</div>
        </div>
      )}
      {load.p50_ms != null && (
        <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>P50</div>
          <div style={{ fontWeight: 700 }}>{load.p50_ms} ms</div>
        </div>
      )}
      {load.p95_ms != null && (
        <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>P95</div>
          <div style={{ fontWeight: 700 }}>{load.p95_ms} ms</div>
        </div>
      )}
      {load.p99_ms != null && (
        <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>P99</div>
          <div style={{ fontWeight: 700 }}>{load.p99_ms} ms</div>
        </div>
      )}
      {load.failed != null && (
        <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Errors</div>
          <div style={{ fontWeight: 700 }}>{load.failed}</div>
        </div>
      )}
      {load.error_rate_pct != null && (
        <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Error %</div>
          <div style={{ fontWeight: 700 }}>{load.error_rate_pct}%</div>
        </div>
      )}
    </div>
  );
}

export const RunResponseSection: React.FC<RunResponseSectionProps> = ({
  error,
  lastResult,
  scope,
  collectionName,
  mode,
  showLoadOptions,
  vus,
  duration,
  requestUrl,
  currentEnvironment,
  onRetry,
  running,
}) => (
  <Card>
    <h3 className="section-title" style={{ marginTop: 0 }}>
      Response
    </h3>
    {error && (
      <div style={{ marginBottom: 12 }}>
        <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-error)', marginTop: 0, marginBottom: 8 }}>
          {error}
        </p>
        <Button type="button" variant="outline" onClick={onRetry} disabled={running}>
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
        {(lastResult.payload as { scores?: Scores }).scores && (
          <QualityGateScores scores={(lastResult.payload as { scores: Scores }).scores} className="quality-gate-scores" />
        )}
        <LoadKpis payload={lastResult.payload} />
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
);
