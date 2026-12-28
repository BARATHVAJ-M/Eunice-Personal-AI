import React from 'react';
import { useEuniceStore } from '../state/useEuniceStore';
import type { ExecutionMode } from '../types/eunice';

const MODES: Array<{ id: ExecutionMode; label: string }> = [
  { id: 'auto', label: 'Auto' },
  { id: 'chat', label: 'Chat' },
  { id: 'task', label: 'Task' },
];

export const Header: React.FC = () => {
  const {
    activePage,
    setActivePage,
    toggleSidebar,
    sidebarCollapsed,
    drawerOpen,
    models,
    activeModel,
    setActiveModel,
    mode,
    setMode,
    conversations,
    activeConversationId,
    isStreaming,
    liveStatusText,
    saveChatToMemory,
    unpinChatFromMemory,
  } = useEuniceStore();

  const activeConv = conversations.find((c) => c.conversation_id === activeConversationId);
  const isSaved = Boolean(activeConv?.is_pinned);

  return (
    <header className="top-header">
      <div className="header-left">
        <button
          type="button"
          id="sidebar-toggle-btn"
          aria-controls="sidebar"
          aria-expanded={!sidebarCollapsed || drawerOpen}
          aria-label="Toggle sidebar"
          title="Toggle sidebar"
          onClick={toggleSidebar}
        >
          &#9776;
        </button>
        {sidebarCollapsed && (
          <span className="brand-mark">
            <span className="brand-emblem" aria-hidden="true">
              E
            </span>
            <span>EUNICE</span>
          </span>
        )}
        <select
          id="model-select"
          aria-label="Active model"
          value={activeModel}
          onChange={(e) => setActiveModel(e.target.value)}
        >
          {models.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
      </div>

      <div className="header-right">
        {isStreaming && activePage !== 'chat' && (
          <button
            type="button"
            id="live-bg-status-btn"
            className="btn-secondary btn-sm is-saved"
            title="Return to active chat stream"
            onClick={() => setActivePage('chat')}
          >
            {liveStatusText ? `Working: ${liveStatusText.slice(0, 32)}` : 'Working in Chat...'}
          </button>
        )}

        <div id="mode-selector" role="group" aria-label="Execution mode">
          {MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              data-mode={m.id}
              className={mode === m.id ? 'active' : undefined}
              aria-pressed={mode === m.id}
              onClick={() => setMode(m.id)}
            >
              {m.label}
            </button>
          ))}
        </div>

        {activePage === 'chat' && activeConversationId && (
          <button
            type="button"
            id="save-chat-btn"
            className={`btn-secondary btn-sm${isSaved ? ' is-saved' : ''}`}
            title={
              isSaved
                ? 'Saved in Long-Term Memory (click to update snapshot)'
                : 'Save this conversation into Long-Term Memory'
            }
            onClick={() => {
              if (isSaved) {
                void saveChatToMemory(activeConversationId);
              } else {
                void saveChatToMemory(activeConversationId);
              }
            }}
            onContextMenu={(e) => {
              if (isSaved) {
                e.preventDefault();
                void unpinChatFromMemory(activeConversationId);
              }
            }}
          >
            {isSaved ? 'Saved ✓' : 'Save Chat'}
          </button>
        )}
      </div>
    </header>
  );
};
