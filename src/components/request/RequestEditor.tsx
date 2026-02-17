import React, { useEffect, useState } from 'react';
import { API_BASE_URL, useAuthenticatedFetch } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Button } from '../ui/Button';

export type RequestDetail = {
  name_path: string;
  method: string;
  url: string;
  headers: Record<string, string>;
  body: string | null;
};

const METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const;
const TABS = ['Params', 'Headers', 'Body'] as const;
type TabId = (typeof TABS)[number];

type HeaderRow = { id: string; key: string; value: string };
type ParamRow = { id: string; key: string; value: string };

interface RequestEditorProps {
  open: boolean;
  mode: 'create' | 'edit';
  groupName: string | null;
  collectionNames?: string[];
  namePath: string | null;
  workspaceId: string;
  onClose: () => void;
  onSuccess: () => void;
  /** When set, delete confirmation uses this instead of window.confirm */
  onOpenConfirm?: (opts: { title: string; message: string; onConfirm: () => void }) => void;
}

function nextId() {
  return `h-${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

export const RequestEditor: React.FC<RequestEditorProps> = ({
  open,
  mode,
  groupName,
  collectionNames = [],
  namePath,
  workspaceId,
  onClose,
  onSuccess,
  onOpenConfirm,
}) => {
  const [selectedGroup, setSelectedGroup] = useState('');
  const effectiveGroup = mode === 'create' ? (groupName || selectedGroup || null) : null;
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<TabId>('Headers');
  const [name, setName] = useState('');
  const [method, setMethod] = useState<string>('GET');
  const [url, setUrl] = useState('');
  const [paramRows, setParamRows] = useState<ParamRow[]>([]);
  const [headerRows, setHeaderRows] = useState<HeaderRow[]>([]);
  const [body, setBody] = useState('');
  const [sending, setSending] = useState(false);
  const [response, setResponse] = useState<{ status?: number; elapsed_ms?: number; ok?: boolean; body_preview?: string; error?: string } | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    if (mode === 'create') {
      setName('');
      setMethod('GET');
      setUrl('');
      setParamRows([]);
      setHeaderRows([{ id: nextId(), key: '', value: '' }]);
      setBody('');
      setResponse(null);
      setSelectedGroup(groupName || (collectionNames && collectionNames[0]) || '');
      return;
    }
    if (mode === 'edit' && namePath) {
      setLoading(true);
      const q = `name_path=${encodeURIComponent(namePath)}&workspace_id=${encodeURIComponent(workspaceId)}`;
      authFetch(`${API_BASE_URL}/api/collections/request?${q}`)
        .then(res => res.json().catch(() => ({})))
        .then((data: RequestDetail) => {
          setMethod(data.method || 'GET');
          setUrl(data.url || '');
          const h = data.headers || {};
          const rows = Object.entries(h).map(([k, v]) => ({ id: nextId(), key: k, value: v }));
          setParamRows([]);
          setHeaderRows(rows.length ? rows : [{ id: nextId(), key: '', value: '' }]);
          setBody(data.body ?? '');
          setResponse(null);
        })
        .catch(e => setError(e?.message || 'Failed to load request'))
        .finally(() => setLoading(false));
    }
  }, [open, mode, namePath, workspaceId, authFetch, groupName, collectionNames]);

  const buildUrlWithParams = (): string => {
    const base = (url || '').trim();
    const params = paramRows
      .map(r => ({ k: (r.key || '').trim(), v: (r.value || '').trim() }))
      .filter(p => p.k);
    if (params.length === 0) return base;
    const qs = params.map(p => `${encodeURIComponent(p.k)}=${encodeURIComponent(p.v)}`).join('&');
    return base.includes('?') ? `${base}&${qs}` : `${base}?${qs}`;
  };

  const headersToObject = (): Record<string, string> => {
    const out: Record<string, string> = {};
    headerRows.forEach(r => {
      const k = (r.key || '').trim();
      if (k) out[k] = (r.value || '').trim();
    });
    return out;
  };

  const addParamRow = () => setParamRows(prev => [...prev, { id: nextId(), key: '', value: '' }]);
  const updateParamRow = (id: string, field: 'key' | 'value', value: string) => {
    setParamRows(prev => prev.map(r => (r.id === id ? { ...r, [field]: value } : r)));
  };
  const removeParamRow = (id: string) => setParamRows(prev => prev.filter(r => r.id !== id));

  const addHeaderRow = () => {
    setHeaderRows(prev => [...prev, { id: nextId(), key: '', value: '' }]);
  };
  const updateHeaderRow = (id: string, field: 'key' | 'value', value: string) => {
    setHeaderRows(prev => prev.map(r => (r.id === id ? { ...r, [field]: value } : r)));
  };
  const removeHeaderRow = (id: string) => {
    setHeaderRows(prev => prev.filter(r => r.id !== id));
  };

  const handleSave = async () => {
    setError(null);
    if (mode === 'create') {
      const requestName = (name || '').trim() || 'Request';
      const group = (effectiveGroup || '').trim();
      if (!group) {
        setError('Select a collection first.');
        return;
      }
      setSaving(true);
      try {
        const res = await authFetch(
          `${API_BASE_URL}/api/collections/requests?workspace_id=${encodeURIComponent(workspaceId)}`,
          {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              group_name: group,
              name: requestName,
              method,
              url: url.trim(),
              headers: headersToObject(),
              body: body.trim() || null,
            }),
          }
        );
        const json = await res.json().catch(() => ({}));
        if (!res.ok) {
          const msg = (json.detail as string) || 'Failed to create request';
          setError(msg);
          addToast(msg, 'error');
          return;
        }
        addToast('Request created', 'success');
        onSuccess();
        onClose();
      } catch (e: unknown) {
        const msg = e instanceof Error ? e.message : 'Failed to create request';
        setError(msg);
        addToast(msg, 'error');
      } finally {
        setSaving(false);
      }
      return;
    }

    if (mode === 'edit' && namePath) {
      setSaving(true);
      try {
        const res = await authFetch(
          `${API_BASE_URL}/api/collections/requests?workspace_id=${encodeURIComponent(workspaceId)}`,
          {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              name_path: namePath,
              method,
              url: url.trim(),
              headers: headersToObject(),
              body: body.trim() || null,
            }),
          }
        );
        const json = await res.json().catch(() => ({}));
        if (!res.ok) {
          const msg = (json.detail as string) || 'Failed to update request';
          setError(msg);
          addToast(msg, 'error');
          return;
        }
        addToast('Request updated', 'success');
        onSuccess();
        onClose();
      } catch (e: unknown) {
        const msg = e instanceof Error ? e.message : 'Failed to update request';
        setError(msg);
        addToast(msg, 'error');
      } finally {
        setSaving(false);
      }
    }
  };

  const performDelete = async () => {
    if (!namePath) return;
    setError(null);
    setSaving(true);
    try {
      const res = await authFetch(
        `${API_BASE_URL}/api/collections/requests?name_path=${encodeURIComponent(namePath)}&workspace_id=${encodeURIComponent(workspaceId)}`,
        { method: 'DELETE' }
      );
      if (!res.ok) {
        const json = await res.json().catch(() => ({}));
        const msg = (json.detail as string) || 'Failed to delete';
        setError(msg);
        addToast(msg, 'error');
        return;
      }
      addToast('Request deleted', 'success');
      onSuccess();
      onClose();
    } catch (e: unknown) {
      const msg = e instanceof Error ? e.message : 'Failed to delete';
      setError(msg);
      addToast(msg, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = () => {
    if (mode !== 'edit' || !namePath) return;
    if (onOpenConfirm) {
      onOpenConfirm({
        title: 'Delete API request',
        message: 'Remove this request from the collection? This cannot be undone.',
        onConfirm: performDelete,
      });
    } else if (window.confirm('Delete this API request?')) {
      performDelete();
    }
  };

  const handleSend = async () => {
    const targetUrl = buildUrlWithParams();
    if (!targetUrl) {
      setError('URL is required');
      return;
    }
    setSending(true);
    setError(null);
    setResponse(null);
    try {
      const res = await authFetch(`${API_BASE_URL}/api/run`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          scope: 'single',
          mode: 'api',
          url: targetUrl,
          method,
          timeout: 30,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (data.payload && (data.payload.type === 'single' || data.payload.elapsed_ms != null)) {
        setResponse({
          status: data.payload.status,
          elapsed_ms: data.payload.elapsed_ms,
          ok: data.payload.ok,
          body_preview: data.payload.body_preview,
          error: data.payload.error,
        });
        setActiveTab('Body');
      } else {
        setResponse({ error: (data.detail as string) || 'Request failed' });
      }
    } catch (e) {
      setResponse({ error: e instanceof Error ? e.message : 'Request failed' });
    } finally {
      setSending(false);
    }
  };

  if (!open) return null;

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="request-editor-title">
      <div className="modal-backdrop" onClick={onClose} aria-hidden />
      <div className="modal-panel request-editor">
        <div className="modal-panel__header">
          <h2 id="request-editor-title" className="modal-panel__title">
            {mode === 'create' ? 'New API request' : 'Edit API request'}
          </h2>
          <button type="button" className="modal-panel__close" onClick={onClose} aria-label="Close">
            ×
          </button>
        </div>
        <div className="modal-panel__body">
          {loading ? (
            <p className="text-muted">Loading…</p>
          ) : (
            <>
              {error && (
                <p className="request-editor__error" style={{ color: 'var(--color-error, #e57373)', marginBottom: 12 }}>
                  {error}
                </p>
              )}
              {mode === 'create' && (
                <>
                  {!groupName && collectionNames.length > 0 && (
                    <div className="form-group">
                      <label className="form-label">Collection</label>
                      <select
                        className="field-input"
                        value={selectedGroup}
                        onChange={e => setSelectedGroup(e.target.value)}
                      >
                        <option value="">Select collection</option>
                        {collectionNames.map(c => (
                          <option key={c} value={c}>{c}</option>
                        ))}
                      </select>
                    </div>
                  )}
                  <div className="form-group">
                    <label className="form-label">Request name</label>
                    <input
                      type="text"
                      className="field-input"
                      placeholder="e.g. Get User"
                      value={name}
                      onChange={e => setName(e.target.value)}
                    />
                    <span className="text-muted" style={{ fontSize: 'var(--font-size-small)' }}>
                      Will appear as {effectiveGroup || '…'}/{name || 'Request'}
                    </span>
                  </div>
                </>
              )}
              {mode === 'edit' && (
                <div className="form-group">
                  <label className="form-label">Request path</label>
                  <input type="text" className="field-input" value={namePath || ''} readOnly disabled />
                </div>
              )}
              <div className="form-row">
                <div className="form-group" style={{ width: 120 }}>
                  <label className="form-label">Method</label>
                  <select
                    className="field-input"
                    value={method}
                    onChange={e => setMethod(e.target.value)}
                  >
                    {METHODS.map(m => (
                      <option key={m} value={m}>{m}</option>
                    ))}
                  </select>
                </div>
                <div className="form-group" style={{ flex: 1, minWidth: 0 }}>
                  <label className="form-label">URL</label>
                  <input
                    type="text"
                    className="field-input"
                    placeholder="https://api.example.com/endpoint"
                    value={url}
                    onChange={e => setUrl(e.target.value)}
                  />
                </div>
                <Button type="button" variant="primary" onClick={handleSend} disabled={sending || !url.trim()} style={{ alignSelf: 'flex-end' }}>
                  {sending ? 'Sending…' : 'Send'}
                </Button>
              </div>
              <div className="request-editor__tabs" style={{ display: 'flex', gap: 4, marginBottom: 12, borderBottom: '1px solid var(--border-color, #e5e7eb)' }}>
                {TABS.map(t => (
                  <button
                    key={t}
                    type="button"
                    className="field-input"
                    style={{
                      padding: '8px 12px',
                      border: 'none',
                      borderBottom: activeTab === t ? '2px solid var(--color-primary, #2563eb)' : '2px solid transparent',
                      background: 'transparent',
                      cursor: 'pointer',
                      fontWeight: activeTab === t ? 600 : 400,
                    }}
                    onClick={() => setActiveTab(t)}
                  >
                    {t}
                  </button>
                ))}
              </div>
              {activeTab === 'Params' && (
                <div className="form-group">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                    <label className="form-label" style={{ marginBottom: 0 }}>Query parameters</label>
                    <Button type="button" variant="ghost" onClick={addParamRow}>+ Add param</Button>
                  </div>
                  <div className="request-editor__params">
                    {paramRows.length === 0 && (
                      <p className="text-muted" style={{ fontSize: 'var(--font-size-small)' }}>No query params. Add params to append to URL when sending.</p>
                    )}
                    {paramRows.map(row => (
                      <div key={row.id} className="request-editor__header-row" style={{ display: 'flex', gap: 8, marginBottom: 6 }}>
                        <input type="text" className="field-input" placeholder="Key" value={row.key} onChange={e => updateParamRow(row.id, 'key', e.target.value)} style={{ flex: 1 }} />
                        <input type="text" className="field-input" placeholder="Value" value={row.value} onChange={e => updateParamRow(row.id, 'value', e.target.value)} style={{ flex: 1 }} />
                        <Button type="button" variant="ghost" onClick={() => removeParamRow(row.id)} aria-label="Remove">Remove</Button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {activeTab === 'Headers' && (
                <div className="form-group">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                    <label className="form-label" style={{ marginBottom: 0 }}>Headers</label>
                    <Button type="button" variant="ghost" onClick={addHeaderRow}>+ Add header</Button>
                  </div>
                  <div className="request-editor__headers">
                    {headerRows.map(row => (
                      <div key={row.id} className="request-editor__header-row">
                        <input type="text" className="field-input" placeholder="Header name" value={row.key} onChange={e => updateHeaderRow(row.id, 'key', e.target.value)} />
                        <input type="text" className="field-input" placeholder="Value" value={row.value} onChange={e => updateHeaderRow(row.id, 'value', e.target.value)} />
                        <Button type="button" variant="ghost" onClick={() => removeHeaderRow(row.id)} aria-label="Remove header">Remove</Button>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {activeTab === 'Body' && (
                <div className="form-group">
                  <label className="form-label">Body (optional) — JSON or form data</label>
                  <textarea
                    className="field-input"
                    placeholder='{"key": "value"} or form data'
                    value={body}
                    onChange={e => setBody(e.target.value)}
                    rows={6}
                    style={{ fontFamily: 'var(--font-mono, monospace)', resize: 'vertical' }}
                  />
                  {response != null && (
                    <div className="request-editor__response" style={{ marginTop: 16, padding: 12, background: 'var(--panel2, #f9fafb)', borderRadius: 8, border: '1px solid var(--border-color, #e5e7eb)' }}>
                      <div className="form-label" style={{ marginBottom: 8 }}>Response</div>
                      <div style={{ display: 'flex', gap: 12, marginBottom: 8, flexWrap: 'wrap' }}>
                        {response.status != null && <span>Status: <strong>{response.status}</strong></span>}
                        {response.elapsed_ms != null && <span>Time: <strong>{response.elapsed_ms} ms</strong></span>}
                        {response.ok != null && <span>{response.ok ? '✅ OK' : '❌ Failed'}</span>}
                        {response.error && <span style={{ color: 'var(--color-error)' }}>{response.error}</span>}
                      </div>
                      {response.body_preview && (
                        <pre style={{ margin: 0, fontSize: 12, overflow: 'auto', maxHeight: 200, whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
                          {response.body_preview}
                        </pre>
                      )}
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
        <div className="modal-panel__footer">
          {mode === 'edit' && (
            <Button type="button" variant="danger" onClick={handleDelete} disabled={saving}>
              Delete
            </Button>
          )}
          <div style={{ flex: 1 }} />
          <Button type="button" variant="ghost" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="button" variant="primary" onClick={handleSave} disabled={saving || loading}>
            {saving ? 'Saving…' : 'Save'}
          </Button>
        </div>
      </div>
    </div>
  );
};
