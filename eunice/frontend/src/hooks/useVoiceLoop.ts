import { useCallback, useEffect, useRef, useState } from 'react';
import { euniceApi } from '../services/api';
import { stripMarkdownForSpeech } from '../utils/markdown';

export type VoiceState =
  | 'idle'
  | 'listening'
  | 'transcribing'
  | 'countdown'
  | 'speaking'
  | 'followup';

export interface UseVoiceLoopOptions {
  onTranscript: (text: string) => void;
  onClearInput: () => void;
  onAutoSend: () => void;
  onError: (msg: string) => void;
}

function downsampleToPcm16(input: Float32Array, inputSampleRate: number, targetRate = 16000): Int16Array {
  if (inputSampleRate <= targetRate) {
    const out = new Int16Array(input.length);
    for (let i = 0; i < input.length; i += 1) {
      const s = Math.max(-1, Math.min(1, input[i]));
      out[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    return out;
  }
  const ratio = inputSampleRate / targetRate;
  const newLen = Math.max(1, Math.round(input.length / ratio));
  const out = new Int16Array(newLen);
  for (let i = 0; i < newLen; i += 1) {
    const start = Math.floor(i * ratio);
    const end = Math.min(input.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    let count = 0;
    for (let j = start; j < end; j += 1) {
      sum += input[j];
      count += 1;
    }
    const avg = count > 0 ? sum / count : 0;
    const clamped = Math.max(-1, Math.min(1, avg));
    out[i] = clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff;
  }
  return out;
}

export function useVoiceLoop(options: UseVoiceLoopOptions) {
  const [voiceState, setVoiceState] = useState<VoiceState>('idle');
  const [autoReadEnabled, setAutoReadState] = useState<boolean>(true);
  const [countdownRemaining, setCountdownRemaining] = useState<number>(0);

  const stateRef = useRef<VoiceState>('idle');
  const autoReadRef = useRef<boolean>(true);
  const optionsRef = useRef<UseVoiceLoopOptions>(options);
  optionsRef.current = options;

  const activeStreamTurnRef = useRef<boolean>(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const silenceTimerRef = useRef<number | null>(null);
  const followupTimerRef = useRef<number | null>(null);
  const countdownTimerRef = useRef<number | null>(null);

  const speechBufferRef = useRef<string>('');
  const ttsQueueRef = useRef<string[]>([]);
  const ttsRunningRef = useRef<boolean>(false);
  const ttsEpochRef = useRef<number>(0);
  const activeAudioRef = useRef<HTMLAudioElement | null>(null);
  const streamFinishedRef = useRef<boolean>(false);

  const updateState = useCallback((next: VoiceState) => {
    stateRef.current = next;
    setVoiceState(next);
  }, []);

  const cleanupAudioCapture = useCallback(() => {
    if (silenceTimerRef.current !== null) {
      window.clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
    if (followupTimerRef.current !== null) {
      window.clearTimeout(followupTimerRef.current);
      followupTimerRef.current = null;
    }
    if (processorRef.current) {
      try {
        processorRef.current.disconnect();
      } catch {
        // ignore
      }
      processorRef.current = null;
    }
    if (wsRef.current) {
      const sock = wsRef.current;
      wsRef.current = null;
      if (sock.readyState === WebSocket.OPEN || sock.readyState === WebSocket.CONNECTING) {
        try {
          sock.close();
        } catch {
          // ignore
        }
      }
    }
    if (audioCtxRef.current) {
      try {
        void audioCtxRef.current.close();
      } catch {
        // ignore
      }
      audioCtxRef.current = null;
    }
    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch {
          // ignore
        }
      });
      mediaStreamRef.current = null;
    }
    mediaRecorderRef.current = null;
  }, []);

  const stopRecordingOnly = useCallback(() => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      updateState('transcribing');
      try {
        ws.send(JSON.stringify({ type: 'stop' }));
      } catch {
        cleanupAudioCapture();
        updateState('idle');
      }
      return;
    }
    const rec = mediaRecorderRef.current;
    if (rec && rec.state === 'recording') {
      try {
        rec.stop();
      } catch {
        cleanupAudioCapture();
      }
    } else {
      cleanupAudioCapture();
      if (stateRef.current === 'listening' || stateRef.current === 'followup') {
        updateState('idle');
      }
    }
  }, [cleanupAudioCapture, updateState]);

  const clearCountdown = useCallback(() => {
    if (countdownTimerRef.current !== null) {
      window.clearInterval(countdownTimerRef.current);
      countdownTimerRef.current = null;
    }
    setCountdownRemaining(0);
    if (stateRef.current === 'countdown') {
      updateState('idle');
    }
  }, [updateState]);

  const cancelSpeech = useCallback(() => {
    ttsEpochRef.current += 1;
    speechBufferRef.current = '';
    ttsQueueRef.current = [];
    ttsRunningRef.current = false;
    streamFinishedRef.current = true;
    activeStreamTurnRef.current = false;
    if (activeAudioRef.current) {
      try {
        activeAudioRef.current.pause();
        activeAudioRef.current.src = '';
      } catch {
        // ignore
      }
      activeAudioRef.current = null;
    }
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // ignore
      }
    }
    if (stateRef.current === 'speaking') {
      updateState('idle');
    }
  }, [updateState]);

  const startCountdown = useCallback(
    (seconds = 5) => {
      clearCountdown();
      let left = seconds;
      setCountdownRemaining(left);
      updateState('countdown');

      countdownTimerRef.current = window.setInterval(() => {
        left -= 1;
        if (left <= 0) {
          clearCountdown();
          optionsRef.current.onAutoSend();
        } else {
          setCountdownRemaining(left);
        }
      }, 1000);
    },
    [clearCountdown, updateState],
  );

  const transcribeBlob = useCallback(
    async (blob: Blob) => {
      if (!blob || blob.size < 400) {
        updateState('idle');
        return;
      }
      updateState('transcribing');
      try {
        const text = await euniceApi.transcribeAudio(blob);
        if (!text) {
          updateState('idle');
          return;
        }
        optionsRef.current.onTranscript(text);
        startCountdown(5);
      } catch (err) {
        updateState('idle');
        optionsRef.current.onError(
          err instanceof Error ? err.message : 'Offline voice transcription failed.',
        );
      }
    },
    [startCountdown, updateState],
  );

  const startBatchFallbackCapture = useCallback(
    (stream: MediaStream, isFollowup: boolean, followupTimeoutMs: number) => {
      mediaStreamRef.current = stream;
      const chunks: BlobPart[] = [];
      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) chunks.push(ev.data);
      };

      recorder.onstop = () => {
        const mime = recorder.mimeType || 'audio/webm';
        const blob = new Blob(chunks, { type: mime });
        cleanupAudioCapture();
        if (stateRef.current === 'listening' || stateRef.current === 'followup') {
          void transcribeBlob(blob);
        }
      };

      recorder.start();

      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
      if (AudioCtx) {
        try {
          const ctx = new AudioCtx();
          audioCtxRef.current = ctx;
          const src = ctx.createMediaStreamSource(stream);
          const analyser = ctx.createAnalyser();
          analyser.fftSize = 512;
          src.connect(analyser);
          const dataArr = new Uint8Array(analyser.frequencyBinCount);
          let heardSpeech = false;
          let lastLoudTs = Date.now();

          const checkSilence = () => {
            if (!mediaRecorderRef.current || mediaRecorderRef.current.state !== 'recording') return;
            analyser.getByteTimeDomainData(dataArr);
            let peak = 0;
            for (let i = 0; i < dataArr.length; i += 1) {
              const v = Math.abs(dataArr[i] - 128);
              if (v > peak) peak = v;
            }
            if (peak > 8) {
              heardSpeech = true;
              lastLoudTs = Date.now();
            } else if (heardSpeech && Date.now() - lastLoudTs > 1400) {
              stopRecordingOnly();
              return;
            }
            silenceTimerRef.current = window.setTimeout(checkSilence, 180);
          };
          silenceTimerRef.current = window.setTimeout(checkSilence, 250);
        } catch {
          // User clicks Mic again to stop
        }
      }

      if (isFollowup) {
        followupTimerRef.current = window.setTimeout(() => {
          if (stateRef.current === 'followup') {
            cleanupAudioCapture();
            updateState('idle');
          }
        }, followupTimeoutMs);
      }
    },
    [cleanupAudioCapture, stopRecordingOnly, transcribeBlob, updateState],
  );

  const startListening = useCallback(
    (opts?: { followup?: boolean; timeoutMs?: number }) => {
      const isFollowup = Boolean(opts?.followup);
      const followupTimeoutMs = opts?.timeoutMs ?? 8000;

      cancelSpeech();
      clearCountdown();
      cleanupAudioCapture();

      if (
        !navigator.mediaDevices ||
        typeof navigator.mediaDevices.getUserMedia !== 'function'
      ) {
        optionsRef.current.onError('Microphone recording is not available in this context.');
        return;
      }

      updateState(isFollowup ? 'followup' : 'listening');

      navigator.mediaDevices
        .getUserMedia({ audio: true })
        .then((stream) => {
          if (stateRef.current !== 'listening' && stateRef.current !== 'followup') {
            stream.getTracks().forEach((t) => t.stop());
            return;
          }

          const AudioCtx =
            window.AudioContext ||
            (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;

          if (!AudioCtx || typeof WebSocket === 'undefined') {
            startBatchFallbackCapture(stream, isFollowup, followupTimeoutMs);
            return;
          }

          mediaStreamRef.current = stream;
          let wsHandledSpeech = false;
          const ws = new WebSocket(euniceApi.getVoiceWebSocketUrl());
          ws.binaryType = 'arraybuffer';
          wsRef.current = ws;

          const fallbackTimer = window.setTimeout(() => {
            if (ws.readyState !== WebSocket.OPEN && wsRef.current === ws) {
              try {
                ws.close();
              } catch {
                // ignore
              }
              wsRef.current = null;
              if (stateRef.current === 'listening' || stateRef.current === 'followup') {
                startBatchFallbackCapture(stream, isFollowup, followupTimeoutMs);
              }
            }
          }, 1500);

          ws.onopen = () => {
            window.clearTimeout(fallbackTimer);
            if (stateRef.current !== 'listening' && stateRef.current !== 'followup') {
              cleanupAudioCapture();
              return;
            }
            try {
              const ctx = new AudioCtx();
              audioCtxRef.current = ctx;
              if (ctx.state === 'suspended') {
                void ctx.resume();
              }
              const src = ctx.createMediaStreamSource(stream);
              const processor = ctx.createScriptProcessor(4096, 1, 1);
              processorRef.current = processor;
              const silentGain = ctx.createGain();
              silentGain.gain.value = 0;

              processor.onaudioprocess = (ev) => {
                if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
                const channel = ev.inputBuffer.getChannelData(0);
                const pcm16 = downsampleToPcm16(channel, ctx.sampleRate, 16000);
                wsRef.current.send(pcm16.buffer);
              };

              src.connect(processor);
              processor.connect(silentGain);
              silentGain.connect(ctx.destination);
            } catch {
              cleanupAudioCapture();
              startBatchFallbackCapture(stream, isFollowup, followupTimeoutMs);
            }
          };

          ws.onmessage = (ev) => {
            try {
              const frame = JSON.parse(String(ev.data)) as {
                type?: string;
                text?: string;
                detail?: string;
              };
              if (frame.type === 'final') {
                wsHandledSpeech = true;
                cleanupAudioCapture();
                const transcript = (frame.text || '').trim();
                if (transcript) {
                  optionsRef.current.onTranscript(transcript);
                  startCountdown(5);
                } else {
                  updateState('idle');
                }
              } else if (frame.type === 'error') {
                cleanupAudioCapture();
                updateState('idle');
                if (frame.detail) optionsRef.current.onError(frame.detail);
              }
            } catch {
              // Ignore non-JSON frames
            }
          };

          ws.onerror = () => {
            window.clearTimeout(fallbackTimer);
            if (!wsHandledSpeech && wsRef.current === ws) {
              wsRef.current = null;
              if (processorRef.current) {
                try {
                  processorRef.current.disconnect();
                } catch {
                  // ignore
                }
                processorRef.current = null;
              }
              if (audioCtxRef.current) {
                try {
                  void audioCtxRef.current.close();
                } catch {
                  // ignore
                }
                audioCtxRef.current = null;
              }
              if (stateRef.current === 'listening' || stateRef.current === 'followup') {
                startBatchFallbackCapture(stream, isFollowup, followupTimeoutMs);
              }
            }
          };

          ws.onclose = () => {
            window.clearTimeout(fallbackTimer);
            if (wsRef.current === ws) {
              wsRef.current = null;
              cleanupAudioCapture();
              if (
                !wsHandledSpeech &&
                (stateRef.current === 'listening' ||
                  stateRef.current === 'followup' ||
                  stateRef.current === 'transcribing')
              ) {
                updateState('idle');
              }
            }
          };

          if (isFollowup) {
            followupTimerRef.current = window.setTimeout(() => {
              if (stateRef.current === 'followup') {
                cleanupAudioCapture();
                updateState('idle');
              }
            }, followupTimeoutMs);
          }
        })
        .catch((err) => {
          cleanupAudioCapture();
          updateState('idle');
          optionsRef.current.onError(
            err instanceof Error ? err.message : 'Microphone permission denied.',
          );
        });
    },
    [cancelSpeech, cleanupAudioCapture, clearCountdown, startBatchFallbackCapture, startCountdown, updateState],
  );

  const playSentenceWithBrowserTts = useCallback(
    (cleanSentence: string, epoch: number): Promise<void> =>
      new Promise((resolve) => {
        if (
          ttsEpochRef.current !== epoch ||
          typeof window === 'undefined' ||
          !('speechSynthesis' in window) ||
          typeof SpeechSynthesisUtterance === 'undefined'
        ) {
          resolve();
          return;
        }
        const utt = new SpeechSynthesisUtterance(cleanSentence);
        utt.onend = () => resolve();
        utt.onerror = () => resolve();
        window.speechSynthesis.speak(utt);
      }),
    [],
  );

  const playWavBlob = useCallback((blob: Blob, epoch: number): Promise<void> => {
    return new Promise((resolve) => {
      if (ttsEpochRef.current !== epoch || typeof Audio === 'undefined') {
        resolve();
        return;
      }
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      activeAudioRef.current = audio;

      const finish = () => {
        URL.revokeObjectURL(url);
        if (activeAudioRef.current === audio) activeAudioRef.current = null;
        resolve();
      };
      audio.onended = finish;
      audio.onerror = finish;
      void audio.play().catch(finish);
    });
  }, []);

  const drainTtsQueue = useCallback(async () => {
    if (ttsRunningRef.current) return;
    ttsRunningRef.current = true;
    const epoch = ttsEpochRef.current;

    try {
      let prefetched: { clean: string; promise: Promise<Blob | null> } | null = null;
      while (ttsEpochRef.current === epoch && ttsQueueRef.current.length > 0) {
        const sentence = ttsQueueRef.current.shift() || '';
        const clean = stripMarkdownForSpeech(sentence);
        if (!clean) continue;

        updateState('speaking');
        let wavPromise: Promise<Blob | null>;
        if (prefetched && prefetched.clean === clean) {
          wavPromise = prefetched.promise;
          prefetched = null;
        } else {
          wavPromise = euniceApi.synthesizeSpeechWav(clean, 1);
        }

        if (ttsQueueRef.current.length > 0) {
          const nextClean = stripMarkdownForSpeech(ttsQueueRef.current[0] || '');
          if (nextClean) {
            prefetched = {
              clean: nextClean,
              promise: euniceApi.synthesizeSpeechWav(nextClean, 1),
            };
          }
        }

        const wavBlob = await wavPromise;
        if (ttsEpochRef.current !== epoch) break;

        if (wavBlob) {
          await playWavBlob(wavBlob, epoch);
        } else {
          await playSentenceWithBrowserTts(clean, epoch);
        }
      }
    } finally {
      ttsRunningRef.current = false;
      if (
        ttsEpochRef.current === epoch &&
        ttsQueueRef.current.length === 0 &&
        streamFinishedRef.current &&
        stateRef.current === 'speaking'
      ) {
        const shouldFollowup = activeStreamTurnRef.current && autoReadRef.current;
        activeStreamTurnRef.current = false;
        if (shouldFollowup) {
          window.setTimeout(() => {
            if (ttsEpochRef.current === epoch && stateRef.current === 'speaking') {
              startListening({ followup: true, timeoutMs: 8000 });
            }
          }, 350);
        } else {
          updateState('idle');
        }
      }
    }
  }, [playSentenceWithBrowserTts, playWavBlob, startListening, updateState]);

  const setAutoRead = useCallback(
    (enabled: boolean) => {
      autoReadRef.current = enabled;
      setAutoReadState(enabled);
      if (!enabled) {
        cancelSpeech();
      }
    },
    [cancelSpeech],
  );

  const handleMicTap = useCallback(() => {
    if (stateRef.current === 'countdown') {
      clearCountdown();
      optionsRef.current.onClearInput();
      startListening({ followup: false });
      return;
    }
    if (stateRef.current === 'listening' || stateRef.current === 'followup') {
      stopRecordingOnly();
      return;
    }
    startListening({ followup: false });
  }, [clearCountdown, startListening, stopRecordingOnly]);

  const beginReplySpeech = useCallback(
    (isVoiceTurn: boolean) => {
      cancelSpeech();
      speechBufferRef.current = '';
      streamFinishedRef.current = false;
      activeStreamTurnRef.current = isVoiceTurn;
    },
    [cancelSpeech],
  );

  const enqueueStreamToken = useCallback(
    (chunk: string) => {
      if (!autoReadRef.current || !chunk) return;
      speechBufferRef.current += chunk;
      const sentenceRe = /^([\s\S]*?[.!?](?:\s+|\n|$))/;
      let match: RegExpExecArray | null;
      while ((match = sentenceRe.exec(speechBufferRef.current)) !== null) {
        const sentence = match[1].trim();
        speechBufferRef.current = speechBufferRef.current.slice(match[1].length);
        if (sentence) {
          ttsQueueRef.current.push(sentence);
          void drainTtsQueue();
        }
      }
    },
    [drainTtsQueue],
  );

  const finishStreamingSpeech = useCallback(
    (fallbackFullText?: string) => {
      streamFinishedRef.current = true;
      if (!autoReadRef.current) {
        activeStreamTurnRef.current = false;
        return;
      }
      let remaining = speechBufferRef.current.trim();
      speechBufferRef.current = '';
      if (!remaining && !ttsRunningRef.current && ttsQueueRef.current.length === 0 && fallbackFullText) {
        remaining = fallbackFullText;
      }
      if (remaining) {
        ttsQueueRef.current.push(remaining);
        void drainTtsQueue();
      } else if (!ttsRunningRef.current && ttsQueueRef.current.length === 0) {
        const shouldFollowup = activeStreamTurnRef.current;
        activeStreamTurnRef.current = false;
        if (shouldFollowup) {
          window.setTimeout(() => {
            startListening({ followup: true, timeoutMs: 8000 });
          }, 350);
        }
      }
    },
    [drainTtsQueue, startListening],
  );

  const stopAll = useCallback(() => {
    clearCountdown();
    stopRecordingOnly();
    cancelSpeech();
    updateState('idle');
  }, [cancelSpeech, clearCountdown, stopRecordingOnly, updateState]);

  useEffect(() => {
    return () => {
      clearCountdown();
      cleanupAudioCapture();
      cancelSpeech();
    };
  }, [cancelSpeech, cleanupAudioCapture, clearCountdown]);

  return {
    voiceState,
    autoReadEnabled,
    countdownRemaining,
    setAutoRead,
    handleMicTap,
    clearCountdown,
    beginReplySpeech,
    enqueueStreamToken,
    finishStreamingSpeech,
    stopAll,
  };
}
