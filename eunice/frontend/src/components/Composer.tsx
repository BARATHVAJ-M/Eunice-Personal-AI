import React, { useEffect, useRef } from 'react';
import { useEuniceStore } from '../state/useEuniceStore';
import { downscaleImageFile } from '../utils/image';
import type { ExecutionMode } from '../types/eunice';

const MODE_HINTS: Record<ExecutionMode, string> = {
  auto: 'Enter to send · Chat by default (say "task" or switch to Task mode to run actions)',
  chat: 'Enter to send · Shift+Enter for newline · Direct local chat',
  task: 'Enter to send · Shift+Enter for newline · Guarded task execution',
};

export const Composer: React.FC = () => {
  const {
    mode,
    draftText,
    setDraftText,
    pendingImages,
    addPendingImages,
    removePendingImage,
    isStreaming,
    sendPrompt,
    stopStreaming,
    voice,
    pushToast,
  } = useEuniceStore();

  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight || 26, 180)}px`;
  }, [draftText]);

  const handleFiles = async (files: FileList | File[]) => {
    const imageFiles = Array.from(files).filter((f) => f.type.startsWith('image/'));
    if (!imageFiles.length) return;
    try {
      const processed = await Promise.all(imageFiles.slice(0, 4).map((f) => downscaleImageFile(f, 768)));
      addPendingImages(processed);
    } catch (err) {
      pushToast('error', err instanceof Error ? err.message : 'Failed to process image.');
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void sendPrompt(draftText, { images: pendingImages, fromVoice: false });
  };

  const { voiceState, countdownRemaining, autoReadEnabled, setAutoRead, handleMicTap, clearCountdown } =
    voice;

  const voiceBannerText =
    voiceState === 'listening'
      ? 'Listening offline... speak now (tap Mic or pause to transcribe)'
      : voiceState === 'followup'
        ? 'Follow-up window active (8s)... ask your next question'
        : voiceState === 'transcribing'
          ? 'Transcribing locally with Whisper...'
          : voiceState === 'countdown'
            ? `Sending in ${countdownRemaining}s... (type to edit, or tap Mic to re-record)`
            : voiceState === 'speaking'
              ? 'Reading reply aloud... (tap Mic to interrupt)'
              : '';

  return (
    <footer className="composer-dock">
      <form
        id="chat-form"
        noValidate
        onSubmit={handleSubmit}
        onDragOver={(e) => {
          e.preventDefault();
        }}
        onDrop={(e) => {
          e.preventDefault();
          if (e.dataTransfer?.files?.length) {
            void handleFiles(e.dataTransfer.files);
          }
        }}
      >
        {pendingImages.length > 0 && (
          <div id="composer-attachments" className="composer-attachments">
            {pendingImages.map((img, idx) => (
              <div key={img.id} className="attachment-chip">
                <img src={img.previewUrl} alt={`Attachment ${idx + 1}`} />
                <button
                  type="button"
                  className="attachment-remove"
                  aria-label={`Remove image ${idx + 1}`}
                  onClick={() => removePendingImage(img.id)}
                >
                  ×
                </button>
              </div>
            ))}
          </div>
        )}

        {voiceBannerText && (
          <div id="voice-status-bar" className="voice-status-bar">
            {voiceBannerText}
          </div>
        )}

        <input
          ref={fileInputRef}
          type="file"
          id="image-file-input"
          accept="image/*"
          multiple
          hidden
          onChange={(e) => {
            if (e.target.files?.length) {
              void handleFiles(e.target.files);
              e.target.value = '';
            }
          }}
        />

        <textarea
          ref={textareaRef}
          id="user-input"
          rows={1}
          value={draftText}
          placeholder="Message EUNICE, attach an image, or tap Mic..."
          aria-label="Message EUNICE"
          onChange={(e) => {
            if (voiceState === 'countdown') clearCountdown();
            setDraftText(e.target.value);
          }}
          onPaste={(e) => {
            const items = e.clipboardData?.files;
            if (items && items.length > 0) {
              const hasImg = Array.from(items).some((f) => f.type.startsWith('image/'));
              if (hasImg) {
                e.preventDefault();
                void handleFiles(items);
              }
            }
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              void sendPrompt(draftText, { images: pendingImages, fromVoice: false });
            }
          }}
        />

        <div className="composer-toolbar">
          <div className="composer-hint">
            <span className="composer-mode-pill" id="composer-mode-pill">
              {mode.toUpperCase()}
            </span>
            <span id="composer-hint-text">{MODE_HINTS[mode]}</span>
          </div>

          <div className="composer-actions">
            <button
              type="button"
              id="attach-image-btn"
              className="btn-composer-icon"
              title="Attach image (or paste / drop)"
              onClick={() => fileInputRef.current?.click()}
            >
              Image
            </button>
            <button
              type="button"
              id="mic-btn"
              className={`btn-composer-icon${
                voiceState === 'listening' || voiceState === 'followup' ? ' recording' : ''
              }`}
              title="Voice input (5s auto-send, tap again to re-record)"
              onClick={handleMicTap}
            >
              {voiceState === 'listening' || voiceState === 'followup' ? 'Stop Mic' : 'Mic'}
            </button>
            <button
              type="button"
              id="voice-reply-toggle"
              className={`btn-composer-icon${autoReadEnabled ? ' active' : ''}`}
              aria-pressed={autoReadEnabled}
              title="Toggle automatic voice readout of replies"
              onClick={() => setAutoRead(!autoReadEnabled)}
            >
              {autoReadEnabled ? 'Voice: ON' : 'Voice: OFF'}
            </button>
            {isStreaming ? (
              <button
                type="button"
                id="stop-btn"
                className="btn-danger-ghost btn-sm"
                onClick={() => void stopStreaming()}
              >
                Stop
              </button>
            ) : (
              <button
                type="submit"
                id="send-btn"
                className="btn-primary btn-sm"
                disabled={!draftText.trim() && pendingImages.length === 0}
              >
                Send
              </button>
            )}
          </div>
        </div>
      </form>
    </footer>
  );
};
