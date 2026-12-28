import React, { useEffect, useState } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';

function titleCase(text: string): string {
  return String(text || '')
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .trim();
}

export const ApprovalModal: React.FC = () => {
  const { pendingApproval, resolveApproval } = useEuniceStore();
  const [reason, setReason] = useState<string>('');
  const [grantLease, setGrantLease] = useState<boolean>(false);

  useEffect(() => {
    setReason('');
    setGrantLease(false);
  }, [pendingApproval?.request_id]);

  if (!pendingApproval) return null;

  const risk = String(pendingApproval.risk_level || pendingApproval.risk_tier || 'ELEVATED').toUpperCase();
  const isCritical = risk === 'CRITICAL';
  const reqId = String(pendingApproval.request_id || '');
  const isSchedulePreview = reqId.startsWith('sched-preview-');
  const allowLease = !isCritical && !isSchedulePreview;

  const cmd = pendingApproval.command_details;
  const actions =
    Array.isArray(cmd?.protected_actions) && cmd.protected_actions.length > 0
      ? cmd.protected_actions
      : pendingApproval.actions && pendingApproval.actions.length > 0
        ? pendingApproval.actions
        : [
            {
              tool_name: cmd?.tool_name || pendingApproval.tool_name,
              action: cmd?.action || pendingApproval.action,
              parameters: cmd?.parameters || pendingApproval.parameters,
            },
          ];

  return (
    <div
      className="modal-overlay"
      id="approval-modal"
      role="dialog"
      aria-modal="true"
      aria-labelledby="approval-modal-title"
    >
      <div className={`modal-card approval-card${isCritical ? ' critical' : ''}`} id="approval-card">
        <div className="approval-header">
          <h2 id="approval-modal-title">Human Confirmation Required</h2>
          <span
            id="approval-risk-badge"
            className={`risk-badge ${isCritical ? 'risk-critical' : 'risk-elevated'}`}
          >
            {risk}
          </span>
        </div>

        <div id="approval-details">
          <p className="approval-summary">
            {pendingApproval.action_summary ||
              pendingApproval.summary ||
              pendingApproval.step_title ||
              'This step modifies system state or contacts an external service.'}
          </p>
          {actions.map((act, idx) => {
            const params = act.parameters ?? {};
            const keys = Object.keys(params).filter(
              (k) => params[k] !== undefined && params[k] !== null && params[k] !== '',
            );
            return (
              <div key={idx} className="approval-preview-card">
                {(act.tool_name || act.action) && (
                  <div className="approval-action-pill">
                    {titleCase(act.tool_name || '')}
                    {act.action ? ` · ${titleCase(act.action)}` : ''}
                  </div>
                )}
                {keys.map((k) => {
                  const val = params[k];
                  const valStr = typeof val === 'object' ? JSON.stringify(val, null, 2) : String(val);
                  return (
                    <div key={k} className="approval-field-row">
                      <span className="approval-field-label">{titleCase(k)}</span>
                      <span className="approval-field-value">{valStr}</span>
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>

        <input
          type="text"
          id="approval-reason-input"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          placeholder="Optional reason or note (used when denying)..."
          autoComplete="off"
          aria-label="Approval or denial reason"
        />

        {allowLease && (
          <label className="approval-lease-option" id="approval-lease-wrap">
            <input
              type="checkbox"
              id="approval-lease-checkbox"
              checked={grantLease}
              onChange={(e) => setGrantLease(e.target.checked)}
            />
            <span>Auto-approve similar elevated actions for this task (up to 5m)</span>
          </label>
        )}

        <div className="approval-actions">
          <button
            type="button"
            id="btn-deny"
            onClick={() => void resolveApproval(false, reason, false)}
          >
            Deny
          </button>
          <button
            type="button"
            id="btn-approve"
            onClick={() => void resolveApproval(true, '', grantLease)}
          >
            Approve &amp; Execute
          </button>
        </div>
      </div>
    </div>
  );
};
