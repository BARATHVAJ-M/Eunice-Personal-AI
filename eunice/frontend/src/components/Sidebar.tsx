import React, { useEffect, useRef, useState } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';

export const Sidebar: React.FC = () => {
  const {
    activePage,
    setActivePage,
    conversations,
    activeConversationId,
    selectConversation,
    renameConversation,
    deleteConversation,
    saveChatToMemory,
    unpinChatFromMemory,
    newChat,
    mcpServers,
    health,
    tasks,
    setDrawerOpen,
  } = useEuniceStore();

  const [openMenuConvId, setOpenMenuConvId] = useState<string | null>(null);
  const [confirmDeleteConvId, setConfirmDeleteConvId] = useState<string | null>(null);
  const [renamingConvId, setRenamingConvId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState<string>('');
  const cancelRenameRef = useRef<boolean>(false);
  const historyNavRef = useRef<HTMLElement | null>(null);

  const activeTaskCount = tasks.filter((t) =>
    ['PLANNING', 'IN_PROGRESS', 'AWAITING_APPROVAL'].includes(t.status),
  ).length;

  const connectedMcpCount = mcpServers.filter((s) => s.connected && s.token_valid !== false).length;
  const totalMcpCount = mcpServers.length;

  const statusText = health?.ollama_online
    ? `Ollama · ${health.default_model}`
    : health
      ? 'Ollama Offline'
      : 'Connecting...';

  useEffect(() => {
    if (!openMenuConvId) return;
    const handleOutside = (e: MouseEvent) => {
      if (historyNavRef.current && !historyNavRef.current.contains(e.target as Node)) {
        setOpenMenuConvId(null);
        setConfirmDeleteConvId(null);
      }
    };
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setOpenMenuConvId(null);
        setConfirmDeleteConvId(null);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleKey);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleKey);
    };
  }, [openMenuConvId]);

  const commitRename = (convId: string, originalTitle: string) => {
    if (cancelRenameRef.current) {
      cancelRenameRef.current = false;
      setRenamingConvId(null);
      return;
    }
    const clean = renameValue.trim();
    setRenamingConvId(null);
    if (!clean || clean === originalTitle.trim()) return;
    void renameConversation(convId, clean);
  };

  return (
    <>
      <div
        className="sidebar-backdrop"
        id="sidebar-backdrop"
        aria-hidden="true"
        onClick={() => setDrawerOpen(false)}
      />

      <aside className="sidebar" id="sidebar" aria-label="Workspace sidebar">
        <div className="sidebar-top">
          <div className="sidebar-brand">
            <span className="sidebar-brand-title">
              <span className="brand-mark-icon" aria-hidden="true">
                E
              </span>
              <span>EUNICE</span>
            </span>
            <span className="sidebar-brand-badge">Local</span>
          </div>

          <button
            type="button"
            id="new-chat-btn"
            className="btn-primary"
            onClick={() => void newChat()}
          >
            + New Chat
          </button>
        </div>

        <nav className="sidebar-groups" aria-label="Primary sections">
          <div className="sidebar-group">
            <div className="sidebar-group-label">Workspace</div>
            <button
              type="button"
              id="nav-chat-btn"
              className={`sidebar-nav-item${activePage === 'chat' ? ' active' : ''}`}
              aria-current={activePage === 'chat' ? 'page' : undefined}
              onClick={() => setActivePage('chat')}
            >
              <span>Chat</span>
            </button>
            <button
              type="button"
              id="nav-tasks-btn"
              className={`sidebar-nav-item${activePage === 'tasks' ? ' active' : ''}`}
              aria-current={activePage === 'tasks' ? 'page' : undefined}
              onClick={() => setActivePage('tasks')}
            >
              <span>Tasks &amp; Schedules</span>
              {activeTaskCount > 0 && (
                <span className="nav-pill alert" id="nav-tasks-badge">
                  {activeTaskCount}
                </span>
              )}
            </button>
          </div>

          <div className="sidebar-group">
            <div className="sidebar-group-label">Knowledge</div>
            <button
              type="button"
              id="open-memories-btn"
              className={`sidebar-nav-item${activePage === 'memories' ? ' active' : ''}`}
              aria-current={activePage === 'memories' ? 'page' : undefined}
              onClick={() => setActivePage('memories')}
            >
              <span>Memories</span>
            </button>
            <button
              type="button"
              id="open-vaults-btn"
              className={`sidebar-nav-item${activePage === 'vaults' ? ' active' : ''}`}
              aria-current={activePage === 'vaults' ? 'page' : undefined}
              onClick={() => setActivePage('vaults')}
            >
              <span>Study Vaults</span>
            </button>
          </div>

          <div className="sidebar-group">
            <div className="sidebar-group-label">Connect &amp; AI</div>
            <button
              type="button"
              id="open-mcp-btn"
              className={`sidebar-nav-item${activePage === 'integrations' ? ' active' : ''}`}
              aria-current={activePage === 'integrations' ? 'page' : undefined}
              onClick={() => setActivePage('integrations')}
            >
              <span>MCP Tools</span>
              {totalMcpCount > 0 && (
                <span
                  className={`nav-pill${connectedMcpCount > 0 ? ' online' : ''}`}
                  id="nav-mcp-badge"
                >
                  {connectedMcpCount}/{totalMcpCount}
                </span>
              )}
            </button>
            <button
              type="button"
              id="open-soul-btn"
              className={`sidebar-nav-item${activePage === 'personality' ? ' active' : ''}`}
              aria-current={activePage === 'personality' ? 'page' : undefined}
              onClick={() => setActivePage('personality')}
            >
              <span>Personality</span>
            </button>
          </div>
        </nav>

        <div className="sidebar-history-head">Conversations</div>

        <nav
          ref={historyNavRef}
          className="history-list"
          id="history-list"
          aria-label="Conversation history"
        >
          {conversations.length === 0 && (
            <div className="history-empty">No conversations yet.</div>
          )}

          {conversations.map((conv) => {
            const isActive = conv.conversation_id === activeConversationId && activePage === 'chat';
            const isPinned = Boolean(conv.is_pinned);
            const isRenaming = renamingConvId === conv.conversation_id;
            const isMenuOpen = openMenuConvId === conv.conversation_id;
            const isConfirmDelete = confirmDeleteConvId === conv.conversation_id;

            return (
              <div
                key={conv.conversation_id}
                className={`history-item-row${isActive ? ' active' : ''}`}
              >
                {isRenaming ? (
                  <input
                    type="text"
                    className="history-rename-input"
                    aria-label="Rename conversation"
                    value={renameValue}
                    autoFocus
                    onChange={(e) => setRenameValue(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        commitRename(conv.conversation_id, conv.title || '');
                      } else if (e.key === 'Escape') {
                        e.preventDefault();
                        cancelRenameRef.current = true;
                        setRenamingConvId(null);
                      }
                    }}
                    onBlur={() => commitRename(conv.conversation_id, conv.title || '')}
                  />
                ) : (
                  <button
                    type="button"
                    className="history-item"
                    title={conv.title || 'New Chat'}
                    onClick={() => {
                      setOpenMenuConvId(null);
                      setConfirmDeleteConvId(null);
                      void selectConversation(conv.conversation_id);
                    }}
                  >
                    <span className="history-item-title">{conv.title || 'New Chat'}</span>
                    {isPinned && (
                      <span className="history-pin-tag" title="Saved to Long-Term Memory">
                        Saved
                      </span>
                    )}
                  </button>
                )}

                <button
                  type="button"
                  className="history-menu-btn"
                  aria-label={`Options for ${conv.title || 'New Chat'}`}
                  aria-expanded={isMenuOpen}
                  onClick={(e) => {
                    e.stopPropagation();
                    setConfirmDeleteConvId(null);
                    setOpenMenuConvId(isMenuOpen ? null : conv.conversation_id);
                  }}
                >
                  ···
                </button>

                {isMenuOpen && (
                  <div className="history-menu-popover" role="menu">
                    <button
                      type="button"
                      role="menuitem"
                      onClick={() => {
                        setOpenMenuConvId(null);
                        setConfirmDeleteConvId(null);
                        cancelRenameRef.current = false;
                        setRenamingConvId(conv.conversation_id);
                        setRenameValue(conv.title || '');
                      }}
                    >
                      Rename
                    </button>

                    {isPinned ? (
                      <>
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            setOpenMenuConvId(null);
                            void saveChatToMemory(conv.conversation_id);
                          }}
                        >
                          Update Long Memory
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => {
                            setOpenMenuConvId(null);
                            void unpinChatFromMemory(conv.conversation_id);
                          }}
                        >
                          Remove from Memory
                        </button>
                      </>
                    ) : (
                      <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          setOpenMenuConvId(null);
                          void saveChatToMemory(conv.conversation_id);
                        }}
                      >
                        Save to Long Memory
                      </button>
                    )}

                    {isConfirmDelete ? (
                      <div className="history-confirm-row">
                        <button
                          type="button"
                          role="menuitem"
                          className="danger"
                          onClick={() => {
                            setOpenMenuConvId(null);
                            setConfirmDeleteConvId(null);
                            void deleteConversation(conv.conversation_id);
                          }}
                        >
                          Confirm
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          onClick={() => setConfirmDeleteConvId(null)}
                        >
                          Cancel
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        role="menuitem"
                        className="danger"
                        onClick={() => setConfirmDeleteConvId(conv.conversation_id)}
                      >
                        Delete
                      </button>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div id="sidebar-status">
            <span
              className={`status-dot${health?.ollama_online ? '' : ' offline'}`}
              aria-hidden="true"
            />
            <span className="sidebar-status-text">{statusText}</span>
          </div>
        </div>
      </aside>
    </>
  );
};
