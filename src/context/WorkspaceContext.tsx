import React, { createContext, useContext } from 'react';
import type { CollectionSummary } from '../components/layout/WorkspaceSidebar';

export type WorkspaceItem = { id: string; name: string };

interface WorkspaceContextValue {
  selectedCollection: string | null;
  collections: CollectionSummary[];
  setSelectedCollection: (name: string | null) => void;
  refreshCollections: () => Promise<void>;
  currentWorkspace: WorkspaceItem | null;
  workspaces: WorkspaceItem[];
  setCurrentWorkspace: (w: WorkspaceItem | null) => void;
  refreshWorkspaces: () => Promise<void>;
  currentEnvironment: string;
  setCurrentEnvironment: (env: string) => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

export const WorkspaceProvider: React.FC<{
  value: WorkspaceContextValue;
  children: React.ReactNode;
}> = ({ value, children }) => (
  <WorkspaceContext.Provider value={value}>{children}</WorkspaceContext.Provider>
);

export const useWorkspace = (): WorkspaceContextValue => {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) throw new Error('useWorkspace must be used within WorkspaceProvider');
  return ctx;
};
