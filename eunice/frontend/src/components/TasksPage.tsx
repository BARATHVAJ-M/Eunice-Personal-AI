import React, { useState } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';
import { formatStepOutput } from '../utils/formatStepOutput';
import type { TaskFilter } from '../types/eunice';

const FILTERS: Array<{ id: TaskFilter; label: string }> = [
  { id: 'all', label: 'All' },
  { id: 'active', label: 'Active' },
  { id: 'approval', label: 'Needs Approval' },
  { id: 'completed', label: 'Completed' },
  { id: 'cancelled', label: 'Cancelled' },
];

function statusClass(status: string): string {
  return `status-${String(status || 'pending').toLowerCase().replace(/_/g, '-')}`;
}

export const TasksPage: React.FC = () => {
  const {
    tasks,
    taskFilter,
    setTaskFilter,
    schedules,
    launchQuickTaskOrSchedule,
    cancelTask,
    cancelSchedule,
    deleteSchedule,
    refreshTasksAndSchedules,
    setActivePage,
  } = useEuniceStore();

  const [goalInput, setGoalInput] = useState<string>('');
  const [scheduleTime, setScheduleTime] = useState<string>('');
  const [submitting, setSubmitting] = useState<boolean>(false);

  const filteredTasks = tasks.filter((t) => {
    if (taskFilter === 'all') return true;
    if (taskFilter === 'active') return ['PLANNING', 'IN_PROGRESS'].includes(t.status);
    if (taskFilter === 'approval') return t.status === 'AWAITING_APPROVAL';
    if (taskFilter === 'completed') return t.status === 'COMPLETED';
    if (taskFilter === 'cancelled') return ['CANCELLED', 'FAILED'].includes(t.status);
    return true;
  });

  const handleLaunch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalInput.trim()) return;
    setSubmitting(true);
    try {
      const runAtSec = scheduleTime ? Math.floor(new Date(scheduleTime).getTime() / 1000) : undefined;
      const ok = await launchQuickTaskOrSchedule(goalInput, runAtSec);
      if (ok) {
        setGoalInput('');
        setScheduleTime('');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section className="workspace-view" id="tasks-page" aria-label="Tasks and Schedules">
      <div className="workspace-view-inner">
        <div className="view-header">
          <div>
            <h1 className="view-title">Tasks &amp; Schedules</h1>
            <p className="view-subtitle">
              Launch guarded tasks, check step progress, or manage upcoming scheduled jobs.
            </p>
          </div>
          <div className="view-actions">
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => void refreshTasksAndSchedules()}
            >
              Refresh
            </button>
          </div>
        </div>

        <form className="flat-card" onSubmit={(e) => void handleLaunch(e)}>
          <div className="inline-form-row">
            <input
              type="text"
              className="input-field"
              value={goalInput}
              onChange={(e) => setGoalInput(e.target.value)}
              placeholder="Run or schedule a task (e.g. Summarize unread Gmail messages)..."
              aria-label="Task goal"
            />
            <input
              type="datetime-local"
              className="input-field"
              style={{ maxWidth: 210, flex: '0 0 auto' }}
              value={scheduleTime}
              onChange={(e) => setScheduleTime(e.target.value)}
              aria-label="Optional schedule date and time"
              title="Leave blank to run immediately"
            />
            <button
              type="submit"
              className="btn-primary"
              disabled={submitting || !goalInput.trim()}
            >
              {scheduleTime ? 'Schedule' : 'Run Task'}
            </button>
          </div>
        </form>

        <div className="filter-tabs" role="tablist" aria-label="Filter tasks">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              role="tab"
              aria-selected={taskFilter === f.id}
              className={`filter-tab${taskFilter === f.id ? ' active' : ''}`}
              onClick={() => setTaskFilter(f.id)}
            >
              {f.label}
            </button>
          ))}
        </div>

        <div className="list-stack">
          {filteredTasks.length === 0 ? (
            <div className="empty-state">
              <p>No tasks match this filter.</p>
            </div>
          ) : (
            filteredTasks.map((task) => {
              const isActive = ['PLANNING', 'IN_PROGRESS', 'AWAITING_APPROVAL'].includes(task.status);
              const steps = task.steps ?? [];
              const lastOutput =
                !task.result_summary && steps.length > 0
                  ? formatStepOutput(steps[steps.length - 1]?.output)
                  : '';

              return (
                <article key={task.task_id} className="flat-card">
                  <div className="flat-card-head">
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <h2 className="flat-card-title">{task.user_goal || task.goal || 'Task'}</h2>
                      <div className="flat-card-meta">
                        {steps.length} step(s)
                        {task.status === 'AWAITING_APPROVAL' ? ' · Waiting on Human Approval Shield' : ''}
                      </div>
                    </div>
                    <span className={`status-pill ${statusClass(task.status)}`}>{task.status}</span>
                  </div>

                  {(task.result_summary || lastOutput) && (
                    <div className="flat-card-meta" style={{ whiteSpace: 'pre-wrap' }}>
                      {task.result_summary || lastOutput}
                    </div>
                  )}

                  {isActive && (
                    <div className="flat-card-actions">
                      {task.status === 'AWAITING_APPROVAL' && (
                        <button
                          type="button"
                          className="btn-primary btn-sm"
                          onClick={() => setActivePage('chat')}
                        >
                          Open Chat View
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn-danger-ghost btn-sm"
                        onClick={() => void cancelTask(task.task_id)}
                      >
                        Stop Task
                      </button>
                    </div>
                  )}
                </article>
              );
            })
          )}
        </div>

        {schedules.length > 0 && (
          <div className="list-stack" style={{ marginTop: 'var(--space-2)' }}>
            <h2 className="flat-card-title">Scheduled Jobs</h2>
            {schedules.map((job) => (
              <article key={job.job_id} className="flat-card">
                <div className="flat-card-head">
                  <div>
                    <h3 className="flat-card-title">
                      {job.goal_text || job.title || job.goal || 'Scheduled Job'}
                    </h3>
                    {job.run_at && (
                      <div className="flat-card-meta">
                        Run at: {new Date(job.run_at * 1000).toLocaleString()}
                      </div>
                    )}
                    {job.error_text && (
                      <div className="flat-card-meta" style={{ color: 'var(--status-critical-text)' }}>
                        {job.error_text}
                      </div>
                    )}
                  </div>
                  <span className={`status-pill ${statusClass(job.status)}`}>{job.status}</span>
                </div>
                <div className="flat-card-actions">
                  {job.status === 'PENDING' && (
                    <button
                      type="button"
                      className="btn-danger-ghost btn-sm"
                      onClick={() => void cancelSchedule(job.job_id)}
                    >
                      Cancel
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    onClick={() => void deleteSchedule(job.job_id)}
                  >
                    Remove
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
};
