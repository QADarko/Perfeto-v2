import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useWorkspace } from '../context/WorkspaceContext';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import type { ScheduleItem } from '../types/api';
import type { RunMode } from '../types/api';
import { formatDateTimeUTC } from '../utils/reportFormat';

const RUN_MODES: { value: RunMode; label: string }[] = [
  { value: 'api', label: 'API' },
  { value: 'load', label: 'Load' },
  { value: 'security', label: 'Security' },
  { value: 'api+load', label: 'API + Load' },
  { value: 'api+security', label: 'API + Security' },
  { value: 'load+security', label: 'Load + Security' },
  { value: 'api+load+security', label: 'API + Load + Security' },
];

const CRON_PRESETS: { value: string; label: string; cron: string }[] = [
  { value: 'hourly', label: 'Every hour', cron: '0 * * * *' },
  { value: 'daily', label: 'Daily (midnight)', cron: '0 0 * * *' },
  { value: 'weekly', label: 'Weekly (Sunday midnight)', cron: '0 0 * * 0' },
];

const ENV_OPTIONS = ['PROD', 'STAGE'];
const TIMEZONES = ['UTC', 'America/New_York', 'Europe/London', 'Europe/Berlin', 'Asia/Tokyo'];

export const SchedulesPage: React.FC = () => {
  const { currentWorkspace, collections, currentEnvironment } = useWorkspace();
  const authFetch = useAuthenticatedFetch();
  const navigate = useNavigate();
  const [items, setItems] = useState<ScheduleItem[]>([]);
  const [loading, setLoading] = useState(true);
  const workspaceId = currentWorkspace?.id ?? 'default';
  const [actionId, setActionId] = useState<string | null>(null);

  const [showCreate, setShowCreate] = useState(false);
  const [createName, setCreateName] = useState('');
  const [createRunType, setCreateRunType] = useState<RunMode>('api');
  const [createCollection, setCreateCollection] = useState('');
  const [createEnvironment, setCreateEnvironment] = useState(currentEnvironment || 'PROD');
  const [createCadence, setCreateCadence] = useState<'preset' | 'custom' | 'once'>('preset');
  const [createPreset, setCreatePreset] = useState('daily');
  const [createCron, setCreateCron] = useState('');
  const [createScheduleAt, setCreateScheduleAt] = useState('');
  const [createTimezone, setCreateTimezone] = useState('UTC');
  const [createEnabled, setCreateEnabled] = useState(true);
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [createdResult, setCreatedResult] = useState<{ id: string; next_run_at: string | null } | null>(null);

  const [editSchedule, setEditSchedule] = useState<ScheduleItem | null>(null);
  const [editName, setEditName] = useState('');
  const [editRunType, setEditRunType] = useState<RunMode>('api');
  const [editCollection, setEditCollection] = useState('');
  const [editEnvironment, setEditEnvironment] = useState('PROD');
  const [editCadence, setEditCadence] = useState<'preset' | 'custom' | 'once'>('preset');
  const [editPreset, setEditPreset] = useState('daily');
  const [editCron, setEditCron] = useState('');
  const [editScheduleAt, setEditScheduleAt] = useState('');
  const [editTimezone, setEditTimezone] = useState('UTC');
  const [editEnabled, setEditEnabled] = useState(true);
  const [editSubmitting, setEditSubmitting] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const [deleteId, setDeleteId] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const res = await authFetch(`${API_BASE_URL}/api/schedules?workspace_id=${encodeURIComponent(workspaceId)}`);
        const json = await res.json().catch(() => []);
        if (res.ok && Array.isArray(json)) {
          setItems(json as ScheduleItem[]);
        } else {
          setItems([]);
        }
      } finally {
        setLoading(false);
      }
    };
    load();
  }, [authFetch, workspaceId]);

  const runAction = async (id: string, action: 'pause' | 'resume' | 'cancel') => {
    setActionId(id);
    try {
      const res = await authFetch(`${API_BASE_URL}/api/schedules/${encodeURIComponent(id)}/${action}?workspace_id=${encodeURIComponent(workspaceId)}`, {
        method: 'POST',
      });
      if (res.ok) {
        const updated = await res.json().catch(() => null);
        if (updated) {
          setItems(prev => prev.map(p => (p.id === id ? updated : p)));
        }
      }
    } finally {
      setActionId(null);
    }
  };

  const submitCreate = async () => {
    setCreateError(null);
    setCreatedResult(null);
    let schedule_cron: string | undefined;
    let schedule_at: string | undefined;
    if (createCadence === 'once') {
      if (!createScheduleAt.trim()) {
        setCreateError('Enter a date and time for the one-time run.');
        return;
      }
      const dt = new Date(createScheduleAt.trim());
      if (Number.isNaN(dt.getTime())) {
        setCreateError('Invalid date/time.');
        return;
      }
      schedule_at = dt.toISOString();
    } else if (createCadence === 'preset') {
      const preset = CRON_PRESETS.find(p => p.value === createPreset);
      schedule_cron = preset?.cron ?? '0 0 * * *';
    } else {
      if (!createCron.trim()) {
        setCreateError('Enter a cron expression (e.g. 0 0 * * * for daily).');
        return;
      }
      schedule_cron = createCron.trim();
    }
    setCreateSubmitting(true);
    try {
      const body: Record<string, unknown> = {
        workspace_id: workspaceId,
        name: (createName || 'Unnamed').trim() || 'Unnamed',
        run_type: createRunType,
        collection_name: createCollection || undefined,
        environment: createEnvironment || undefined,
        timezone: createTimezone,
        enabled: createEnabled,
      };
      if (schedule_cron) body.schedule_cron = schedule_cron;
      if (schedule_at) body.schedule_at = schedule_at;

      const res = await authFetch(`${API_BASE_URL}/api/schedules`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok) {
        setCreateError((json.detail as string) || 'Failed to create schedule.');
        return;
      }
      setCreatedResult({ id: json.id, next_run_at: json.next_run_at ?? null });
      setShowCreate(false);
      const listRes = await authFetch(`${API_BASE_URL}/api/schedules?workspace_id=${encodeURIComponent(workspaceId)}`);
      const listJson = await listRes.json().catch(() => []);
      if (listRes.ok && Array.isArray(listJson)) setItems(listJson as ScheduleItem[]);
      setCreateRunType('api');
      setCreateName('');
      setCreateCollection('');
      setCreatePreset('daily');
      setCreateCron('');
      setCreateScheduleAt('');
    } finally {
      setCreateSubmitting(false);
    }
  };

  const toggleEnabled = async (s: ScheduleItem) => {
    if (actionId === s.id) return;
    const action = s.enabled ? 'pause' : 'resume';
    setActionId(s.id);
    try {
      const res = await authFetch(`${API_BASE_URL}/api/schedules/${encodeURIComponent(s.id)}/${action}?workspace_id=${encodeURIComponent(workspaceId)}`, { method: 'POST' });
      if (res.ok) {
        const updated = await res.json().catch(() => null);
        if (updated) setItems(prev => prev.map(p => (p.id === s.id ? updated : p)));
      }
    } finally {
      setActionId(null);
    }
  };

  const openEdit = (s: ScheduleItem) => {
    setEditSchedule(s);
    setEditName(s.name ?? '');
    setEditRunType((s.run_type as RunMode) ?? 'api');
    setEditCollection(s.collection_name ?? '');
    setEditEnvironment(s.environment ?? 'PROD');
    setEditTimezone(s.timezone ?? 'UTC');
    setEditEnabled(s.enabled ?? true);
    setEditError(null);
    if (s.schedule_at) {
      setEditCadence('once');
      try {
        setEditScheduleAt(new Date(s.schedule_at).toISOString().slice(0, 16));
      } catch {
        setEditScheduleAt('');
      }
      setEditCron('');
      setEditPreset('daily');
    } else if (s.schedule_cron) {
      const preset = CRON_PRESETS.find(p => p.cron === s.schedule_cron);
      if (preset) {
        setEditCadence('preset');
        setEditPreset(preset.value);
        setEditCron('');
        setEditScheduleAt('');
      } else {
        setEditCadence('custom');
        setEditCron(s.schedule_cron);
        setEditPreset('daily');
        setEditScheduleAt('');
      }
    } else {
      setEditCadence('preset');
      setEditPreset('daily');
      setEditCron('');
      setEditScheduleAt('');
    }
  };

  const submitEdit = async () => {
    if (!editSchedule) return;
    setEditError(null);
    let schedule_cron: string | undefined;
    let schedule_at: string | undefined;
    if (editCadence === 'once') {
      if (!editScheduleAt.trim()) {
        setEditError('Enter a date and time for one-time run.');
        return;
      }
      const dt = new Date(editScheduleAt.trim());
      if (Number.isNaN(dt.getTime())) {
        setEditError('Invalid date/time.');
        return;
      }
      schedule_at = dt.toISOString();
    } else if (editCadence === 'preset') {
      const preset = CRON_PRESETS.find(p => p.value === editPreset);
      schedule_cron = preset?.cron ?? '0 0 * * *';
    } else {
      if (!editCron.trim()) {
        setEditError('Enter a cron expression.');
        return;
      }
      schedule_cron = editCron.trim();
    }
    setEditSubmitting(true);
    try {
      const body: Record<string, unknown> = {
        name: (editName || 'Unnamed').trim() || 'Unnamed',
        run_type: editRunType,
        collection_name: editCollection || undefined,
        environment: editEnvironment || undefined,
        timezone: editTimezone,
        enabled: editEnabled,
      };
      if (schedule_cron) body.schedule_cron = schedule_cron;
      if (schedule_at) body.schedule_at = schedule_at;
      const res = await authFetch(
        `${API_BASE_URL}/api/schedules/${encodeURIComponent(editSchedule.id)}?workspace_id=${encodeURIComponent(workspaceId)}`,
        { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
      );
      const json = await res.json().catch(() => ({}));
      if (!res.ok) {
        setEditError((json.detail as string) || 'Failed to update schedule.');
        return;
      }
      setItems(prev => prev.map(p => (p.id === editSchedule.id ? json : p)));
      setEditSchedule(null);
    } finally {
      setEditSubmitting(false);
    }
  };

  const deleteSchedule = async (id: string) => {
    setDeleteId(id);
    try {
      const res = await authFetch(
        `${API_BASE_URL}/api/schedules/${encodeURIComponent(id)}?workspace_id=${encodeURIComponent(workspaceId)}`,
        { method: 'DELETE' },
      );
      if (res.ok) setItems(prev => prev.filter(p => p.id !== id));
    } finally {
      setDeleteId(null);
    }
  };

  const formatCadence = (s: ScheduleItem) => {
    if (s.schedule_at) return `At ${formatDateTimeUTC(s.schedule_at)}`;
    if (s.schedule_cron) return s.schedule_cron;
    return '—';
  };

  const formatLastRunStatus = (s: ScheduleItem) => {
    if (!s.last_run_at && s.last_status == null) return '—';
    const time = s.last_run_at ? formatDateTimeUTC(s.last_run_at) : '';
    const status = s.last_status ?? '';
    return time ? (status ? `${time} · ${status}` : time) : status || '—';
  };

  return (
    <div className="app-main__content">
      <section className="dashboard-welcome">
        <h1 className="page-title">Schedules</h1>
        <p className="text-muted">Schedule collection runs (API, Load, Security, or combo) on a cadence.</p>
      </section>

      <Card>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12, marginBottom: 16 }}>
          <h3 className="section-title" style={{ margin: 0 }}>Scheduled runs</h3>
          <Button variant="primary" onClick={() => { setShowCreate(true); setCreateError(null); setCreatedResult(null); }}>
            Create schedule
          </Button>
        </div>

        {showCreate && (
          <Card style={{ marginBottom: 24, padding: 20, border: '1px solid var(--color-border-card)', borderRadius: 12 }}>
            <h4 className="section-title" style={{ marginTop: 0, marginBottom: 16 }}>New schedule</h4>
            <div style={{ display: 'grid', gap: 14, maxWidth: 520 }}>
              <div>
                <label className="field-label">Name</label>
                <input
                  type="text"
                  placeholder="e.g. Nightly API smoke"
                  value={createName}
                  onChange={e => setCreateName(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                />
              </div>
              <div>
                <label className="field-label">Run type</label>
                <select
                  value={createRunType}
                  onChange={e => setCreateRunType(e.target.value as RunMode)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                >
                  {RUN_MODES.map(m => (
                    <option key={m.value} value={m.value}>{m.label}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="field-label">Collection / run plan</label>
                <select
                  value={createCollection}
                  onChange={e => setCreateCollection(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                >
                  <option value="">All collections</option>
                  {collections.map(c => (
                    <option key={c.name} value={c.name}>{c.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="field-label">Environment</label>
                <select
                  value={createEnvironment}
                  onChange={e => setCreateEnvironment(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                >
                  {ENV_OPTIONS.map(env => (
                    <option key={env} value={env}>{env}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className="field-label">Cadence</label>
                <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input type="radio" checked={createCadence === 'preset'} onChange={() => setCreateCadence('preset')} />
                    Preset
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input type="radio" checked={createCadence === 'custom'} onChange={() => setCreateCadence('custom')} />
                    Custom cron
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <input type="radio" checked={createCadence === 'once'} onChange={() => setCreateCadence('once')} />
                    One-time
                  </label>
                </div>
                {createCadence === 'preset' && (
                  <select
                    value={createPreset}
                    onChange={e => setCreatePreset(e.target.value)}
                    style={{ marginTop: 8, width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                  >
                    {CRON_PRESETS.map(p => (
                      <option key={p.value} value={p.value}>{p.label} ({p.cron})</option>
                    ))}
                  </select>
                )}
                {createCadence === 'custom' && (
                  <input
                    type="text"
                    placeholder="e.g. 0 0 * * * (daily)"
                    value={createCron}
                    onChange={e => setCreateCron(e.target.value)}
                    style={{ marginTop: 8, width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                  />
                )}
                {createCadence === 'once' && (
                  <input
                    type="datetime-local"
                    value={createScheduleAt}
                    onChange={e => setCreateScheduleAt(e.target.value)}
                    style={{ marginTop: 8, width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                  />
                )}
              </div>
              <div>
                <label className="field-label">Timezone</label>
                <select
                  value={createTimezone}
                  onChange={e => setCreateTimezone(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                >
                  {TIMEZONES.map(tz => (
                    <option key={tz} value={tz}>{tz}</option>
                  ))}
                </select>
              </div>
              <div>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input type="checkbox" checked={createEnabled} onChange={e => setCreateEnabled(e.target.checked)} />
                  Enabled
                </label>
              </div>
              {createError && (
                <p style={{ color: 'var(--color-error)', fontSize: 'var(--font-size-small)', margin: 0 }}>{createError}</p>
              )}
              <div style={{ display: 'flex', gap: 8 }}>
                <Button variant="primary" onClick={submitCreate} disabled={createSubmitting}>
                  {createSubmitting ? 'Creating…' : 'Create schedule'}
                </Button>
                <Button variant="outline" onClick={() => { setShowCreate(false); setCreateError(null); }}>Cancel</Button>
              </div>
            </div>
          </Card>
        )}

        {createdResult && (
          <p style={{ marginBottom: 16, padding: '10px 12px', borderRadius: 8, background: 'var(--color-panel-secondary)', fontSize: 'var(--font-size-small)' }}>
            Schedule created. ID: <code>{createdResult.id}</code>. Next run: {createdResult.next_run_at ? formatDateTimeUTC(createdResult.next_run_at) : '—'}
          </p>
        )}

        {editSchedule && (
          <Card style={{ marginBottom: 24, padding: 20, border: '1px solid var(--color-border-card)', borderRadius: 12 }}>
            <h4 className="section-title" style={{ marginTop: 0, marginBottom: 16 }}>Edit schedule · {editSchedule.name || editSchedule.id}</h4>
            <div style={{ display: 'grid', gap: 14, maxWidth: 520 }}>
              <div>
                <label className="field-label">Name</label>
                <input
                  type="text"
                  value={editName}
                  onChange={e => setEditName(e.target.value)}
                  style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}
                />
              </div>
              <div>
                <label className="field-label">Run type</label>
                <select value={editRunType} onChange={e => setEditRunType(e.target.value as RunMode)} style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}>
                  {RUN_MODES.map(m => (<option key={m.value} value={m.value}>{m.label}</option>))}
                </select>
              </div>
              <div>
                <label className="field-label">Collection</label>
                <select value={editCollection} onChange={e => setEditCollection(e.target.value)} style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}>
                  <option value="">All</option>
                  {collections.map(c => (<option key={c.name} value={c.name}>{c.name}</option>))}
                </select>
              </div>
              <div>
                <label className="field-label">Environment</label>
                <select value={editEnvironment} onChange={e => setEditEnvironment(e.target.value)} style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}>
                  {ENV_OPTIONS.map(env => (<option key={env} value={env}>{env}</option>))}
                </select>
              </div>
              <div>
                <label className="field-label">Cadence</label>
                <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}><input type="radio" checked={editCadence === 'preset'} onChange={() => setEditCadence('preset')} /> Preset</label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}><input type="radio" checked={editCadence === 'custom'} onChange={() => setEditCadence('custom')} /> Custom cron</label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6 }}><input type="radio" checked={editCadence === 'once'} onChange={() => setEditCadence('once')} /> One-time</label>
                </div>
                {editCadence === 'preset' && (
                  <select value={editPreset} onChange={e => setEditPreset(e.target.value)} style={{ marginTop: 8, width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}>
                    {CRON_PRESETS.map(p => (<option key={p.value} value={p.value}>{p.label} ({p.cron})</option>))}
                  </select>
                )}
                {editCadence === 'custom' && (
                  <input type="text" placeholder="e.g. 0 0 * * *" value={editCron} onChange={e => setEditCron(e.target.value)} style={{ marginTop: 8, width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }} />
                )}
                {editCadence === 'once' && (
                  <input type="datetime-local" value={editScheduleAt} onChange={e => setEditScheduleAt(e.target.value)} style={{ marginTop: 8, width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }} />
                )}
              </div>
              <div>
                <label className="field-label">Timezone</label>
                <select value={editTimezone} onChange={e => setEditTimezone(e.target.value)} style={{ width: '100%', padding: '8px 10px', borderRadius: 8, border: '1px solid var(--color-border-card)' }}>
                  {TIMEZONES.map(tz => (<option key={tz} value={tz}>{tz}</option>))}
                </select>
              </div>
              <div>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input type="checkbox" checked={editEnabled} onChange={e => setEditEnabled(e.target.checked)} />
                  Enabled
                </label>
              </div>
              {editError && <p style={{ color: 'var(--color-error)', fontSize: 'var(--font-size-small)', margin: 0 }}>{editError}</p>}
              <div style={{ display: 'flex', gap: 8 }}>
                <Button variant="primary" onClick={submitEdit} disabled={editSubmitting}>Save (next run recalculated)</Button>
                <Button variant="outline" onClick={() => setEditSchedule(null)}>Cancel</Button>
              </div>
            </div>
          </Card>
        )}

        {loading ? (
          <p className="text-muted">Loading schedules…</p>
        ) : items.length === 0 ? (
          <p className="text-muted">No scheduled runs yet. Create a schedule to run a collection on a cadence.</p>
        ) : (
          <div className="report-section__content">
            <table className="table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Type</th>
                  <th>Cadence</th>
                  <th>Next run</th>
                  <th>Last run status</th>
                  <th>Enabled</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {items.map(s => (
                  <tr key={s.id}>
                    <td className="text-tiny">{s.name || s.id}</td>
                    <td className="text-tiny">{s.run_type ?? '—'}</td>
                    <td className="text-tiny">{formatCadence(s)}</td>
                    <td className="text-tiny">{formatDateTimeUTC(s.next_run_at)}</td>
                    <td className="text-tiny">{formatLastRunStatus(s)}</td>
                    <td className="text-tiny">
                      <button
                        type="button"
                        className="link"
                        disabled={actionId === s.id || s.status === 'cancelled' || s.status === 'completed'}
                        onClick={() => toggleEnabled(s)}
                        title={s.enabled ? 'Pause' : 'Resume'}
                      >
                        {s.enabled ? 'On' : 'Off'}
                      </button>
                    </td>
                    <td className="text-tiny">
                      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                        <button type="button" className="link" onClick={() => openEdit(s)}>Edit</button>
                        {s.status !== 'paused' && s.status !== 'cancelled' && s.status !== 'completed' && (
                          <button type="button" className="link" disabled={actionId === s.id} onClick={() => runAction(s.id, 'pause')}>Pause</button>
                        )}
                        {s.status === 'paused' && (
                          <button type="button" className="link" disabled={actionId === s.id} onClick={() => runAction(s.id, 'resume')}>Resume</button>
                        )}
                        <button
                          type="button"
                          className="link"
                          disabled={deleteId === s.id}
                          onClick={() => deleteSchedule(s.id)}
                          style={{ color: 'var(--color-error)' }}
                        >
                          {deleteId === s.id ? 'Deleting…' : 'Delete'}
                        </button>
                        {s.last_report_id && (
                          <button type="button" className="link" onClick={() => navigate(`/reports?selected=${encodeURIComponent(s.last_report_id!)}`)}>Report</button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
};
