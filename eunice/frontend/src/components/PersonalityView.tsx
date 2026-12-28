import React, { useEffect, useState } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';
import type { SoulDials } from '../types/eunice';

const DEFAULT_DIALS: SoulDials = {
  humor: 75,
  honesty: 95,
  bluntness: 80,
  proactivity: 70,
};

export const PersonalityView: React.FC = () => {
  const { soulSettings, soulLoading, soulSaving, soulError, saveSoulSettings } = useEuniceStore();

  const [dials, setDials] = useState<SoulDials>(DEFAULT_DIALS);
  const [name, setName] = useState<string>('');
  const [role, setRole] = useState<string>('');
  const [routine, setRoutine] = useState<string>('');
  const [projectsText, setProjectsText] = useState<string>('');
  const [answerFormat, setAnswerFormat] = useState<string>('');

  useEffect(() => {
    if (!soulSettings) return;
    setDials({
      humor: soulSettings.dials?.humor ?? DEFAULT_DIALS.humor,
      honesty: soulSettings.dials?.honesty ?? DEFAULT_DIALS.honesty,
      bluntness: soulSettings.dials?.bluntness ?? DEFAULT_DIALS.bluntness,
      proactivity: soulSettings.dials?.proactivity ?? DEFAULT_DIALS.proactivity,
    });
    setName(soulSettings.user_profile?.name ?? '');
    setRole(soulSettings.user_profile?.role ?? '');
    setRoutine(soulSettings.user_profile?.routine ?? '');
    setProjectsText((soulSettings.user_profile?.ongoing_projects ?? []).join(', '));
    setAnswerFormat(soulSettings.user_profile?.preferred_answer_format ?? '');
  }, [soulSettings]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const ongoing_projects = projectsText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    void saveSoulSettings(dials, {
      name: name.trim() || 'User',
      role: role.trim(),
      routine: routine.trim(),
      ongoing_projects,
      preferred_answer_format: answerFormat.trim(),
    });
  };

  return (
    <section className="workspace-view" id="personality-view" aria-label="Personality and Profile">
      <div className="workspace-view-inner">
        <div className="view-header">
          <div>
            <h1 className="view-title">Personality &amp; User Profile</h1>
            <p className="view-subtitle">
              Tune EUNICE&apos;s tone and personal context. Voice settings remain managed cleanly in{' '}
              <code>settings.yaml</code> / <code>.env</code>.
            </p>
          </div>
          <div className="view-actions">
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => setDials(DEFAULT_DIALS)}
            >
              Reset Dials
            </button>
          </div>
        </div>

        <form id="soul-form" className="flat-card" onSubmit={handleSubmit}>
          {soulLoading ? (
            <div className="flat-card-meta">Loading personality configuration...</div>
          ) : (
            <>
              <div className="soul-dials-grid">
                {(
                  [
                    ['humor', 'Humor'],
                    ['honesty', 'Honesty'],
                    ['bluntness', 'Bluntness'],
                    ['proactivity', 'Proactivity'],
                  ] as const
                ).map(([key, label]) => (
                  <label key={key} className="soul-dial-row">
                    <span className="soul-dial-label">
                      <span>{label}</span>
                      <span className="soul-dial-value">{dials[key]}%</span>
                    </span>
                    <input
                      type="range"
                      min={0}
                      max={100}
                      value={dials[key]}
                      onChange={(e) =>
                        setDials((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                      }
                    />
                  </label>
                ))}
              </div>

              <div className="soul-profile-grid">
                <label className="soul-field">
                  <span>Your Name</span>
                  <input
                    type="text"
                    className="input-field"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </label>
                <label className="soul-field">
                  <span>Role</span>
                  <input
                    type="text"
                    className="input-field"
                    value={role}
                    onChange={(e) => setRole(e.target.value)}
                  />
                </label>
                <label className="soul-field full-span">
                  <span>Daily Routine / Context</span>
                  <input
                    type="text"
                    className="input-field"
                    value={routine}
                    onChange={(e) => setRoutine(e.target.value)}
                  />
                </label>
                <label className="soul-field full-span">
                  <span>Ongoing Projects (comma separated)</span>
                  <input
                    type="text"
                    className="input-field"
                    value={projectsText}
                    onChange={(e) => setProjectsText(e.target.value)}
                  />
                </label>
                <label className="soul-field full-span">
                  <span>Preferred Answer Style</span>
                  <input
                    type="text"
                    className="input-field"
                    value={answerFormat}
                    onChange={(e) => setAnswerFormat(e.target.value)}
                  />
                </label>
              </div>
            </>
          )}

          {soulError && (
            <p className="form-error" role="alert">
              {soulError}
            </p>
          )}

          <div className="flat-card-actions" style={{ justifyContent: 'flex-end' }}>
            <button
              type="submit"
              id="save-soul-btn"
              className="btn-primary"
              disabled={soulLoading || soulSaving}
            >
              {soulSaving ? 'Saving...' : 'Save Settings'}
            </button>
          </div>
        </form>
      </div>
    </section>
  );
};
