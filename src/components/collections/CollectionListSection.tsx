import React from 'react';
import { Card } from '../ui/Card';
import { Button } from '../ui/Button';

export interface CollectionItem {
  name: string;
  requests: { name_path: string; method: string; url: string }[];
}

export interface CollectionListSectionProps {
  collections: CollectionItem[];
  renaming: string | null;
  renameValue: string;
  onRenameValueChange: (value: string) => void;
  onStartRename: (groupName: string) => void;
  onCancelRename: () => void;
  onSubmitRename: () => void;
  onDeleteClick: (groupName: string) => void;
  deleting: string | null;
  onBuild: () => void;
  onAddRequests: (groupName: string) => void;
}

export const CollectionListSection: React.FC<CollectionListSectionProps> = ({
  collections,
  renaming,
  renameValue,
  onRenameValueChange,
  onStartRename,
  onCancelRename,
  onSubmitRename,
  onDeleteClick,
  deleting,
  onBuild,
  onAddRequests,
}) => (
  <>
    <section className="dashboard-welcome">
      <h1 className="page-title">Test collections</h1>
      <p className="text-muted">
        Select a collection in the sidebar to view and run its API requests. Use Quick run to execute functional, load, security, or full suite tests.
      </p>
    </section>

    {collections.length > 0 && (
      <Card style={{ marginBottom: 24 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 8 }}>
          <h3 className="section-title" style={{ margin: 0 }}>Collections</h3>
          <Button type="button" variant="primary" onClick={onBuild}>New from existing requests</Button>
        </div>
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
                    onChange={e => onRenameValueChange(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter') onSubmitRename(); if (e.key === 'Escape') onCancelRename(); }}
                    style={{ flex: 1, maxWidth: 280 }}
                    autoFocus
                  />
                  <Button type="button" variant="primary" onClick={onSubmitRename}>Save</Button>
                  <Button type="button" variant="ghost" onClick={onCancelRename}>Cancel</Button>
                </>
              ) : (
                <>
                  <strong>{col.name}</strong>
                  <span style={{ color: 'var(--color-text-muted)', fontSize: 'var(--font-size-small)' }}>
                    ({col.requests.length} requests)
                  </span>
                  <Button type="button" variant="ghost" size="small" onClick={() => onAddRequests(col.name)}>Add existing requests</Button>
                  <Button type="button" variant="ghost" size="small" onClick={() => onStartRename(col.name)}>Rename</Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="small"
                    onClick={() => onDeleteClick(col.name)}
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
  </>
);
