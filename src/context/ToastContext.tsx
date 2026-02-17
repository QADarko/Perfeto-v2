import React, { createContext, useCallback, useContext, useState } from 'react';

export type ToastMessage = { id: number; text: string; type: 'info' | 'success' | 'error' };

interface ToastContextValue {
  toasts: ToastMessage[];
  addToast: (text: string, type?: 'info' | 'success' | 'error') => void;
  removeToast: (id: number) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

let nextId = 0;
const TOAST_TTL_MS = 5000;

export const ToastProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);

  const removeToast = useCallback((id: number) => {
    setToasts(prev => prev.filter(t => t.id !== id));
  }, []);

  const addToast = useCallback((text: string, type: 'info' | 'success' | 'error' = 'info') => {
    const id = ++nextId;
    setToasts(prev => [...prev, { id, text, type }]);
    setTimeout(() => removeToast(id), TOAST_TTL_MS);
  }, [removeToast]);

  return (
    <ToastContext.Provider value={{ toasts, addToast, removeToast }}>
      {children}
      <div className="toast-container" aria-live="polite">
        {toasts.map(t => (
          <div
            key={t.id}
            className={`toast toast--${t.type}`}
            role="status"
          >
            <span>{t.text}</span>
            <button
              type="button"
              className="toast__dismiss"
              aria-label="Dismiss"
              onClick={() => removeToast(t.id)}
            >
              ×
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
};

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used within ToastProvider');
  return ctx;
}
