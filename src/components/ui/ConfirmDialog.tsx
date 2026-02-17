import React from 'react';
import { Button } from './Button';

export interface ConfirmDialogProps {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'primary' | 'danger';
  onConfirm: () => void;
  onCancel: () => void;
}

export const ConfirmDialog: React.FC<ConfirmDialogProps> = ({
  open,
  title,
  message,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'primary',
  onConfirm,
  onCancel,
}) => {
  if (!open) return null;
  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-labelledby="confirm-dialog-title">
      <div className="modal-backdrop" onClick={onCancel} aria-hidden />
      <div className="modal-panel modal-panel--sm">
        <div className="modal-panel__header">
          <h2 id="confirm-dialog-title" className="modal-panel__title">{title}</h2>
          <button type="button" className="modal-panel__close" onClick={onCancel} aria-label="Close">×</button>
        </div>
        <div className="modal-panel__body">
          <p style={{ margin: 0 }}>{message}</p>
        </div>
        <div className="modal-panel__footer">
          <Button type="button" variant="ghost" onClick={onCancel}>{cancelLabel}</Button>
          <Button type="button" variant={variant} onClick={onConfirm}>{confirmLabel}</Button>
        </div>
      </div>
    </div>
  );
};
