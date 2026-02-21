import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';

const API_BASE = (typeof import.meta !== 'undefined' && (import.meta as any).env?.VITE_API_URL) || 'http://127.0.0.1:8000';
const TOKEN_KEY = 'perfeto_token';
const AUTH_REQUEST_TIMEOUT_MS = 30000; // 30s for login (backend may be cold-starting)
// Hybrid auth: backend sets httpOnly cookie on login. We use credentials: 'include' for all API calls.
// We still store token in localStorage as fallback so Bearer is sent when cookie is not present (e.g. cross-origin).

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
      const devHint =
        typeof (import.meta as any).env?.DEV !== 'undefined' && (import.meta as any).env?.DEV
          ? ` Backend should be at ${url.replace(/\/[^/]*$/, '')}. Run: npm run dev:backend`
          : '';
      throw new Error('Server did not respond in time.' + devHint);
    }
    const devHint =
      typeof (import.meta as any).env?.DEV !== 'undefined' && (import.meta as any).env?.DEV
        ? ` Backend should be at ${url.replace(/\/[^/]*$/, '')}. Run: npm run dev:backend`
        : '';
    throw new Error('Cannot reach server.' + devHint);
  }
}

interface AuthContextValue {
  token: string | null;
  login: (email: string, password: string) => Promise<void>;
  register: (input: RegisterInput) => Promise<void>;
  logout: () => void;
  isAuthenticated: boolean;
  authError: string | null;
  setAuthError: (msg: string | null) => void;
  clearError: () => void;
}

interface RegisterInput {
  firstName: string;
  lastName: string;
  gender?: string;
  phone?: string;
  email: string;
  password: string;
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
          credentials: 'include',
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
      const msg =
      (import.meta as any).env?.DEV
        ? 'Invalid response from server (no token). Is the backend running on port 8000?'
        : 'Invalid response from server. Please try again.';
      setAuthError(msg);
      throw new Error(msg);
    }
    setTokenState(token);
  }, []);

  const register = useCallback(async (input: RegisterInput) => {
    setAuthError(null);
    let res: Response;
    try {
      res = await fetchWithTimeout(
        `${API_BASE}/api/register`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            email: input.email.trim(),
            password: input.password,
            first_name: input.firstName.trim(),
            last_name: input.lastName.trim(),
            gender: input.gender?.trim() || undefined,
            phone: input.phone?.trim() || undefined,
          }),
          credentials: 'include',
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

  const logout = useCallback(async () => {
    setTokenState(null);
    setAuthError(null);
    try {
      await fetch(`${API_BASE}/api/logout`, { method: 'POST', credentials: 'include' });
    } catch {
      // ignore
    }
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

/** Fetch with credentials (cookies) and Bearer token fallback (localStorage). */
export async function apiFetch(url: string, options: RequestInit = {}): Promise<Response> {
  const headers = new Headers(options.headers);
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) headers.set('Authorization', `Bearer ${token}`);
  return fetch(url, { ...options, headers, credentials: 'include' });
}

export const API_BASE_URL = API_BASE;

/** Hook that returns a fetch function which redirects to login on 401 with session_expired param. */
export function useAuthenticatedFetch(): (url: string, options?: RequestInit) => Promise<Response> {
  const { logout } = useAuth();
  return useCallback(async (url: string, options?: RequestInit) => {
    const res = await apiFetch(url, options ?? {});
    if (res.status === 401) {
      logout();
      window.location.href = '/login?session_expired=1';
    }
    return res;
  }, [logout]);
}
