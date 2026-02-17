import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Table } from '../components/ui/Table';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import { useWorkspace } from '../context/WorkspaceContext';
import { RequestEditor } from '../components/request/RequestEditor';
import type { RequestSummary } from '../components/layout/WorkspaceSidebar';

export const CollectionsPage: React.FC = () => {
  const { collections, selectedCollection, refreshCollections, currentWorkspace } = useWorkspace();
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [renaming, setRenaming] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState('');
  const [deleting, setDeleting] = useState<string | null>(null);
  const [editorMode, setEditorMode] = useState<'create' | 'edit' | null>(null);
  const [editingNamePath, setEditingNamePath] = useState<string | null>(null);
  const [confirmDialog, setConfirmDialog] = useState<{ open: boolean; title: string; message: string; onConfirm: () => void }>({ open: false, title: '', message: '', onConfirm: () => {} });

  const workspaceId = currentWorkspace?.id ?? 'default';

  useEffect(() => {
    const state = location.state as { openRequestEditor?: 'create' } | null;
    if (state?.openRequestEditor === 'create') {
      setEditorMode('create');
      setEditingNamePath(null);
      navigate('.', { replace: true, state: {} });
    }
  }, [location.state, navigate]);

  const currentRequests = React.useMemo(() => {
    const col = collections.find(c => c.name === selectedCollection);
    return col?.requests ?? [];
  }, [collections, selectedCollection]);

  const handleRunRequest = (req: RequestSummary, mode: 'api' | 'load' | 'security' | 'api+load+security') => {
    navigate('/run', {
      state: {
        initialScope: 'single',
        initialUrl: req.url,
        initialMethod: req.method,
        initialMode: mode,
      },
    });
  };

  const startRename = (groupName: string) => {
    setRenaming(groupName);
    setRenameValue(groupName);
  };
  const cancelRename = () => {
    setRenaming(null);
    setRenameValue('');
  };
  const submitRename = async () => {
    if (!renaming || !renameValue.trim()) return;
    const newName = renameValue.trim();
    if (newName === renaming) {
      cancelRename();
      return;
    }
    try {
      const url = `${API_BASE_URL}/api/collections/groups/${encodeURIComponent(renaming)}?workspace_id=${encodeURIComponent(workspaceId)}`;
      const res = await authFetch(url, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: newName }),
      });
      if (!res.ok) {
        const json = await res.json().catch(() => ({}));
        addToast((json.detail as string) || 'Rename failed', 'error');
        return;
      }
      await refreshCollections();
      cancelRename();
      addToast('Collection renamed', 'success');
    } catch (e: unknown) {
      addToast(e instanceof Error ? e.message : 'Rename failed', 'error');
    }
  };

  const handleDeleteClick = (groupName: string) => {
    setConfirmDialog({
      open: true,
      title: 'Delete collection',
      message: `Delete "${groupName}" and all its requests? This cannot be undone.`,
      onConfirm: () => {
        setConfirmDialog(prev => ({ ...prev, open: false }));
        performDeleteGroup(groupName);
      },
    });
  };

  const performDeleteGroup = async (groupName: string) => {
    setDeleting(groupName);
    try {
      const url = `${API_BASE_URL}/api/collections/groups/${encodeURIComponent(groupName)}?workspace_id=${encodeURIComponent(workspaceId)}`;
      const res = await authFetch(url, { method: 'DELETE' });
      if (!res.ok) {
        const json = await res.json().catch(() => ({}));
        addToast((json.detail as string) || 'Delete failed', 'error');
        return;
      }
      await refreshCollections();
      addToast('Collection deleted', 'success');
    } catch (e: unknown) {
      addToast(e instanceof Error ? e.message : 'Delete failed', 'error');
    } finally {
      setDeleting(null);
    }
  };

  return (
    <div className="app-main__content">
        <section className="dashboard-welcome">
          <h1 className="page-title">Test collections</h1>
          <p className="text-muted">
            Select a collection in the sidebar to view and run its API requests. Use Quick run to execute functional, load, security, or full suite tests.
          </p>
        </section>

        {collections.length > 0 && (
          <Card style={{ marginBottom: 24 }}>
            <h3 className="section-title" style={{ marginTop: 0 }}>Collections</h3>
            <ul style={{ listStyle: 'none', padding: 0, margin: 0 }}>
              {collections.map(col => (
                <li
                  key={col.name}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 12,
                    padding: '10px 0',
                    borderBottom: '1px solid var(--color-border-card)',
                  }}
                >
                  {renaming === col.name ? (
                    <>
                      <input
                        type="text"
                        className="field-input"
                        value={renameValue}
                        onChange={e => setRenameValue(e.target.value)}
                        onKeyDown={e => { if (e.key === 'Enter') submitRename(); if (e.key === 'Escape') cancelRename(); }}
                        style={{ flex: 1, maxWidth: 280 }}
                        autoFocus
                      />
                      <Button type="button" variant="primary" onClick={submitRename}>Save</Button>
                      <Button type="button" variant="ghost" onClick={cancelRename}>Cancel</Button>
                    </>
                  ) : (
                    <>
                      <strong>{col.name}</strong>
                      <span style={{ color: 'var(--color-text-muted)', fontSize: 'var(--font-size-small)' }}>
                        ({col.requests.length} requests)
                      </span>
                      <Button type="button" variant="ghost" size="small" onClick={() => startRename(col.name)}>Rename</Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="small"
                        onClick={() => handleDeleteClick(col.name)}
                        disabled={deleting === col.name}
                      >
                        {deleting === col.name ? 'Deleting…' : 'Delete'}
                      </Button>
                    </>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        )}

        {!selectedCollection ? (
          <Card>
            <p className="text-muted" style={{ margin: 0 }}>
              Select a collection from the sidebar, or use <strong>Import</strong> to add a Postman collection.
            </p>
          </Card>
        ) : (
          <Card>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
              <h3 className="section-title" style={{ margin: 0 }}>
                {selectedCollection} — Requests
              </h3>
              <Button
                type="button"
                variant="primary"
                onClick={() => { setEditorMode('create'); setEditingNamePath(null); }}
              >
                Add API request
              </Button>
            </div>
            {currentRequests.length === 0 ? (
              <p className="text-muted" style={{ margin: 0 }}>
                This collection has no requests. Click <strong>Add API request</strong> to create one, or Import a Postman collection.
              </p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <th>Method</th>
                    <th>Request</th>
                    <th>URL</th>
                    <th style={{ width: 280 }}>Quick run</th>
                    <th style={{ width: 100 }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {currentRequests.map(req => (
                    <tr key={req.name_path}>
                      <td>
                        <span
                          className="method-badge"
                          style={{
                            backgroundColor:
                              req.method === 'GET'
                                ? 'var(--method-get)'
                                : req.method === 'POST'
                                  ? 'var(--method-post)'
                                  : req.method === 'PUT'
                                    ? 'var(--method-put)'
                                    : req.method === 'PATCH'
                                      ? 'var(--method-patch)'
                                      : req.method === 'DELETE'
                                        ? 'var(--method-delete)'
                                        : 'var(--color-text-muted)',
                          }}
                        >
                          {req.method}
                        </span>
                      </td>
                      <td>{req.name_path}</td>
                      <td style={{ maxWidth: 280, overflow: 'hidden', textOverflow: 'ellipsis' }} title={req.url}>
                        {req.url}
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                          <Button
                            variant="primary"
                            type="button"
                            onClick={() => handleRunRequest(req, 'api')}
                          >
                            Functional
                          </Button>
                          <Button
                            variant="secondary"
                            type="button"
                            onClick={() => handleRunRequest(req, 'load')}
                          >
                            Load
                          </Button>
                          <Button
                            variant="secondary"
                            type="button"
                            onClick={() => handleRunRequest(req, 'security')}
                          >
                            Security
                          </Button>
                          <Button
                            variant="outline"
                            type="button"
                            onClick={() => handleRunRequest(req, 'api+load+security')}
                          >
                            Suite
                          </Button>
                        </div>
                      </td>
                      <td>
                        <Button
                          type="button"
                          variant="ghost"
                          onClick={() => { setEditorMode('edit'); setEditingNamePath(req.name_path); }}
                        >
                          Edit
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Card>
        )}

        <RequestEditor
          open={editorMode !== null}
          mode={editorMode === 'create' ? 'create' : 'edit'}
          groupName={selectedCollection}
          collectionNames={collections.map(c => c.name)}
          namePath={editingNamePath}
          workspaceId={workspaceId}
          onClose={() => { setEditorMode(null); setEditingNamePath(null); }}
          onSuccess={refreshCollections}
          onOpenConfirm={opts => setConfirmDialog({ open: true, title: opts.title, message: opts.message, onConfirm: opts.onConfirm })}
        />

        <ConfirmDialog
          open={confirmDialog.open}
          title={confirmDialog.title}
          message={confirmDialog.message}
          confirmLabel={confirmDialog.title.includes('collection') ? 'Delete' : 'Delete'}
          variant="danger"
          onConfirm={() => {
            confirmDialog.onConfirm();
            setConfirmDialog(prev => ({ ...prev, open: false }));
          }}
          onCancel={() => setConfirmDialog(prev => ({ ...prev, open: false }))}
        />
      </div>
  );
};
