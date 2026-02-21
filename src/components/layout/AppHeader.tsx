import React, { useEffect, useRef, useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { API_BASE_URL, useAuth, useAuthenticatedFetch } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Button } from '../ui/Button';
import { AppLogo } from './AppLogo';

type WorkspaceItem = { id: string; name: string };

const ENV_OPTIONS = ['PROD', 'STAGE'] as const;

interface AppHeaderProps {
  environment: string;
  onEnvironmentChange?: (env: string) => void;
  currentWorkspace: string;
  workspaces: WorkspaceItem[];
  onWorkspaceSelect: (workspace: WorkspaceItem) => void;
  onCreateWorkspace?: (name: string) => Promise<WorkspaceItem | null>;
  workspaceDropdownOpen: boolean;
  onWorkspaceDropdownToggle: () => void;
  onWorkspaceDropdownClose: () => void;
}

export const AppHeader: React.FC<AppHeaderProps> = ({
  environment,
  onEnvironmentChange,
  currentWorkspace,
  workspaces,
  onWorkspaceSelect,
  onCreateWorkspace,
  workspaceDropdownOpen,
  onWorkspaceDropdownToggle,
  onWorkspaceDropdownClose,
}) => {
  const navigate = useNavigate();
  const { logout } = useAuth();
  const { addToast } = useToast();
  const authFetch = useAuthenticatedFetch();
  const [newWorkspaceName, setNewWorkspaceName] = useState('');
  const [creating, setCreating] = useState(false);
  const [envDropdownOpen, setEnvDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const envDropdownRef = useRef<HTMLDivElement>(null);
  const [avatarUrl, setAvatarUrl] = useState<string | null>(null);
  const [avatarInitial, setAvatarInitial] = useState<string>('P');

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) onWorkspaceDropdownClose();
    };
    if (workspaceDropdownOpen) document.addEventListener('click', close);
    return () => document.removeEventListener('click', close);
  }, [workspaceDropdownOpen, onWorkspaceDropdownClose]);

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (envDropdownRef.current && !envDropdownRef.current.contains(e.target as Node)) setEnvDropdownOpen(false);
    };
    if (envDropdownOpen) document.addEventListener('click', close);
    return () => document.removeEventListener('click', close);
  }, [envDropdownOpen]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await authFetch(`${API_BASE_URL}/api/me`);
        if (!res.ok || cancelled) return;
        const data = await res.json().catch(() => ({}));
        if (cancelled) return;
        if (typeof data.email === 'string') {
          const email: string = data.email;
          const firstName: string | undefined = data.first_name ?? undefined;
          const initial = (firstName || email).trim().charAt(0).toUpperCase() || 'P';
          setAvatarInitial(initial);
        }
        if (typeof data.avatar_url === 'string' && data.avatar_url) {
          setAvatarUrl(data.avatar_url);
        } else {
          setAvatarUrl(null);
        }
      } catch {
        // best-effort; ignore
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [authFetch]);

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  const handleCreateWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    const name = newWorkspaceName.trim();
    if (!name || !onCreateWorkspace || creating) return;
    setCreating(true);
    try {
      const w = await onCreateWorkspace(name);
      if (w) {
        onWorkspaceSelect(w);
        setNewWorkspaceName('');
        addToast('Workspace created', 'success');
      } else {
        addToast('Failed to create workspace', 'error');
      }
    } catch (err) {
      addToast(err instanceof Error ? err.message : 'Failed to create workspace', 'error');
    } finally {
      setCreating(false);
    }
  };

  return (
    <header className="app-header">
      <div className="app-header__left">
        <Link to="/dashboard" className="app-header__brand" aria-label="Perfeto – go to Dashboard">
          <AppLogo variant="header" />
          <div className="app-header__title">
            <div className="app-header__title-main">Perfeto</div>
            <div className="app-header__title-sub">
              API Runtime Intelligence Platform
            </div>
          </div>
        </Link>
        <div className="workspace-dropdown" ref={dropdownRef}>
          <button
            type="button"
            className="workspace-dropdown__trigger"
            onClick={e => { e.stopPropagation(); onWorkspaceDropdownToggle(); }}
            aria-expanded={workspaceDropdownOpen}
            aria-haspopup="listbox"
          >
            <span className="workspace-dropdown__label">Workspace</span>
            <span className="workspace-dropdown__value">{currentWorkspace}</span>
            <span className="workspace-dropdown__chevron" aria-hidden>{workspaceDropdownOpen ? '▴' : '▾'}</span>
          </button>
          {workspaceDropdownOpen && (
            <div className="workspace-dropdown__panel" role="presentation">
              <ul className="workspace-dropdown__menu" role="listbox">
                {workspaces.map(w => (
                  <li key={w.id}>
                    <button
                      type="button"
                      role="option"
                      aria-selected={w.name === currentWorkspace}
                      className={'workspace-dropdown__option' + (w.name === currentWorkspace ? ' workspace-dropdown__option--active' : '')}
                      onClick={e => { e.stopPropagation(); onWorkspaceSelect(w); }}
                    >
                      {w.name}
                    </button>
                  </li>
                ))}
              </ul>
              {onCreateWorkspace && (
                <form className="workspace-dropdown__create" onSubmit={handleCreateWorkspace}>
                  <input
                    type="text"
                    className="field-input workspace-dropdown__create-input"
                    placeholder="New workspace name"
                    value={newWorkspaceName}
                    onChange={e => setNewWorkspaceName(e.target.value)}
                    disabled={creating}
                  />
                  <Button type="submit" variant="secondary" disabled={!newWorkspaceName.trim() || creating}>
                    {creating ? 'Creating…' : 'Create'}
                  </Button>
                </form>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="app-header__right">
        {onEnvironmentChange ? (
          <div className="workspace-dropdown env-dropdown" ref={envDropdownRef}>
            <button
              type="button"
              className="workspace-dropdown__trigger badge-pill badge-pill--env"
              onClick={() => setEnvDropdownOpen(o => !o)}
              aria-expanded={envDropdownOpen}
            >
              {environment} ▾
            </button>
            {envDropdownOpen && (
              <ul className="workspace-dropdown__menu" role="listbox">
                {ENV_OPTIONS.map(env => (
                  <li key={env}>
                    <button
                      type="button"
                      role="option"
                      className={'workspace-dropdown__option' + (env === environment ? ' workspace-dropdown__option--active' : '')}
                      onClick={() => { onEnvironmentChange(env); setEnvDropdownOpen(false); }}
                    >
                      {env}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : (
          <span className="badge-pill badge-pill--env">{environment}</span>
        )}
        <Link to="/account" className="user-avatar-link" aria-label="Account" title="Account">
          <span className="user-avatar" aria-hidden>
            {avatarUrl ? (
              // eslint-disable-next-line jsx-a11y/img-redundant-alt
              <img
                src={avatarUrl}
                alt="User avatar"
                style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: '50%' }}
              />
            ) : (
              <span>{avatarInitial}</span>
            )}
          </span>
        </Link>
        <Button variant="ghost" type="button" onClick={handleLogout}>
          Sign out
        </Button>
      </div>
    </header>
  );
};

