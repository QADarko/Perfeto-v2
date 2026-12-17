import React, { useState, useCallback } from 'react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';
import { StatusPill } from '../ui/StatusPill';
import { QualityGateScores, type Scores } from '../reports/QualityGateScores';
import { ReportRunData } from '../reports/ReportRunData';
import { ResponseSummaryBar } from './ResponseSummaryBar';
import { ResponseTabs } from './ResponseTabs';
import { AssertionsPanel } from './AssertionsPanel';
import { ResponseDiffView } from './ResponseDiffView';
import { payloadToResponseView } from './responseView';
import type { SentRequestBody } from './manualRequest';
import type { RunResponse } from '../../types/api';
import type { AssertionSpec } from '../../types/api';
import { isRunPayloadFunctional, isRunPayloadScheduled, isRunPayloadSingle } from '../../types/api';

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
  /** Headers and body that produced lastResult (manual requests only). */
  sentRequest?: SentRequestBody;
  currentEnvironment: string | null;
  onRetry: () => void;
  running: boolean;
  onToast?: (message: string, type: 'success' | 'info' | 'error') => void;
}

const shellQuote = (s: string) => `'${s.replace(/'/g, `'\\''`)}'`;

export function buildCurl(method: string, url: string, { headers = {}, body }: SentRequestBody = {}): string {
  const parts = [`curl -X ${method} "${url}"`];
  Object.entries(headers).forEach(([k, v]) => parts.push(`-H ${shellQuote(`${k}: ${v}`)}`));
  if (body != null) parts.push(`--data-raw ${shellQuote(body)}`);
  return parts.join(' ');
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
  sentRequest,
  currentEnvironment,
  onRetry,
  running,
  onToast,
}) => {
  const [assertions, setAssertions] = useState<AssertionSpec[]>([]);

  /** Load, security and combined results get the same view as in Reports; an API result shows its response. */
  const showsResponse = !!lastResult && (isRunPayloadSingle(lastResult.payload) || isRunPayloadFunctional(lastResult.payload));
  const responseView = lastResult && showsResponse ? payloadToResponseView(lastResult.payload, requestUrl, requestMethod) : null;
  const previousView = previousResult ? payloadToResponseView(previousResult.payload, requestUrl, requestMethod) : null;

  const onCopyCurl = useCallback(() => {
    const url = responseView?.url ?? requestUrl;
    const method = (responseView?.method ?? (requestMethod || 'GET')).toUpperCase();
    const curl = buildCurl(method, url, sentRequest);
    navigator.clipboard.writeText(curl);
    onToast?.('cURL copied to clipboard', 'success');
  }, [responseView, requestUrl, requestMethod, sentRequest, onToast]);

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
                You can change or delete it under Schedules. Reports appear after it has run.
              </div>
            </div>
          )}
          <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', marginTop: 0, marginBottom: 8 }}>
            You ran: {mode.split('+').join(' + ')} • Env: {currentEnvironment || 'PROD'}
            {scope === 'collection' && collectionName ? ` • Collection: ${collectionName}` : ''}
            {showLoadOptions ? ` • VUs: ${vus} • Duration: ${duration}s` : ''}
          </p>
          <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 12, flexWrap: 'wrap' }}>
            {!isRunPayloadScheduled(lastResult.payload) && <StatusPill status={lastResult.ui_status as 'passed' | 'failed' | 'warning'} />}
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
          {!showsResponse && !isRunPayloadScheduled(lastResult.payload) && <ReportRunData payload={lastResult.payload} />}
          {showsResponse && (lastResult.payload as unknown as { scores?: Scores }).scores && (
            <QualityGateScores scores={(lastResult.payload as unknown as { scores: Scores }).scores} className="quality-gate-scores" />
          )}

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

        </div>
      ) : !error ? (
        <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)', margin: 0 }}>
          No runs yet. Configure scope and start a run to see the response here.
        </p>
      ) : null}
    </Card>
  );
};
