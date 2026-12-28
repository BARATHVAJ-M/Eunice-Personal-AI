import React, { useState } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';
import type { MemoryFilter } from '../types/eunice';

const TABS: Array<{ id: MemoryFilter; label: string }> = [
  { id: 'all', label: 'All' },
  { id: 'fact', label: 'Facts' },
  { id: 'skill', label: 'Skills' },
  { id: 'saved_chat', label: 'Saved Chats' },
];

export const MemoriesView: React.FC = () => {
  const {
    memories,
    memoriesLoading,
    memoryFilter,
    setMemoryFilter,
    memoryError,
    loadMemories,
    addMemory,
    deleteMemory,
    resumeSavedChat,
  } = useEuniceStore();

  const [category, setCategory] = useState<'fact' | 'skill'>('fact');
  const [text, setText] = useState<string>('');
  const [search, setSearch] = useState<string>('');
  const [saving, setSaving] = useState<boolean>(false);

  const countByFilter = (id: MemoryFilter) =>
    id === 'all' ? memories.length : memories.filter((m) => m.category === id).length;

  const q = search.trim().toLowerCase();
  const visible = memories
    .filter((m) => memoryFilter === 'all' || m.category === memoryFilter)
    .filter((m) => !q || String(m.content || '').toLowerCase().includes(q));

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const ok = await addMemory(text, category);
      if (ok) setText('');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="workspace-view" id="memories-view" aria-label="Saved Memories">
      <div className="workspace-view-inner">
        <div className="view-header">
          <div>
            <h1 className="view-title">Long-Term Memories</h1>
            <p className="view-subtitle">
              Facts, reusable skills, and pinned conversations EUNICE recalls locally.
            </p>
          </div>
          <div className="view-actions">
            <button
              type="button"
              className="btn-secondary btn-sm"
              disabled={memoriesLoading}
              onClick={() => void loadMemories()}
            >
              {memoriesLoading ? 'Loading...' : 'Refresh'}
            </button>
          </div>
        </div>

        <form className="flat-card" id="memory-form" onSubmit={(e) => void handleAdd(e)}>
          <div className="inline-form-row">
            <select
              id="memory-category-select"
              className="input-field"
              style={{ maxWidth: 140, flex: '0 0 auto' }}
              value={category}
              onChange={(e) => setCategory(e.target.value as 'fact' | 'skill')}
              aria-label="Memory type"
            >
              <option value="fact">Fact</option>
              <option value="skill">Skill</option>
            </select>
            <input
              type="text"
              id="memory-content-input"
              className="input-field"
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Add a fact (e.g. 'My name is...') or preferred workflow..."
              aria-label="Memory content"
            />
            <button
              type="submit"
              id="memory-save-btn"
              className="btn-primary"
              disabled={saving || !text.trim()}
            >
              {saving ? 'Saving...' : 'Save Memory'}
            </button>
          </div>
          {memoryError && (
            <p className="form-error" role="alert">
              {memoryError}
            </p>
          )}
        </form>

        <div className="inline-form-row">
          <div className="filter-tabs" role="tablist" aria-label="Filter memories">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={memoryFilter === t.id}
                className={`filter-tab${memoryFilter === t.id ? ' active' : ''}`}
                onClick={() => setMemoryFilter(t.id)}
              >
                <span>{t.label}</span>
                <span>({countByFilter(t.id)})</span>
              </button>
            ))}
          </div>
          <input
            type="search"
            className="input-field"
            style={{ maxWidth: 240, marginLeft: 'auto' }}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter saved items..."
            aria-label="Search saved memories"
          />
        </div>

        <div className="list-stack" id="memory-list">
          {visible.length === 0 ? (
            <div className="empty-state">
              <p>
                {memories.length === 0
                  ? 'No long-term memories yet. Save a fact above or save any conversation from the sidebar.'
                  : 'No memories match the selected tab or search.'}
              </p>
              {search && (
                <button
                  type="button"
                  className="btn-secondary btn-sm"
                  onClick={() => setSearch('')}
                >
                  Clear Search
                </button>
              )}
            </div>
          ) : (
            visible.map((mem) => {
              const cat = (mem.category || 'fact').toLowerCase();
              const convId =
                cat === 'saved_chat'
                  ? String(mem.metadata?.conversation_id || mem.doc_id.replace(/^chat-/, ''))
                  : '';
              const badgeClass =
                cat === 'skill'
                  ? 'badge-skill'
                  : cat === 'saved_chat'
                    ? 'badge-saved-chat'
                    : 'badge-fact';

              return (
                <article key={mem.doc_id} className="flat-card">
                  <div className="flat-card-head">
                    <span className={`status-pill ${badgeClass}`}>{cat.replace('_', ' ')}</span>
                    <div className="flat-card-actions">
                      {convId && (
                        <button
                          type="button"
                          className="btn-secondary btn-sm"
                          onClick={() => void resumeSavedChat(convId)}
                        >
                          Open Chat
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn-danger-ghost btn-sm"
                        onClick={() => void deleteMemory(mem.doc_id)}
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                  <div style={{ fontSize: 'var(--text-sm)', whiteSpace: 'pre-wrap' }}>
                    {mem.content}
                  </div>
                </article>
              );
            })
          )}
        </div>
      </div>
    </section>
  );
};
