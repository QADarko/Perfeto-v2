import React, { useEffect, useMemo, useState } from 'react';
import { API_BASE_URL, useAuthenticatedFetch } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import type { CollectionSummary } from '../layout/WorkspaceSidebar';
import { Button } from '../ui/Button';
import { checkState, listChoices, nameError, selectablePaths, togglePaths, type BuilderFolder } from './requestChoices';

const METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'];
const SUGGESTED_NAMES = ['Smoke', 'Regression'];

interface CollectionBuilderProps {
  collections: CollectionSummary[];
  /** Existing collection to add requests to, or null to build a new one. */
  target: string | null;
  workspaceId: string;
  onClose: () => void;
  onSaved: (name: string) => void;
}

/** Checkbox for a whole collection or folder; shows a dash when only some of it is selected. */
const GroupCheckbox: React.FC<{ paths: string[]; selected: Set<string>; label: string; onToggle: (paths: string[]) => void }> = ({
  paths, selected, label, onToggle,
}) => {
  const state = checkState(paths, selected);
  return (
    <input
      type="checkbox"
      aria-label={label}
      disabled={paths.length === 0}
      checked={state === 'all'}
      ref={el => { if (el) el.indeterminate = state === 'some'; }}
      onChange={() => onToggle(paths)}
    />
  );
};

export const CollectionBuilder: React.FC<CollectionBuilderProps> = ({ collections, target, workspaceId, onClose, onSaved }) => {
  const authFetch = useAuthenticatedFetch();
  const { addToast } = useToast();
  const [name, setName] = useState('');
  const [search, setSearch] = useState('');
  const [method, setMethod] = useState('');
  const [onlySelected, setOnlySelected] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const choices = useMemo(
    () => listChoices(collections, target, { search, method, only: onlySelected ? selected : undefined }),
    [collections, target, search, method, onlySelected, selected],
  );
  const shownPaths = useMemo(() => choices.flatMap(c => selectablePaths(c.folders)), [choices]);
  const isFiltered = Boolean(search.trim() || method || onlySelected);

  const toggle = (paths: string[]) => setSelected(s => togglePaths(paths, s));
  const toggleOpen = (collection: string) => setOpen(o => togglePaths([collection], o));

  const save = async () => {
    const problem = target ? null : nameError(name, collections);
    if (problem) {
      setError(problem);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      // In the order of the list, so requests also run in that order.
      const paths = collections.flatMap(c => c.requests.map(r => r.name_path)).filter(p => selected.has(p));
      const res = await authFetch(`${API_BASE_URL}/api/collections/groups?workspace_id=${encodeURIComponent(workspaceId)}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: target ?? name.trim(), name_paths: paths, add_to_existing: target !== null }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) {
        setError(typeof json.detail === 'string' ? json.detail : 'The collection could not be saved.');
        return;
      }
      const added = `${json.added} request${json.added === 1 ? '' : 's'}`;
      addToast(target ? `Added ${added} to ${json.name}` : `Created ${json.name} with ${added}`, 'success');
      onSaved(json.name);
    } catch {
      setError('Could not reach the server. Nothing was saved.');
    } finally {
      setSaving(false);
    }
  };

  const renderFolder = (collection: string, folder: BuilderFolder) => (
    <div key={folder.name} className="builder__folder">
      {folder.name && (
        <label className="builder__row">
          <GroupCheckbox
            paths={selectablePaths([folder])}
            selected={selected}
            label={`Select all in ${collection} / ${folder.name}`}
            onToggle={toggle}
          />
          <span className="text-muted">{folder.name}</span>
        </label>
      )}
      <div className={folder.name ? 'builder__folder-requests' : undefined}>
        {folder.requests.map(r => (
          <label key={r.name_path} className={`builder__row${r.alreadyAdded ? ' builder__row--disabled' : ''}`}>
            <input
              type="checkbox"
              checked={r.alreadyAdded || selected.has(r.name_path)}
              disabled={r.alreadyAdded}
              onChange={() => toggle([r.name_path])}
            />
            <span className="method-badge" style={{ backgroundColor: `var(--method-${r.method.toLowerCase()})` }}>{r.method}</span>
            <span className="builder__name">{r.label}</span>
            <span className="builder__url" title={r.url}>{r.alreadyAdded ? 'Already added' : r.url}</span>
          </label>
        ))}
      </div>
    </div>
  );

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="collection-builder-title">
      <div className="modal-backdrop" aria-hidden />
      <div className="modal-panel modal-panel--lg">
        <div className="modal-panel__header">
          <h2 id="collection-builder-title" className="modal-panel__title">
            {target ? `Add requests to ${target}` : 'New collection from existing requests'}
          </h2>
          <button type="button" className="modal-panel__close" onClick={onClose} aria-label="Close">×</button>
        </div>
        <div className="modal-panel__body">
          {!target && (
            <div style={{ display: 'flex', alignItems: 'flex-end', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
              <label style={{ flex: '1 1 240px' }}>
                <span className="field-label">Collection name</span>
                <input
                  type="text"
                  className="field-input"
                  style={{ width: '100%', boxSizing: 'border-box' }}
                  value={name}
                  maxLength={256}
                  placeholder="For example Smoke"
                  onChange={e => { setName(e.target.value); setError(null); }}
                  autoFocus
                />
              </label>
              {SUGGESTED_NAMES.filter(n => !nameError(n, collections)).map(n => (
                <Button key={n} type="button" variant="outline" size="small" onClick={() => { setName(n); setError(null); }}>{n}</Button>
              ))}
            </div>
          )}
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <input
              type="search"
              className="field-input"
              style={{ flex: '1 1 240px' }}
              placeholder="Search by name, folder or URL"
              aria-label="Search requests"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
            <select className="field-input" style={{ width: 'auto' }} aria-label="Filter by method" value={method} onChange={e => setMethod(e.target.value)}>
              <option value="">All methods</option>
              {METHODS.map(m => <option key={m} value={m}>{m}</option>)}
            </select>
            <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 'var(--font-size-small)' }}>
              <input type="checkbox" checked={onlySelected} onChange={e => setOnlySelected(e.target.checked)} />
              Only selected
            </label>
          </div>
          <div className="builder__list">
            {choices.length === 0 ? (
              <p className="text-muted" style={{ margin: 12 }}>{onlySelected && selected.size === 0 ? 'Nothing selected yet.' : 'No requests match.'}</p>
            ) : (
              <>
                {isFiltered && shownPaths.length > 0 && (
                  <label className="builder__row" style={{ padding: '8px 12px' }}>
                    <GroupCheckbox paths={shownPaths} selected={selected} label="Select all shown requests" onToggle={toggle} />
                    Select all {shownPaths.length} shown
                  </label>
                )}
                {choices.map(c => {
                  const paths = selectablePaths(c.folders);
                  const total = c.folders.reduce((n, f) => n + f.requests.length, 0);
                  const chosen = paths.filter(p => selected.has(p)).length;
                  const isOpen = isFiltered || open.has(c.name);
                  return (
                    <div key={c.name} className="builder__collection">
                      <div className="builder__head">
                        <GroupCheckbox paths={paths} selected={selected} label={`Select all in ${c.name}`} onToggle={toggle} />
                        <button type="button" className="builder__toggle" aria-expanded={isOpen} disabled={isFiltered} onClick={() => toggleOpen(c.name)}>
                          <span aria-hidden>{isOpen ? '▾' : '▸'}</span> {c.name}{' '}
                          <span className="text-muted" style={{ fontWeight: 400 }}>
                            ({chosen ? `${chosen} of ${total} selected` : total})
                          </span>
                        </button>
                      </div>
                      {isOpen && c.folders.map(f => renderFolder(c.name, f))}
                    </div>
                  );
                })}
              </>
            )}
          </div>
          <p className="text-muted" style={{ margin: '10px 0 0', fontSize: 'var(--font-size-small)' }}>
            Requests are copied. Later changes to an original do not change its copy.
          </p>
          {error && <p role="alert" style={{ margin: '10px 0 0', color: 'var(--color-error)' }}>{error}</p>}
        </div>
        <div className="modal-panel__footer">
          <span style={{ flex: 1 }}>{selected.size} selected</span>
          {selected.size > 0 && <Button type="button" variant="ghost" onClick={() => setSelected(new Set())}>Clear</Button>}
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="button" variant="primary" disabled={selected.size === 0 || saving} onClick={save}>
            {saving ? 'Saving…' : target ? 'Add requests' : 'Create collection'}
          </Button>
        </div>
      </div>
    </div>
  );
};
