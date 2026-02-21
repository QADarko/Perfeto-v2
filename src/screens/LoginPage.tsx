import React, { useEffect, useState } from 'react';
import { Link, useNavigate, useLocation, useSearchParams } from 'react-router-dom';
import { Button } from '../components/ui/Button';
import { AppLogo } from '../components/layout/AppLogo';
import { API_BASE_URL, useAuth } from '../context/AuthContext';

export const LoginPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [setupComplete, setSetupComplete] = useState<boolean | null>(null);
  const [setupEmail, setSetupEmail] = useState('');
  const [setupPassword, setSetupPassword] = useState('');
  const [setupLoading, setSetupLoading] = useState(false);
  const [setupDone, setSetupDone] = useState(false);
  const { login, authError, setAuthError, clearError, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const sessionExpired = searchParams.get('session_expired') === '1';
  const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;

  useEffect(() => {
    if (isAuthenticated) {
      navigate(from && from !== '/login' ? from : '/dashboard', { replace: true });
    }
  }, [isAuthenticated, navigate, from]);

  useEffect(() => {
    if (sessionExpired) setSearchParams({}, { replace: true });
  }, [sessionExpired, setSearchParams]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/api/setup/status`, { credentials: 'include' });
        if (cancelled) return;
        const data = await res.json().catch(() => ({}));
        setSetupComplete(Boolean(data?.setup_complete));
      } catch {
        if (!cancelled) setSetupComplete(true);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  if (isAuthenticated) return null;

  async function doLogin() {
    clearError();
    setLoading(true);
    const timeoutMs = 20000;
    const timeoutMsg = (import.meta as any).env?.DEV
      ? 'Request timed out. Is the backend running? Run: npm run dev:backend'
      : 'Request timed out. Please try again.';
    const timeoutPromise = new Promise<never>((_, reject) =>
      setTimeout(() => reject(new Error(timeoutMsg)), timeoutMs)
    );
    try {
      await Promise.race([login(email, password), timeoutPromise]);
      // Don't navigate here: login() set the token; let useEffect (isAuthenticated) redirect
      // so ProtectedRoute sees the new auth state and doesn't send us back to /login.
    } catch (err) {
      if (err instanceof Error) setAuthError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    e.stopPropagation();
    doLogin();
  }

  const handleSetupSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError(null);
    setSetupLoading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/api/setup/create-admin`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: setupEmail.trim(), password: setupPassword }),
        credentials: 'include',
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setAuthError(typeof data?.detail === 'string' ? data.detail : 'Setup failed');
        return;
      }
      setSetupDone(true);
      setSetupComplete(true);
      setEmail(setupEmail.trim());
      setAuthError(null);
    } catch (err) {
      setAuthError(err instanceof Error ? err.message : 'Setup failed');
    } finally {
      setSetupLoading(false);
    }
  };

  const showSetup = setupComplete === false;

  return (
    <div className="login-page">
      <div className="login-card">
        <AppLogo variant="auth" />
        {showSetup ? (
          <>
            <h2 className="section-title" style={{ marginTop: 0 }}>
              First-time setup
            </h2>
            <p style={{ marginTop: 4, fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
              Create the first admin account. No default credentials in production.
            </p>
            {setupDone && (
              <p style={{ marginTop: 12, fontSize: 'var(--font-size-small)', color: 'var(--color-success)' }}>
                Admin created. Sign in below.
              </p>
            )}
            {!setupDone && (
              <form style={{ marginTop: 20, display: 'flex', flexDirection: 'column', gap: 12 }} onSubmit={handleSetupSubmit}>
                {authError && (
                  <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-error)', margin: 0 }}>{authError}</p>
                )}
                <label className="field">
                  <span className="field-label">Admin email</span>
                  <input
                    className="field-input"
                    type="email"
                    value={setupEmail}
                    onChange={e => setSetupEmail(e.target.value)}
                    required
                    autoComplete="email"
                  />
                </label>
                <label className="field">
                  <span className="field-label">Password</span>
                  <input
                    className="field-input"
                    type="password"
                    value={setupPassword}
                    onChange={e => setSetupPassword(e.target.value)}
                    required
                    minLength={8}
                    autoComplete="new-password"
                  />
                </label>
                <p style={{ margin: 0, fontSize: 'var(--font-size-tiny)', color: 'var(--color-text-muted)' }}>
                  Use at least 8 characters with letters and numbers.
                </p>
                <Button type="submit" disabled={setupLoading}>{setupLoading ? 'Creating…' : 'Create admin'}</Button>
              </form>
            )}
            {setupDone && (
              <form
                style={{ marginTop: 20, display: 'flex', flexDirection: 'column', gap: 12 }}
                onSubmit={e => { e.preventDefault(); handleSubmit(e); }}
              >
                {authError && (
                  <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-error)', margin: 0 }}>{authError}</p>
                )}
                <label className="field">
                  <span className="field-label">Email</span>
                  <input
                    className="field-input"
                    type="email"
                    value={email}
                    onChange={e => setEmail(e.target.value)}
                    required
                    autoComplete="email"
                  />
                </label>
                <label className="field">
                  <span className="field-label">Password</span>
                  <input
                    className="field-input"
                    type="password"
                    value={password}
                    onChange={e => setPassword(e.target.value)}
                    required
                    autoComplete="current-password"
                  />
                </label>
                <Button type="submit" disabled={loading}>{loading ? 'Signing in…' : 'Sign in'}</Button>
              </form>
            )}
          </>
        ) : setupComplete === null ? (
          <p className="text-muted">Loading…</p>
        ) : (
          <>
            <h2 className="section-title" style={{ marginTop: 0 }}>
              Sign in to Perfeto
            </h2>
            <p style={{ marginTop: 4, fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
              API Runtime Intelligence Platform
            </p>
            {sessionExpired && (
          <p
            style={{
              marginTop: 12,
              padding: '8px 12px',
              borderRadius: 8,
              background: 'rgba(251, 191, 36, 0.15)',
              border: '1px solid var(--color-warning)',
              color: 'var(--color-warning)',
              fontSize: 'var(--font-size-small)',
            }}
          >
            Your session expired. Please sign in again.
          </p>
        )}

        <form
          style={{ marginTop: 20, display: 'flex', flexDirection: 'column', gap: 12 }}
          method="post"
          action="#"
          onSubmit={e => {
            e.preventDefault();
            e.stopPropagation();
            handleSubmit(e);
          }}
          aria-label="Sign in form"
        >
          {authError && (
            <p style={{ fontSize: 'var(--font-size-small)', color: 'var(--color-error)', margin: 0 }}>
              {authError}
            </p>
          )}
          <label className="field">
            <span className="field-label">Email</span>
            <input
              className="field-input"
              type="email"
              value={email}
              onChange={e => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </label>
          <label className="field">
            <span className="field-label">Password</span>
            <input
              className="field-input"
              type="password"
              value={password}
              onChange={e => setPassword(e.target.value)}
              required
              autoComplete="current-password"
            />
          </label>
          <Button type="submit" size="large" disabled={loading} onClick={doLogin}>
            {loading ? 'Signing in…' : 'Sign in'}
          </Button>
        </form>
            <p style={{ marginTop: 16, fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
              No account? <Link to="/register" className="link">Register</Link>
            </p>
            {(import.meta as any).env?.DEV && (
              <p style={{ marginTop: 12, fontSize: 'var(--font-size-tiny)', color: 'var(--color-text-muted)', opacity: 0.85 }}>
                Dev only: <code style={{ fontSize: 'inherit' }}>admin@perfeto.local</code> / <code style={{ fontSize: 'inherit' }}>Admin123!</code>
              </p>
            )}
          </>
        )}
      </div>
    </div>
  );
};
