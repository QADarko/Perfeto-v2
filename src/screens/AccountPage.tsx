import React, { useState, useEffect } from 'react';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useTheme } from '../theme/ThemeProvider';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { useWorkspace } from '../context/WorkspaceContext';
import { useToast } from '../context/ToastContext';

const SUBSCRIPTION_STORAGE_KEY = 'perfeto_subscription';

export type PlanId = 'free' | 'pro' | 'team' | 'enterprise';

interface SubscriptionState {
  planId: PlanId;
  planName: string;
  autoRenewal: boolean;
  nextBillingDate: string | null;
  billingInterval: 'monthly' | 'yearly';
}

const DEFAULT_SUBSCRIPTION: SubscriptionState = {
  planId: 'free',
  planName: 'Free',
  autoRenewal: false,
  nextBillingDate: null,
  billingInterval: 'monthly',
};

type JiraIntegrationForm = {
  enabled: boolean;
  base_url: string;
  email: string;
  api_token: string;
  project_key: string;
  issue_type: string;
  on_success: boolean;
  on_failure: boolean;
  labels: string;
  api_path: string;
};

type TestRailIntegrationForm = {
  enabled: boolean;
  base_url: string;
  user: string;
  api_key: string;
  project_id: string;
  suite_id: string;
  include_all: boolean;
  on_success: boolean;
  on_failure: boolean;
  run_name_template: string;
};

type IntegrationFormState = {
  jira: JiraIntegrationForm;
  testrail: TestRailIntegrationForm;
};

const DEFAULT_INTEGRATIONS: IntegrationFormState = {
  jira: {
    enabled: false,
    base_url: '',
    email: '',
    api_token: '',
    project_key: '',
    issue_type: 'Bug',
    on_success: false,
    on_failure: true,
    labels: '',
    api_path: '/rest/api/2/issue',
  },
  testrail: {
    enabled: false,
    base_url: '',
    user: '',
    api_key: '',
    project_id: '',
    suite_id: '',
    include_all: true,
    on_success: false,
    on_failure: true,
    run_name_template: 'Perfeto {run_type} {status} {started_at}',
  },
};

function loadSubscription(): SubscriptionState {
  try {
    const raw = localStorage.getItem(SUBSCRIPTION_STORAGE_KEY);
    if (!raw) return DEFAULT_SUBSCRIPTION;
    const parsed = JSON.parse(raw) as Partial<SubscriptionState>;
    return {
      planId: parsed.planId ?? 'free',
      planName: parsed.planName ?? 'Free',
      autoRenewal: parsed.autoRenewal ?? false,
      nextBillingDate: parsed.nextBillingDate ?? null,
      billingInterval: parsed.billingInterval ?? 'monthly',
    };
  } catch {
    return DEFAULT_SUBSCRIPTION;
  }
}

function saveSubscription(s: SubscriptionState) {
  try {
    localStorage.setItem(SUBSCRIPTION_STORAGE_KEY, JSON.stringify(s));
  } catch (_) {}
}

const PLAN_OPTIONS: { id: PlanId; name: string }[] = [
  { id: 'free', name: 'Free' },
  { id: 'pro', name: 'Pro' },
  { id: 'team', name: 'Team' },
  { id: 'enterprise', name: 'Enterprise' },
];

type MeResponse = {
  email: string;
  first_name?: string | null;
  last_name?: string | null;
  gender?: string | null;
  phone?: string | null;
  avatar_url?: string | null;
};

export const AccountPage: React.FC = () => {
  const authFetch = useAuthenticatedFetch();
  const { theme, setTheme } = useTheme();
  const { currentWorkspace } = useWorkspace();
  const { addToast } = useToast();
  const [profile, setProfile] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [avatarDraft, setAvatarDraft] = useState('');
  const [avatarSaving, setAvatarSaving] = useState(false);
  const [sub, setSub] = useState<SubscriptionState>(loadSubscription);
  const [integrations, setIntegrations] = useState<IntegrationFormState>(DEFAULT_INTEGRATIONS);
  const [integrationsLoading, setIntegrationsLoading] = useState(true);
  const [integrationsSaving, setIntegrationsSaving] = useState(false);
  const workspaceId = currentWorkspace?.id ?? 'default';

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await authFetch(`${API_BASE_URL}/api/me`);
        if (!res.ok || cancelled) return;
        const data = (await res.json().catch(() => ({}))) as MeResponse;
        if (cancelled) return;
        if (data && typeof data.email === 'string') {
          setProfile(data);
          setAvatarDraft(data.avatar_url ?? '');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [authFetch]);

  useEffect(() => {
    let cancelled = false;
    setIntegrationsLoading(true);
    (async () => {
      try {
        const res = await authFetch(`${API_BASE_URL}/api/integrations?workspace_id=${encodeURIComponent(workspaceId)}`);
        if (!res.ok || cancelled) return;
        const data = await res.json().catch(() => ({}));
        if (cancelled) return;
        setIntegrations({
          jira: {
            enabled: Boolean(data?.jira?.enabled),
            base_url: data?.jira?.base_url ?? '',
            email: data?.jira?.email ?? '',
            api_token: data?.jira?.api_token ?? '',
            project_key: data?.jira?.project_key ?? '',
            issue_type: data?.jira?.issue_type ?? 'Bug',
            on_success: Boolean(data?.jira?.on_success),
            on_failure: data?.jira?.on_failure !== false,
            labels: Array.isArray(data?.jira?.labels) ? data.jira.labels.join(', ') : (data?.jira?.labels ?? ''),
            api_path: data?.jira?.api_path ?? '/rest/api/2/issue',
          },
          testrail: {
            enabled: Boolean(data?.testrail?.enabled),
            base_url: data?.testrail?.base_url ?? '',
            user: data?.testrail?.user ?? '',
            api_key: data?.testrail?.api_key ?? '',
            project_id: data?.testrail?.project_id?.toString?.() ?? '',
            suite_id: data?.testrail?.suite_id?.toString?.() ?? '',
            include_all: data?.testrail?.include_all !== false,
            on_success: Boolean(data?.testrail?.on_success),
            on_failure: data?.testrail?.on_failure !== false,
            run_name_template: data?.testrail?.run_name_template ?? 'Perfeto {run_type} {status} {started_at}',
          },
        });
      } finally {
        if (!cancelled) setIntegrationsLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [authFetch, workspaceId]);

  const setSubscription = (updater: (prev: SubscriptionState) => SubscriptionState) => {
    setSub(prev => {
      const next = updater(prev);
      saveSubscription(next);
      return next;
    });
  };

  const handleAutoRenewalChange = (value: boolean) => {
    setSubscription(prev => ({
      ...prev,
      autoRenewal: value,
      nextBillingDate: value && prev.planId !== 'free'
        ? (prev.nextBillingDate || new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10))
        : prev.nextBillingDate,
    }));
  };

  const handlePlanChange = (planId: PlanId, planName: string) => {
    setSubscription(prev => ({
      ...prev,
      planId,
      planName,
      nextBillingDate: planId === 'free' ? null : (prev.nextBillingDate || new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10)),
    }));
  };

  const handleBillingIntervalChange = (billingInterval: 'monthly' | 'yearly') => {
    setSubscription(prev => ({ ...prev, billingInterval }));
  };

  const saveIntegrations = async () => {
    setIntegrationsSaving(true);
    try {
      const payload = {
        jira: {
          enabled: integrations.jira.enabled,
          base_url: integrations.jira.base_url.trim() || null,
          email: integrations.jira.email.trim() || null,
          api_token: integrations.jira.api_token.trim() || null,
          project_key: integrations.jira.project_key.trim() || null,
          issue_type: integrations.jira.issue_type.trim() || 'Bug',
          on_success: integrations.jira.on_success,
          on_failure: integrations.jira.on_failure,
          labels: integrations.jira.labels
            .split(',')
            .map(v => v.trim())
            .filter(Boolean),
          api_path: integrations.jira.api_path.trim() || '/rest/api/2/issue',
        },
        testrail: {
          enabled: integrations.testrail.enabled,
          base_url: integrations.testrail.base_url.trim() || null,
          user: integrations.testrail.user.trim() || null,
          api_key: integrations.testrail.api_key.trim() || null,
          project_id: integrations.testrail.project_id.trim() ? Number(integrations.testrail.project_id.trim()) : null,
          suite_id: integrations.testrail.suite_id.trim() ? Number(integrations.testrail.suite_id.trim()) : null,
          include_all: integrations.testrail.include_all,
          on_success: integrations.testrail.on_success,
          on_failure: integrations.testrail.on_failure,
          run_name_template: integrations.testrail.run_name_template.trim() || 'Perfeto {run_type} {status} {started_at}',
        },
      };
      const res = await authFetch(`${API_BASE_URL}/api/integrations?workspace_id=${encodeURIComponent(workspaceId)}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const errText = await res.text().catch(() => 'Failed to save');
        throw new Error(errText || 'Failed to save integrations');
      }
      addToast('Integrations saved', 'success');
    } catch (err) {
      addToast(err instanceof Error ? err.message : 'Failed to save integrations', 'error');
    } finally {
      setIntegrationsSaving(false);
    }
  };

  return (
    <div className="app-main__content">
      <section className="dashboard-welcome">
        <h1 className="page-title">Account</h1>
        <p className="text-muted">Manage your profile and subscription.</p>
      </section>

      <Card style={{ marginBottom: 24 }}>
        <h3 className="section-title" style={{ marginTop: 0 }}>Appearance</h3>
        <p className="text-muted" style={{ marginBottom: 12, fontSize: 'var(--font-size-small)' }}>
          Choose light or dark mode for the interface.
        </p>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <Button
            type="button"
            variant={theme === 'light' ? 'primary' : 'outline'}
            size="small"
            onClick={() => setTheme('light')}
          >
            Light
          </Button>
          <Button
            type="button"
            variant={theme === 'dark' ? 'primary' : 'outline'}
            size="small"
            onClick={() => setTheme('dark')}
          >
            Dark
          </Button>
        </div>
      </Card>

      <Card style={{ marginBottom: 24 }}>
        <h3 className="section-title" style={{ marginTop: 0 }}>Profile</h3>
        {loading || !profile ? (
          <p className="text-muted">Loading…</p>
        ) : (
          <div style={{ display: 'flex', gap: 18, alignItems: 'flex-start', flexWrap: 'wrap' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8 }}>
              <div
                style={{
                  width: 80,
                  height: 80,
                  borderRadius: '50%',
                  overflow: 'hidden',
                  border: '1px solid var(--color-border-card)',
                  background: 'var(--color-panel-secondary)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: '1.75rem',
                  fontWeight: 700,
                }}
              >
                {profile.avatar_url ? (
                  // eslint-disable-next-line jsx-a11y/img-redundant-alt
                  <img
                    src={profile.avatar_url}
                    alt="Profile photo"
                    style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                  />
                ) : (
                  <span>
                    {(profile.first_name || profile.email || '?')
                      .trim()
                      .charAt(0)
                      .toUpperCase()}
                  </span>
                )}
              </div>
              <label className="field" style={{ width: 220, marginTop: 4 }}>
                <span className="field-label">Photo URL</span>
                <input
                  className="field-input"
                  type="url"
                  placeholder="https://…"
                  value={avatarDraft}
                  onChange={e => setAvatarDraft(e.target.value)}
                />
              </label>
              <Button
                type="button"
                size="small"
                variant="primary"
                disabled={avatarSaving}
                onClick={async () => {
                  setAvatarSaving(true);
                  try {
                    const res = await authFetch(`${API_BASE_URL}/api/me`, {
                      method: 'PUT',
                      headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({ avatar_url: avatarDraft.trim() || null }),
                    });
                    if (!res.ok) {
                      const txt = await res.text().catch(() => 'Failed to update profile');
                      throw new Error(txt || 'Failed to update profile');
                    }
                    const updated = (await res.json().catch(() => profile)) as MeResponse;
                    setProfile(updated);
                    setAvatarDraft(updated.avatar_url ?? '');
                    addToast('Profile photo updated', 'success');
                  } catch (err) {
                    addToast(err instanceof Error ? err.message : 'Failed to update profile', 'error');
                  } finally {
                    setAvatarSaving(false);
                  }
                }}
              >
                {avatarSaving ? 'Saving…' : 'Save photo'}
              </Button>
            </div>
            <dl
              style={{
                margin: 0,
                display: 'grid',
                gridTemplateColumns: 'auto 1fr',
                gap: '8px 24px',
                alignItems: 'baseline',
                minWidth: 220,
              }}
            >
              <dt style={{ color: 'var(--color-text-muted)', fontWeight: 500 }}>First name</dt>
              <dd style={{ margin: 0 }}>{profile.first_name || '—'}</dd>
              <dt style={{ color: 'var(--color-text-muted)', fontWeight: 500 }}>Last name</dt>
              <dd style={{ margin: 0 }}>{profile.last_name || '—'}</dd>
              <dt style={{ color: 'var(--color-text-muted)', fontWeight: 500 }}>Gender</dt>
              <dd style={{ margin: 0 }}>{profile.gender || '—'}</dd>
              <dt style={{ color: 'var(--color-text-muted)', fontWeight: 500 }}>Phone</dt>
              <dd style={{ margin: 0 }}>{profile.phone || '—'}</dd>
              <dt style={{ color: 'var(--color-text-muted)', fontWeight: 500 }}>Email</dt>
              <dd style={{ margin: 0 }}>{profile.email}</dd>
            </dl>
          </div>
        )}
      </Card>

      <Card style={{ marginBottom: 24 }}>
        <h3 className="section-title" style={{ marginTop: 0 }}>Subscription</h3>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          <div>
            <label className="text-muted" style={{ display: 'block', marginBottom: 6, fontSize: 'var(--font-size-small)' }}>Plan</label>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              {PLAN_OPTIONS.map(p => (
                <Button
                  key={p.id}
                  type="button"
                  variant={sub.planId === p.id ? 'primary' : 'outline'}
                  size="small"
                  onClick={() => handlePlanChange(p.id, p.name)}
                >
                  {p.name}
                </Button>
              ))}
            </div>
          </div>

          {sub.planId !== 'free' && (
            <>
              <div>
                <label className="text-muted" style={{ display: 'block', marginBottom: 6, fontSize: 'var(--font-size-small)' }}>Billing cycle</label>
                <div style={{ display: 'flex', gap: 8 }}>
                  <Button
                    type="button"
                    variant={sub.billingInterval === 'monthly' ? 'primary' : 'outline'}
                    size="small"
                    onClick={() => handleBillingIntervalChange('monthly')}
                  >
                    Monthly
                  </Button>
                  <Button
                    type="button"
                    variant={sub.billingInterval === 'yearly' ? 'primary' : 'outline'}
                    size="small"
                    onClick={() => handleBillingIntervalChange('yearly')}
                  >
                    Yearly
                  </Button>
                </div>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                <input
                  type="checkbox"
                  id="auto-renewal"
                  checked={sub.autoRenewal}
                  onChange={e => handleAutoRenewalChange(e.target.checked)}
                />
                <label htmlFor="auto-renewal" style={{ cursor: 'pointer' }}>Auto-renew subscription</label>
              </div>

              {sub.autoRenewal && sub.nextBillingDate && (
                <p className="text-muted" style={{ margin: 0, fontSize: 'var(--font-size-small)' }}>
                  Next billing date: <strong>{sub.nextBillingDate}</strong>
                </p>
              )}
            </>
          )}

          <div style={{ marginTop: 8 }}>
            <Button type="button" variant="secondary" disabled>
              Manage billing (coming soon)
            </Button>
          </div>
        </div>
      </Card>

      <Card style={{ marginBottom: 24 }}>
        <h3 className="section-title" style={{ marginTop: 0 }}>Integrations</h3>
        <p className="text-muted" style={{ marginBottom: 16, fontSize: 'var(--font-size-small)' }}>
          Configure Jira and TestRail hooks for run success or failure in this workspace.
        </p>
        {integrationsLoading ? (
          <p className="text-muted">Loading integrations…</p>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <input
                  type="checkbox"
                  id="jira-enabled"
                  checked={integrations.jira.enabled}
                  onChange={e => setIntegrations(prev => ({
                    ...prev,
                    jira: { ...prev.jira, enabled: e.target.checked },
                  }))}
                />
                <label htmlFor="jira-enabled" style={{ cursor: 'pointer', fontWeight: 600 }}>Jira (advanced)</label>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
                <label className="field">
                  <span className="field-label">Base URL</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="https://your-domain.atlassian.net"
                    value={integrations.jira.base_url}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, base_url: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Email</span>
                  <input
                    className="field-input"
                    type="email"
                    placeholder="you@company.com"
                    value={integrations.jira.email}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, email: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">API token</span>
                  <input
                    className="field-input"
                    type="password"
                    placeholder="Jira API token"
                    value={integrations.jira.api_token}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, api_token: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Project key</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="ENG"
                    value={integrations.jira.project_key}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, project_key: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Issue type</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="Bug"
                    value={integrations.jira.issue_type}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, issue_type: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Labels (comma-separated)</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="perfeto, regression"
                    value={integrations.jira.labels}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, labels: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">API path</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="/rest/api/2/issue"
                    value={integrations.jira.api_path}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, api_path: e.target.value } }))}
                  />
                </label>
              </div>
              <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input
                    type="checkbox"
                    checked={integrations.jira.on_failure}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, on_failure: e.target.checked } }))}
                  />
                  Trigger on failure
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input
                    type="checkbox"
                    checked={integrations.jira.on_success}
                    onChange={e => setIntegrations(prev => ({ ...prev, jira: { ...prev.jira, on_success: e.target.checked } }))}
                  />
                  Trigger on success
                </label>
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <input
                  type="checkbox"
                  id="testrail-enabled"
                  checked={integrations.testrail.enabled}
                  onChange={e => setIntegrations(prev => ({
                    ...prev,
                    testrail: { ...prev.testrail, enabled: e.target.checked },
                  }))}
                />
                <label htmlFor="testrail-enabled" style={{ cursor: 'pointer', fontWeight: 600 }}>TestRail (advanced)</label>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
                <label className="field">
                  <span className="field-label">Base URL</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="https://testrail.company.com"
                    value={integrations.testrail.base_url}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, base_url: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">User</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="you@company.com"
                    value={integrations.testrail.user}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, user: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">API key</span>
                  <input
                    className="field-input"
                    type="password"
                    placeholder="TestRail API key"
                    value={integrations.testrail.api_key}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, api_key: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Project ID</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="1"
                    value={integrations.testrail.project_id}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, project_id: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Suite ID (optional)</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="3"
                    value={integrations.testrail.suite_id}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, suite_id: e.target.value } }))}
                  />
                </label>
                <label className="field">
                  <span className="field-label">Run name template</span>
                  <input
                    className="field-input"
                    type="text"
                    placeholder="Perfeto {run_type} {status} {started_at}"
                    value={integrations.testrail.run_name_template}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, run_name_template: e.target.value } }))}
                  />
                </label>
              </div>
              <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input
                    type="checkbox"
                    checked={integrations.testrail.include_all}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, include_all: e.target.checked } }))}
                  />
                  Include all cases
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input
                    type="checkbox"
                    checked={integrations.testrail.on_failure}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, on_failure: e.target.checked } }))}
                  />
                  Trigger on failure
                </label>
                <label style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <input
                    type="checkbox"
                    checked={integrations.testrail.on_success}
                    onChange={e => setIntegrations(prev => ({ ...prev, testrail: { ...prev.testrail, on_success: e.target.checked } }))}
                  />
                  Trigger on success
                </label>
              </div>
            </div>

            <div>
              <Button type="button" variant="primary" onClick={saveIntegrations} disabled={integrationsSaving}>
                {integrationsSaving ? 'Saving…' : 'Save integrations'}
              </Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
};
