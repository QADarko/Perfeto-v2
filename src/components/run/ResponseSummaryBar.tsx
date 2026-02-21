import React, { useCallback } from 'react';
import { Button } from '../ui/Button';
import type { ResponseView } from '../../types/api';

export interface ResponseSummaryBarProps {
  view: ResponseView;
  environment: string | null;
  requestMethod: string;
  requestUrl: string;
  onCopyCurl?: () => void;
  onCopyJson?: () => void;
  onSaveAsExample?: () => void;
  onCreateTest?: () => void;
}

function getRequestId(headers: Record<string, string>): string | null {
  const lower: Record<string, string> = {};
  for (const [k, v] of Object.entries(headers)) lower[k.toLowerCase()] = v;
  return lower['x-request-id'] ?? lower['x-correlation-id'] ?? lower['request-id'] ?? null;
}

function baseUrlFromUrl(url: string): string {
  try {
    const u = new URL(url);
    return `${u.protocol}//${u.host}`;
  } catch {
    return url;
  }
}

export const ResponseSummaryBar: React.FC<ResponseSummaryBarProps> = ({
  view,
  environment,
  requestMethod,
  requestUrl,
  onCopyCurl,
  onCopyJson,
  onSaveAsExample,
  onCreateTest,
}) => {
  const status = view.status ?? '—';
  const statusClass =
    typeof status === 'number'
      ? status >= 200 && status < 300
        ? 'status-2xx'
        : status >= 300 && status < 400
          ? 'status-3xx'
          : status >= 400 && status < 500
            ? 'status-4xx'
            : 'status-5xx'
      : view.ok
        ? 'status-2xx'
        : 'status-5xx';
  const method = (view.method ?? (requestMethod || 'GET')).toUpperCase();
  const duration = `${view.elapsed_ms} ms`;
  const sizeKb = view.size_bytes < 1024 ? `${view.size_bytes} B` : `${(view.size_bytes / 1024).toFixed(2)} KB`;
  const baseUrl = view.url ? baseUrlFromUrl(view.url) : requestUrl ? baseUrlFromUrl(requestUrl) : '—';
  const requestId = getRequestId(view.headers);

  return (
    <div
      className="response-summary-bar"
      style={{
        position: 'sticky',
        top: 0,
        zIndex: 2,
        display: 'flex',
        flexWrap: 'wrap',
        alignItems: 'center',
        gap: '12px 20px',
        padding: '10px 14px',
        borderRadius: 10,
        marginBottom: 12,
        fontSize: 'var(--font-size-small)',
      }}
    >
      <span className={`response-method-badge method-${method}`} title="Request method">
        {method}
      </span>
      <span className={`response-status-badge ${statusClass}`} title="Response status">
        {String(status)}
      </span>
      <span style={{ color: 'var(--color-text-muted)' }} title="Duration">⏱ {duration}</span>
      <span style={{ color: 'var(--color-text-muted)' }} title="Response size">📦 {sizeKb}</span>
      <span style={{ color: 'var(--color-text-muted)' }} title={baseUrl}>
        Env: {environment || '—'} {baseUrl !== '—' && `· ${baseUrl}`}
      </span>
      {requestId && (
        <span style={{ color: 'var(--color-text-muted)', maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis' }} title={requestId}>
          ID: {requestId}
        </span>
      )}
      <div style={{ marginLeft: 'auto', display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {onCopyCurl && (
          <Button type="button" variant="outline" size="small" onClick={onCopyCurl}>
            Copy cURL
          </Button>
        )}
        {onCopyJson && (
          <Button type="button" variant="outline" size="small" onClick={onCopyJson}>
            Copy JSON
          </Button>
        )}
        {onSaveAsExample && (
          <Button type="button" variant="outline" size="small" onClick={onSaveAsExample}>
            Save as Example
          </Button>
        )}
        {onCreateTest && (
          <Button type="button" variant="primary" size="small" onClick={onCreateTest}>
            Create Test
          </Button>
        )}
      </div>
    </div>
  );
};
