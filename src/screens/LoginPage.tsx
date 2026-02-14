import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button } from '../components/ui/Button';
import { useAuth } from '../context/AuthContext';

export const LoginPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const { login, authError, setAuthError, clearError, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (isAuthenticated) navigate('/dashboard', { replace: true });
  }, [isAuthenticated, navigate]);

  if (isAuthenticated) return null;

  async function doLogin() {
    clearError();
    setLoading(true);
    const timeoutMs = 20000;
    const timeoutPromise = new Promise<never>((_, reject) =>
      setTimeout(() => reject(new Error('Request timed out. Is the backend running? Run: npm run dev:backend')), timeoutMs)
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

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="app-logo" style={{ marginBottom: 16 }}>
          <span className="app-logo--fallback">Perfeto</span>
        </div>
        <h2 className="section-title" style={{ marginTop: 0 }}>
          Sign in to Perfeto
        </h2>
        <p style={{ marginTop: 4, fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
          4-in-1 API · Load · Security · Performance Testing
        </p>

        <form
          style={{ marginTop: 20, display: 'flex', flexDirection: 'column', gap: 12 }}
          method="post"
          action="#"
          onSubmit={e => {
            e.preventDefault();
            e.stopPropagation();
            handleSubmit(e);
          }}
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
          <Button type="button" disabled={loading} onClick={doLogin}>
            {loading ? 'Signing in…' : 'Continue'}
          </Button>
        </form>
        <p style={{ marginTop: 16, fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
          No account? <Link to="/register" style={{ color: 'var(--color-accent-primary)' }}>Register</Link>
        </p>
        <p style={{ marginTop: 12, fontSize: 'var(--font-size-tiny)', color: 'var(--color-text-muted)', opacity: 0.85 }}>
          Default admin: <code style={{ fontSize: 'inherit' }}>admin@perfeto.local</code> / <code style={{ fontSize: 'inherit' }}>Admin123!</code>
        </p>
      </div>
    </div>
  );
};
