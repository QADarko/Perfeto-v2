import React, { useCallback, useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../../context/AuthContext';
import { WorkspaceProvider } from '../../context/WorkspaceContext';
import { AppHeader } from './AppHeader';
import { WorkspaceSidebar, type CollectionSummary } from './WorkspaceSidebar';

export const AppShell: React.FC = () => {
  const authFetch = useAuthenticatedFetch();
  const [collections, setCollections] = useState<CollectionSummary[]>([]);
  const [sidebarError, setSidebarError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [selectedCollection, setSelectedCollection] = useState<string | null>(null);

  const refreshCollections = useCallback(async () => {
    try {
      const res = await authFetch(`${API_BASE_URL}/api/collections`);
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
  }, [selectedCollection, authFetch]);

  useEffect(() => {
    refreshCollections();
  }, []);

  const handleToggleExpand = (name: string) => {
    setExpanded(prev => ({ ...prev, [name]: !(prev[name] ?? true) }));
  };

  return (
    <WorkspaceProvider
      value={{
        selectedCollection,
        collections,
        setSelectedCollection,
        refreshCollections,
      }}
    >
      <div className="app-shell">
        <AppHeader environment="PROD" />
        <nav className="nav-tabs">
          <NavLink to="/dashboard" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            Dashboard
          </NavLink>
          <NavLink to="/collections" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            Collections
          </NavLink>
          <NavLink to="/run" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            Run
          </NavLink>
          <NavLink to="/reports" className={({ isActive }) => isActive ? 'nav-tab nav-tab--active' : 'nav-tab'}>
            Reports
          </NavLink>
        </nav>
        <div className="app-body">
          <WorkspaceSidebar
            workspaceName="Default workspace"
            collections={collections}
            expanded={expanded}
            onToggleExpand={handleToggleExpand}
            selectedCollection={selectedCollection}
            onSelectCollection={setSelectedCollection}
            onImportSuccess={refreshCollections}
            error={sidebarError}
          />
          <main className="app-main">
            <Outlet />
          </main>
        </div>
      </div>
    </WorkspaceProvider>
  );
}
