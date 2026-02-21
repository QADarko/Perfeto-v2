import React, { useState, useCallback } from 'react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { StatusPill } from '../ui/StatusPill';
import { QualityGateScores, type Scores } from '../reports/QualityGateScores';
import { ResponseSummaryBar } from './ResponseSummaryBar';
import { ResponseTabs } from './ResponseTabs';
import { AssertionsPanel } from './AssertionsPanel';
import { ResponseDiffView } from './ResponseDiffView';
import { payloadToResponseView } from './responseView';
import type { RunResponse, RunPayload } from '../../types/api';
import type { AssertionSpec } from '../../types/api';
import { isRunPayloadLoad, isRunPayloadSuite, isRunPayloadScheduled } from '../../types/api';

export interface RunResponseSectionProps {
  error: string | null;
  lastResult: RunResponse | null;
  previousResult?: RunResponse | null;
  scope: 'collection' | 'single';
  collectionName: string;
  mode: string;
  showLoadOptions: boolean;
  vus: number;
  duration: number;
  requestUrl: string;
  requestMethod: string;
  currentEnvironment: string | null;
  onRetry: () => void;
  running: boolean;
  onToast?: (message: string, type: 'success' | 'info' | 'error') => void;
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
      {load.p90_ms != null && (
        <div style={{ padding: 10, background: 'var(--color-panel-secondary)', borderRadius: 8 }}>
          <div style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>P90</div>
          <div style={{ fontWeight: 700 }}>{load.p90_ms} ms</div>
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

function buildCurl(method: string, url: string, _body?: string): string {
  return `curl -X ${method} "${url}"`;
}

export const RunResponseSection: React.FC<RunResponseSectionProps> = ({
  error,
  lastResult,
  previousResult = null,
  scope,
  collectionName,
  mode,
  showLoadOptions,
  vus,
  duration,
  requestUrl,
  requestMethod,
  currentEnvironment,
  onRetry,
  running,
  onToast,
}) => {
  const [assertions, setAssertions] = useState<AssertionSpec[]>([]);

  const responseView = lastResult ? payloadToResponseView(lastResult.payload, requestUrl, requestMethod) : null;
  const previousView = previousResult ? payloadToResponseView(previousResult.payload, requestUrl, requestMethod) : null;

  const onCopyCurl = useCallback(() => {
    const url = responseView?.url ?? requestUrl;
    const method = (responseView?.method ?? (requestMethod || 'GET')).toUpperCase();
    const curl = buildCurl(method, url);
    navigator.clipboard.writeText(curl);
    onToast?.('cURL copied to clipboard', 'success');
  }, [responseView, requestUrl, requestMethod, onToast]);

  const onCopyJson = useCallback(() => {
    if (!responseView) return;
    navigator.clipboard.writeText(responseView.body);
    onToast?.('Response JSON copied to clipboard', 'success');
  }, [responseView, onToast]);

  const onCopySpec = useCallback(() => {
    navigator.clipboard.writeText(JSON.stringify(assertions, null, 2));
    onToast?.('Assertion spec copied to clipboard', 'success');
  }, [assertions, onToast]);

  const onSaveAsExample = useCallback(() => {
    onToast?.('Save as example: add to collection as example response (coming soon)', 'info');
  }, [onToast]);

  const onCreateTest = useCallback(() => {
    onToast?.('Create test: assertion spec ready for Playwright/Pytest export (copy spec)', 'info');
  }, [onToast]);

  return (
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
          {isRunPayloadScheduled(lastResult.payload) && (
            <div style={{ marginBottom: 12, padding: '10px 12px', borderRadius: 10, border: '1px solid var(--color-border-card)', background: 'var(--color-panel-secondary)' }}>
              <strong>Scheduled</strong>{' '}
              {lastResult.payload.schedule_at ? `for ${lastResult.payload.schedule_at}` : lastResult.payload.schedule_cron ? `via ${lastResult.payload.schedule_cron}` : ''}
              {lastResult.payload.next_run_at && (
                <div className="text-muted" style={{ marginTop: 4, fontSize: 'var(--font-size-tiny)' }}>
                  Next run: {lastResult.payload.next_run_at}
                </div>
              )}
              <div className="text-muted" style={{ marginTop: 6, fontSize: 'var(--font-size-tiny)' }}>
                This run is queued. Reports will appear after the schedule executes.
              </div>
            </div>
          )}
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
            {(lastResult.payload as any)?.report_id && (
              <Button
                type="button"
                variant="outline"
                size="small"
                onClick={() => {
                  const id = (lastResult.payload as any).report_id as string;
                  window.location.href = `/reports?selected=${encodeURIComponent(id)}`;
                }}
              >
                View report
              </Button>
            )}
          </div>
          {(lastResult.payload as unknown as { scores?: Scores }).scores && (
            <QualityGateScores scores={(lastResult.payload as unknown as { scores: Scores }).scores} className="quality-gate-scores" />
          )}
          <LoadKpis payload={lastResult.payload} />

          {responseView && (
            <>
              <ResponseSummaryBar
                view={responseView}
                environment={currentEnvironment}
                requestMethod={requestMethod || 'GET'}
                requestUrl={requestUrl}
                onCopyCurl={onCopyCurl}
                onCopyJson={onCopyJson}
                onSaveAsExample={onSaveAsExample}
                onCreateTest={onCreateTest}
              />
              <ResponseTabs view={responseView} />
              <AssertionsPanel
                view={responseView}
                assertions={assertions}
                onAssertionsChange={setAssertions}
                onCopySpec={onCopySpec}
              />
              {previousView && (
                <ResponseDiffView left={previousView} right={responseView} leftLabel="Previous run" rightLabel="This run" />
              )}
            </>
          )}

          {!responseView && (
            <pre
              style={{
                margin: 0,
                padding: '12px 14px',
                borderRadius: 12,
                border: '1px solid var(--color-border-card)',
                background: 'var(--color-panel-secondary)',
                fontFamily: 'ui-monospace, monospace',
                fontSize: 12,
                maxHeight: 260,
                overflow: 'auto',
              }}
            >
              {JSON.stringify(lastResult.payload, null, 2)}
            </pre>
          )}
        </div>
      ) : !error ? (
        <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', margin: 0 }}>
          No runs yet. Configure scope and start a run to see the response here.
        </p>
      ) : null}
    </Card>
  );
};
