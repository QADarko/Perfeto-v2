import React, { useState, useEffect } from 'react';
import { API_BASE_URL, useAuthenticatedFetch } from '../context/AuthContext';
import { useTheme } from '../theme/ThemeProvider';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';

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

export const AccountPage: React.FC = () => {
  const authFetch = useAuthenticatedFetch();
  const { theme, setTheme } = useTheme();
  const [email, setEmail] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [sub, setSub] = useState<SubscriptionState>(loadSubscription);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await authFetch(`${API_BASE_URL}/api/me`);
        if (!res.ok || cancelled) return;
        const data = await res.json().catch(() => ({}));
        if (typeof data.email === 'string') setEmail(data.email);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [authFetch]);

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
        {loading ? (
          <p className="text-muted">Loading…</p>
        ) : (
          <dl style={{ margin: 0, display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '8px 24px', alignItems: 'baseline' }}>
            <dt style={{ color: 'var(--color-text-muted)', fontWeight: 500 }}>Email</dt>
            <dd style={{ margin: 0 }}>{email ?? '—'}</dd>
          </dl>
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
    </div>
  );
};
