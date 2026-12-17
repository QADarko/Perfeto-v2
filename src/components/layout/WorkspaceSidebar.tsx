import React, { useRef, useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Button } from '../ui/Button';

export type RequestSummary = {
  name_path: string;
  method: string;
  url: string;
  /** Path of the original, for a request in a collection built from others. */
  copied_from?: string | null;
};

export type CollectionSummary = {
  name: string;
  requests: RequestSummary[];
};

interface WorkspaceSidebarProps {
  workspaceName: string;
  workspaceId: string;
  collections: CollectionSummary[];
  expanded: Record<string, boolean>;
  onToggleExpand: (name: string) => void;
  selectedCollection: string | null;
  onSelectCollection: (name: string) => void;
  onImportSuccess: () => void;
  error: string | null;
}

const METHOD_COLORS: Record<string, string> = {
  GET: 'var(--method-get)',
  POST: 'var(--method-post)',
  PUT: 'var(--method-put)',
  PATCH: 'var(--method-patch)',
  DELETE: 'var(--method-delete)',
};

function MethodBadge({ method }: { method: string }) {
  const m = method.toUpperCase();
  const color = METHOD_COLORS[m] || 'var(--color-text-muted)';
  return (
    <span
      className="method-badge"
      style={{ backgroundColor: color }}
    >
      {m}
    </span>
  );
}

export const WorkspaceSidebar: React.FC<WorkspaceSidebarProps> = ({
  workspaceName,
  workspaceId,
  collections,
  expanded,
  onToggleExpand,
  selectedCollection,
  onSelectCollection,
  onImportSuccess,
  error,
}) => {
  const [search, setSearch] = useState('');
  const asideRef = useRef<HTMLElement>(null);

  // End the sidebar at the bottom of the window, also while the page header is still in view above it.
  useEffect(() => {
    const fit = () => {
      const body = asideRef.current?.parentElement;
      if (body) asideRef.current?.style.setProperty('--sidebar-top', `${Math.max(0, body.getBoundingClientRect().top)}px`);
    };
    fit();
    window.addEventListener('scroll', fit, { passive: true });
    window.addEventListener('resize', fit);
    return () => {
      window.removeEventListener('scroll', fit);
      window.removeEventListener('resize', fit);
    };
  }, []);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const navigate = useNavigate();
  const { addToast } = useToast();
  const authFetch = useAuthenticatedFetch();
  const filtered = search.trim()
    ? collections.filter(c => c.name.toLowerCase().includes(search.toLowerCase()))
    : collections;

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const form = new FormData();
      form.append('file', file);
      const url = `${API_BASE_URL}/api/import-postman?workspace_id=${encodeURIComponent(workspaceId)}`;
      const res = await authFetch(url, {
        method: 'POST',
        body: form,
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error((json.detail as string) || 'Import failed');
      onImportSuccess();
      const count = (json as { count?: number }).count;
      addToast(count != null ? `Imported ${count} request(s)` : 'Collection imported', 'success');
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Import failed';
      addToast(msg, 'error');
    } finally {
      e.target.value = '';
    }
  };

  const handleRequestClick = (req: RequestSummary) => {
    navigate('/run', {
      state: { initialScope: 'single', initialUrl: req.url, initialMethod: req.method, initialNamePath: req.name_path, initialWorkspaceId: workspaceId },
    });
  };

  return (
    <aside ref={asideRef} className="workspace-sidebar">
      <div className="workspace-sidebar__header">
        <div className="workspace-sidebar__title">{workspaceName}</div>
        <div className="workspace-sidebar__actions">
          <Button
            type="button"
            variant="ghost"
            className="workspace-sidebar__btn"
            onClick={() => navigate('/collections', { state: { openRequestEditor: 'create' } })}
          >
            New
          </Button>
          <Button
            type="button"
            variant="ghost"
            className="workspace-sidebar__btn"
            onClick={() => fileInputRef.current?.click()}
          >
            Import
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".json,application/json"
            className="workspace-sidebar__file-input"
            onChange={handleImport}
          />
        </div>
      </div>

      <div className="workspace-sidebar__search">
        <input
          type="text"
          placeholder="Search collections"
          value={search}
          onChange={e => setSearch(e.target.value)}
          className="field-input workspace-sidebar__search-input"
        />
      </div>

      <div className="workspace-sidebar__section-label">Collections</div>
      {error && (
        <p className="workspace-sidebar__error">{error}</p>
      )}
      <ul className="workspace-sidebar__list">
        {filtered.length === 0 && (
          <li className="workspace-sidebar__empty">
            {collections.length === 0
              ? 'No collections. Import a Postman collection to start.'
              : 'No matches.'}
          </li>
        )}
        {filtered.map(col => {
          const isExpanded = expanded[col.name] ?? true;
          const isSelected = selectedCollection === col.name;
          return (
            <li key={col.name} className="workspace-sidebar__collection">
              <div
                className={`workspace-sidebar__collection-header ${isSelected ? 'workspace-sidebar__collection-header--selected' : ''}`}
                onClick={() => {
                  onSelectCollection(col.name);
                  onToggleExpand(col.name);
                }}
              >
                <span className="workspace-sidebar__expand-icon">
                  {isExpanded ? '▾' : '▸'}
                </span>
                <span className="workspace-sidebar__collection-name">{col.name}</span>
              </div>
              {isExpanded && (
                <ul className="workspace-sidebar__requests">
                  {col.requests.map(req => (
                    <li
                      key={req.name_path}
                      className="workspace-sidebar__request"
                      onClick={e => {
                        e.stopPropagation();
                        handleRequestClick(req);
                      }}
                    >
                      <MethodBadge method={req.method} />
                      <span className="workspace-sidebar__request-name" title={req.url}>
                        {req.name_path}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ul>
    </aside>
  );
};
