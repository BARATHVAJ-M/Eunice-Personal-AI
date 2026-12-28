import React from 'react';
import { useEuniceStore } from '../state/useEuniceStore';

export const ToastRegion: React.FC = () => {
  const { toasts, dismissToast } = useEuniceStore();

  return (
    <div className="toast-region" id="toast-region" aria-live="polite" aria-atomic="false">
      {toasts.map((toast) => (
        <div
          key={toast.id}
          className={`toast toast-${toast.type}`}
          role="status"
          onClick={() => dismissToast(toast.id)}
        >
          <span>{toast.message}</span>
        </div>
      ))}
    </div>
  );
};
