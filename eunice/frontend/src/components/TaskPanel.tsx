import React from 'react';
import { useEuniceStore } from '../state/useEuniceStore';
import { formatStepOutput } from '../utils/formatStepOutput';

const STEP_ICON: Record<string, string> = {
  PENDING: '•',
  RUNNING: '⟳',
  AWAITING_APPROVAL: '⚠',
  COMPLETED: '✓',
  FAILED: '✕',
};

export const TaskPanel: React.FC = () => {
  const { activeTask, cancelTask } = useEuniceStore();

  if (!activeTask) return null;

  const isActive = ['PLANNING', 'IN_PROGRESS', 'AWAITING_APPROVAL'].includes(activeTask.status);
  const steps = activeTask.steps ?? [];
  const statusCss = `status-${String(activeTask.status || 'pending').toLowerCase().replace(/_/g, '-')}`;

  return (
    <section className="task-panel" id="task-panel" aria-label="Task execution progress">
      <div className="task-panel-header">
        <div style={{ minWidth: 0 }}>
          <div className="task-panel-title">Active Task</div>
          <div className="task-panel-goal">{activeTask.user_goal || activeTask.goal}</div>
        </div>
        <div className="flat-card-actions">
          <span className={`status-pill ${statusCss}`}>{activeTask.status}</span>
          {isActive && (
            <button
              type="button"
              className="btn-danger-ghost btn-sm"
              onClick={() => void cancelTask(activeTask.task_id)}
            >
              Cancel Task
            </button>
          )}
        </div>
      </div>

      {steps.length > 0 && (
        <div className="task-steps-list">
          {steps.map((step, idx) => {
            const st = step.status || 'PENDING';
            const risk = step.risk_level || step.risk_tier;
            const formattedOutput = formatStepOutput(step.output);
            return (
              <div key={step.step_id || idx} className="task-step-item">
                <span aria-hidden="true">{STEP_ICON[st] ?? '•'}</span>
                <div className="task-step-body">
                  <div className="task-step-desc">
                    {step.description || step.title || `Step ${idx + 1}`}
                  </div>
                  {formattedOutput && <pre className="task-step-detail">{formattedOutput}</pre>}
                </div>
                {risk && (
                  <span className={`risk-badge risk-${risk.toLowerCase()}`}>{risk}</span>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
};
