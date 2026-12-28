import React, { useEffect, useRef } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';
import { resolveImageSrc } from '../utils/image';
import { renderMarkdownHtml } from '../utils/markdown';
import type { ExecutionMode } from '../types/eunice';
import { TaskPanel } from './TaskPanel';

interface StarterPrompt {
  title: string;
  subtitle: string;
  prompt: string;
  mode: ExecutionMode;
}

const STARTER_PROMPTS: StarterPrompt[] = [
  {
    title: 'Explain Local Sovereignty',
    subtitle: 'How EUNICE runs private models and memory locally',
    prompt: 'Explain how EUNICE keeps chat history, embeddings, and task execution 100% local on Windows.',
    mode: 'chat',
  },
  {
    title: 'Generate Python Helper',
    subtitle: 'Clean async streaming client with markdown & code',
    prompt: 'Write a Python helper function to stream SSE chunks from a local FastAPI endpoint with clean error handling.',
    mode: 'chat',
  },
  {
    title: 'Recall Saved Memories',
    subtitle: 'Inspect long-term facts and preferred skills',
    prompt: 'Summarize my saved facts and skills from long-term memory and suggest how to organize my workspace.',
    mode: 'chat',
  },
  {
    title: 'Check Gmail or Canva MCP',
    subtitle: 'Run a guarded MCP workflow via Approval Shield',
    prompt: 'Task: check my unread emails and summarize the latest message.',
    mode: 'task',
  },
];

function formatTime(tsSec?: number | null): string {
  if (!tsSec) return '';
  const d = new Date(Number(tsSec) * 1000);
  if (Number.isNaN(d.getTime())) return '';
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

export const ChatThread: React.FC = () => {
  const { messages, setMode, sendPrompt, pushToast, liveStatusText, liveThinkingText, isStreaming } =
    useEuniceStore();
  const viewportRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    const el = viewportRef.current;
    if (el) {
      el.scrollTop = el.scrollHeight;
    }
  }, [messages, liveStatusText, liveThinkingText]);

  const handleCopyText = (text: string) => {
    if (!text || !navigator.clipboard) {
      pushToast('info', 'Clipboard unavailable.');
      return;
    }
    void navigator.clipboard.writeText(text).then(() => {
      pushToast('success', 'Copied to clipboard.');
    });
  };

  const handleThreadClick = (e: React.MouseEvent<HTMLDivElement>) => {
    const target = e.target as HTMLElement | null;
    if (!target) return;
    const copyBtn = target.closest('.btn-copy-code') as HTMLButtonElement | null;
    if (!copyBtn) return;
    const wrap = copyBtn.closest('.code-block-wrap');
    const code = wrap?.querySelector('pre code')?.textContent ?? '';
    if (code && navigator.clipboard) {
      void navigator.clipboard.writeText(code).then(() => {
        copyBtn.textContent = 'Copied';
        window.setTimeout(() => {
          copyBtn.textContent = 'Copy';
        }, 1600);
      });
    } else {
      pushToast('info', 'Clipboard unavailable.');
    }
  };

  return (
    <section
      className="chat-viewport"
      id="chat-viewport"
      aria-label="Conversation workspace"
      ref={viewportRef}
    >
      {messages.length === 0 ? (
        <div className="welcome-state" id="welcome-state">
          <div className="welcome-emblem" aria-hidden="true">
            E
          </div>
          <h1 className="welcome-title">Welcome to EUNICE</h1>
          <p className="welcome-subtitle">
            Local-first AI assistant for private chat, long-term memory, Study Vaults, offline
            voice, and approval-gated MCP tasks.
          </p>
          <div className="starter-grid" id="starter-grid">
            {STARTER_PROMPTS.map((item) => (
              <button
                key={item.title}
                type="button"
                className="starter-card"
                onClick={() => {
                  setMode(item.mode);
                  void sendPrompt(item.prompt);
                }}
              >
                <span className="starter-card-title">
                  {item.title} · {item.mode.toUpperCase()}
                </span>
                <span className="starter-card-prompt">{item.subtitle}</span>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div
          className="message-thread"
          id="messages-container"
          aria-live="polite"
          onClick={handleThreadClick}
        >
          {messages.map((msg) => {
            const isUser = msg.role === 'user';
            const imgs = Array.isArray(msg.images) ? msg.images : [];
            const msgTs = msg.timestamp ?? msg.created_at;
            const showThinkingView = !isUser && Boolean(msg.streaming) && isStreaming;

            return (
              <div key={msg.message_id} className={`message-row ${isUser ? 'user' : 'assistant'}`}>
                <div className="message-avatar" aria-hidden="true">
                  {isUser ? 'U' : 'E'}
                </div>
                <div className="message-content-wrap">
                  <div className="message-sender">
                    <span>{isUser ? 'You' : 'EUNICE'}</span>
                    {msgTs && <span className="message-time">{formatTime(msgTs)}</span>}
                  </div>

                  {imgs.length > 0 && (
                    <div className="message-images">
                      {imgs.map((imgSrc, idx) => (
                        <img
                          key={`${msg.message_id}-img-${idx}`}
                          src={resolveImageSrc(imgSrc)}
                          alt={`Attachment ${idx + 1}`}
                          className="message-image-thumb"
                          loading="lazy"
                        />
                      ))}
                    </div>
                  )}

                  {isUser ? (
                    <div className="message-bubble">{msg.content}</div>
                  ) : (
                    <div className="message-bubble">
                      {showThinkingView ? (
                        <div className="live-thinking-panel" id="live-thinking-panel">
                          <div className="live-thinking-status">
                            <span className="live-thinking-dot" aria-hidden="true" />
                            <span>{liveStatusText || 'Thinking...'}</span>
                          </div>
                          {liveThinkingText && (
                            <pre className="live-thinking-trace">{liveThinkingText}</pre>
                          )}
                          <div className="live-thinking-meta">
                            {msg.content
                              ? `Preparing answer (${msg.content.length} chars)...`
                              : 'Working locally...'}
                          </div>
                        </div>
                      ) : (
                        <div
                          className="markdown-body"
                          dangerouslySetInnerHTML={{ __html: renderMarkdownHtml(msg.content || '') }}
                        />
                      )}
                    </div>
                  )}

                  {!isUser && !showThinkingView && msg.content && (
                    <div className="message-actions">
                      <button
                        type="button"
                        className="btn-msg-action"
                        onClick={() => handleCopyText(msg.content || '')}
                      >
                        Copy
                      </button>
                    </div>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      <TaskPanel />
    </section>
  );
};
