import React, { useCallback, useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../../context/AuthContext';
import { WorkspaceProvider, type WorkspaceItem } from '../../context/WorkspaceContext';
import { ErrorBoundary } from '../ErrorBoundary';
import { AppHeader } from './AppHeader';
import { WorkspaceSidebar, type CollectionSummary } from './WorkspaceSidebar';

const WORKSPACE_STORAGE_KEY = 'perfeto_current_workspace_id';

export const AppShell: React.FC = () => {
  const authFetch = useAuthenticatedFetch();
  const [workspaces, setWorkspaces] = useState<WorkspaceItem[]>([]);
  const [currentWorkspace, setCurrentWorkspaceState] = useState<WorkspaceItem | null>(null);
  const [collections, setCollections] = useState<CollectionSummary[]>([]);
  const [sidebarError, setSidebarError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [selectedCollection, setSelectedCollection] = useState<string | null>(null);
  const [workspaceDropdownOpen, setWorkspaceDropdownOpen] = useState(false);
  const [currentEnvironment, setCurrentEnvironment] = useState('PROD');

  const setCurrentWorkspace = useCallback((w: WorkspaceItem | null) => {
    setCurrentWorkspaceState(w);
    if (w) try { localStorage.setItem(WORKSPACE_STORAGE_KEY, w.id); } catch (_) {}
  }, []);

  const refreshWorkspaces = useCallback(async () => {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/workspaces`);
      const json = await res.json().catch(() => ({}));
      if (!res.ok) return;
      const list: WorkspaceItem[] = Array.isArray(json) ? json : [];
      setWorkspaces(list);
      const savedId = (() => { try { return localStorage.getItem(WORKSPACE_STORAGE_KEY); } catch { return null; } })();
      const match = list.find(w => w.id === savedId) ?? list[0] ?? null;
      setCurrentWorkspaceState(match);
      if (match) try { localStorage.setItem(WORKSPACE_STORAGE_KEY, match.id); } catch (_) {}
    } catch (_) {}
  }, [authFetch]);

  const refreshCollections = useCallback(async () => {
    const wid = currentWorkspace?.id ?? 'default';
    try {
      const res = await authFetch(`${API_BASE_URL}/api/collections?workspace_id=${encodeURIComponent(wid)}`);
      const json = await res.json().catch(() => ({}));
      if (!res.ok) {
        setSidebarError((json.detail as string) || 'Unable to load collections.');
        return;
      }
      setSidebarError(null);
      setCollections(json);
      if (json.length && !selectedCollection) setSelectedCollection(json[0].name);
    } catch (e: any) {
      setSidebarError(e?.message || 'Network error.');
    }
  }, [currentWorkspace?.id, selectedCollection, authFetch]);

  useEffect(() => {
    refreshWorkspaces();
  }, [refreshWorkspaces]);

  useEffect(() => {
    refreshCollections();
  }, [currentWorkspace?.id, refreshCollections]);

  const handleToggleExpand = (name: string) => {
    setExpanded(prev => ({ ...prev, [name]: !(prev[name] ?? true) }));
  };

  const handleCreateWorkspace = useCallback(async (name: string): Promise<WorkspaceItem | null> => {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/workspaces`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: name.trim() }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) return null;
      await refreshWorkspaces();
      const id = json?.id ?? '';
      const wsName = json?.name ?? name.trim();
      return id ? { id, name: wsName } : null;
    } catch {
      return null;
    }
  }, [authFetch, refreshWorkspaces]);

  return (
    <WorkspaceProvider
      value={{
        selectedCollection,
        collections,
        setSelectedCollection,
        refreshCollections,
        currentWorkspace,
        workspaces,
        setCurrentWorkspace,
        refreshWorkspaces,
        currentEnvironment,
        setCurrentEnvironment,
      }}
    >
      <div className="app-shell">
        <a href="#main-content" className="skip-link">Skip to main content</a>
        <AppHeader
          environment={currentEnvironment}
          onEnvironmentChange={setCurrentEnvironment}
          currentWorkspace={currentWorkspace?.name ?? 'Default'}
          workspaces={workspaces}
          onWorkspaceSelect={w => { setCurrentWorkspace(w); setWorkspaceDropdownOpen(false); }}
          onCreateWorkspace={handleCreateWorkspace}
          workspaceDropdownOpen={workspaceDropdownOpen}
          onWorkspaceDropdownToggle={() => setWorkspaceDropdownOpen(v => !v)}
          onWorkspaceDropdownClose={() => setWorkspaceDropdownOpen(false)}
        />
        <nav className="nav-tabs" role="navigation" aria-label="Main">
          <NavLink to="/dashboard" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            <span className="nav-tab__icon" aria-hidden>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="3" width="7" height="9"/><rect x="14" y="3" width="7" height="5"/><rect x="14" y="12" width="7" height="9"/><rect x="3" y="16" width="7" height="5"/></svg>
            </span>
            Dashboard
          </NavLink>
          <NavLink to="/collections" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            <span className="nav-tab__icon" aria-hidden>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>
            </span>
            Collections
          </NavLink>
          <NavLink to="/run" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            <span className="nav-tab__icon" aria-hidden>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polygon points="5 3 19 12 5 21 5 3"/></svg>
            </span>
            Run
          </NavLink>
          <NavLink to="/reports" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            <span className="nav-tab__icon" aria-hidden>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/><path d="M16 13H8"/><path d="M16 17H8"/><path d="M10 9H8"/></svg>
            </span>
            Reports
          </NavLink>
          <NavLink to="/schedules" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            <span className="nav-tab__icon" aria-hidden>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 3"/></svg>
            </span>
            Schedules
          </NavLink>
          <NavLink to="/trends" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            <span className="nav-tab__icon" aria-hidden>
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/></svg>
            </span>
            Trends
          </NavLink>
        </nav>
        <div className="app-body">
          <WorkspaceSidebar
            workspaceName={currentWorkspace?.name ?? 'Default'}
            workspaceId={currentWorkspace?.id ?? 'default'}
            collections={collections}
            expanded={expanded}
            onToggleExpand={handleToggleExpand}
            selectedCollection={selectedCollection}
            onSelectCollection={setSelectedCollection}
            onImportSuccess={refreshCollections}
            error={sidebarError}
          />
          <main id="main-content" className="app-main" tabIndex={-1}>
            <ErrorBoundary>
              <Outlet />
            </ErrorBoundary>
          </main>
        </div>
      </div>
    </WorkspaceProvider>
  );
}
