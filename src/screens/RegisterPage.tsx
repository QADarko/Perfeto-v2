import React, { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Button } from '../components/ui/Button';
import { useAuth } from '../context/AuthContext';

export const RegisterPage: React.FC = () => {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const { register, authError, clearError, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  useEffect(() => {
    if (isAuthenticated) navigate('/dashboard', { replace: true });
  }, [isAuthenticated, navigate]);

  if (isAuthenticated) return null;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    clearError();
    setLoading(true);
    try {
      await register(email, password);
      navigate('/login', { replace: true });
    } catch {
      // error shown via authError
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="app-logo" style={{ marginBottom: 16 }}>
          <span className="app-logo--fallback">Perfeto</span>
        </div>
        <h2 className="section-title" style={{ marginTop: 0 }}>
          Create account
        </h2>
        <p style={{ marginTop: 4, fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
          Use a strong password (letters and numbers, at least 8 characters).
        </p>

        <form style={{ marginTop: 20, display: 'flex', flexDirection: 'column', gap: 12 }} onSubmit={handleSubmit}>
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
              minLength={8}
              autoComplete="new-password"
            />
          </label>
          <Button type="submit" disabled={loading}>
            {loading ? 'Creating account…' : 'Register'}
          </Button>
        </form>
        <p style={{ marginTop: 16, fontSize: 'var(--font-size-small)', color: 'var(--color-text-muted)' }}>
          Already have an account? <Link to="/login" style={{ color: 'var(--color-accent-primary)' }}>Sign in</Link>
        </p>
      </div>
    </div>
  );
};
