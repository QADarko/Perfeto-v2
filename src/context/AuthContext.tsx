import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';

// Use 127.0.0.1 to avoid Windows localhost IPv6 hang; override with VITE_API_URL in .env
const API_BASE = (typeof import.meta !== 'undefined' && (import.meta as any).env?.VITE_API_URL) || 'http://127.0.0.1:8000';
const TOKEN_KEY = 'perfeto_token';
const AUTH_REQUEST_TIMEOUT_MS = 15000;

function formatApiError(detail: string | Array<{ msg?: string; loc?: unknown[] }> | undefined): string {
  if (!detail) return 'Request failed';
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0 && detail[0]?.msg) return detail[0].msg;
  return 'Request failed';
}

/** Fetch with timeout; throws on timeout or network error with a clear message. */
async function fetchWithTimeout(url: string, options: RequestInit, ms: number): Promise<Response> {
  const controller = new AbortController();
  const id = setTimeout(() => controller.abort(), ms);
  try {
    const res = await fetch(url, { ...options, signal: controller.signal });
    clearTimeout(id);
    return res;
  } catch (e: unknown) {
    clearTimeout(id);
    if (e instanceof Error && e.name === 'AbortError') {
      throw new Error('Server did not respond in time. Is the backend running? Start it with: npm run dev:backend');
    }
    throw new Error('Cannot reach server. Start the backend with: npm run dev:backend');
  }
}

interface AuthContextValue {
  token: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string) => Promise<void>;
  logout: () => void;
  isAuthenticated: boolean;
  authError: string | null;
  setAuthError: (msg: string | null) => void;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setTokenState] = useState<string | null>(() => localStorage.getItem(TOKEN_KEY));
  const [authError, setAuthError] = useState<string | null>(null);

  useEffect(() => {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  }, [token]);

  const login = useCallback(async (email: string, password: string) => {
    setAuthError(null);
    const form = new URLSearchParams({ username: email.trim(), password });
    let res: Response;
    try {
      res = await fetchWithTimeout(
        `${API_BASE}/api/login`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: form.toString(),
        },
        AUTH_REQUEST_TIMEOUT_MS
      );
    } catch (e) {
      const message = e instanceof Error ? e.message : 'Cannot reach server. Start the backend with: npm run dev:backend';
      setAuthError(message);
      throw new Error(message);
    }
    let data: { access_token?: string; detail?: string | Array<{ msg?: string }> } = {};
    try {
      const text = await res.text();
      if (text) data = JSON.parse(text);
    } catch {
      data = { detail: res.ok ? undefined : 'Login failed' };
    }
    if (!res.ok) {
      const message = formatApiError(data.detail);
      setAuthError(message);
      throw new Error(message);
    }
    const token = data.access_token;
    if (!token || typeof token !== 'string') {
      const msg = 'Invalid response from server (no token). Is the backend running on port 8000?';
      setAuthError(msg);
      throw new Error(msg);
    }
    setTokenState(token);
  }, []);

  const register = useCallback(async (email: string, password: string) => {
    setAuthError(null);
    let res: Response;
    try {
      res = await fetchWithTimeout(
        `${API_BASE}/api/register`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: email.trim(), password }),
        },
        AUTH_REQUEST_TIMEOUT_MS
      );
    } catch (e) {
      const message = e instanceof Error ? e.message : 'Cannot reach server. Start the backend with: npm run dev:backend';
      setAuthError(message);
      throw new Error(message);
    }
    let data: { detail?: string | Array<{ msg?: string; loc?: unknown[] }> } = {};
    try {
      const text = await res.text();
      if (text) data = JSON.parse(text);
    } catch {
      data = { detail: res.ok ? undefined : 'Registration failed' };
    }
    if (!res.ok) {
      const message = formatApiError(data.detail);
      setAuthError(message);
      throw new Error(message);
    }
    setTokenState(null);
    setAuthError(null);
  }, []);

  const logout = useCallback(() => {
    setTokenState(null);
    setAuthError(null);
  }, []);

  const clearError = useCallback(() => setAuthError(null), []);

  const value: AuthContextValue = {
    token,
    login,
    register,
    logout,
    isAuthenticated: !!token,
    authError,
    setAuthError,
    clearError,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

/** Fetch with Authorization header when token is present. */
export async function apiFetch(url: string, options: RequestInit = {}): Promise<Response> {
  const token = localStorage.getItem(TOKEN_KEY);
  const headers = new Headers(options.headers);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  return fetch(url, { ...options, headers });
}

export const API_BASE_URL = API_BASE;

/** Hook that returns a fetch function which redirects to login on 401. */
export function useAuthenticatedFetch(): (url: string, options?: RequestInit) => Promise<Response> {
  const { logout } = useAuth();
  return useCallback(async (url: string, options?: RequestInit) => {
    const res = await apiFetch(url, options ?? {});
    if (res.status === 401) {
      logout();
      window.location.href = '/login';
    }
    return res;
  }, [logout]);
}
