import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { CollectionBuilder } from '../components/collections/CollectionBuilder';
import { CollectionListSection } from '../components/collections/CollectionListSection';
import { RequestTableSection } from '../components/collections/RequestTableSection';
import { RequestEditor } from '../components/request/RequestEditor';
import { ConfirmDialog } from '../components/ui/ConfirmDialog';
import type { RequestSummary } from '../components/layout/WorkspaceSidebar';

export const CollectionsPage: React.FC = () => {
  const { collections, selectedCollection, setSelectedCollection, refreshCollections, currentWorkspace } = useWorkspace();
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

  /** Collection to add requests to; '' to build a new one; null when the dialog is closed. */
  const [buildTarget, setBuildTarget] = useState<string | null>(null);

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
        initialNamePath: req.name_path,
        initialWorkspaceId: workspaceId,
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
      <CollectionListSection
        collections={collections}
        renaming={renaming}
        renameValue={renameValue}
        onRenameValueChange={setRenameValue}
        onStartRename={startRename}
        onCancelRename={cancelRename}
        onSubmitRename={submitRename}
        onDeleteClick={handleDeleteClick}
        deleting={deleting}
        onBuild={() => setBuildTarget('')}
        onAddRequests={setBuildTarget}
      />

      {buildTarget !== null && (
        <CollectionBuilder
          collections={collections}
          target={buildTarget || null}
          workspaceId={workspaceId}
          onClose={() => setBuildTarget(null)}
          onSaved={async name => {
            setBuildTarget(null);
            await refreshCollections();
            setSelectedCollection(name);
          }}
        />
      )}

      <RequestTableSection
        selectedCollection={selectedCollection}
        currentRequests={currentRequests}
        onAddRequest={() => { setEditorMode('create'); setEditingNamePath(null); }}
        onEditRequest={namePath => { setEditorMode('edit'); setEditingNamePath(namePath); }}
        onRunRequest={handleRunRequest}
      />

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
