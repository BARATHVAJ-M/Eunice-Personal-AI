import type {
  ChatMessage,
  Conversation,
  ExecutionMode,
  HealthResponse,
  McpServerItem,
  McpToolSummary,
  MemoryCategory,
  MemoryItem,
  SchedulePreview,
  ScheduledJob,
  SoulDials,
  SoulSettings,
  SoulUserProfile,
  SseFrame,
  StudyVault,
  TaskItem,
  TaskStep,
  VaultFile,
  VaultPreview,
} from '../types/eunice';

/** Auto mode enters task mode ONLY when user explicitly mentions the word "task". */
export const EXPLICIT_TASK_RE = /\btask\b/i;

export function resolveEffectiveMode(mode: ExecutionMode, text: string): 'chat' | 'task' {
  if (mode === 'task') return 'task';
  if (mode === 'chat') return 'chat';
  return EXPLICIT_TASK_RE.test(text || '') ? 'task' : 'chat';
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = (await res.json()) as { detail?: string; message?: string };
      if (body.detail) detail = body.detail;
      else if (body.message) detail = body.message;
    } catch {
      const text = await res.text().catch(() => '');
      if (text) detail = text;
    }
    throw new Error(detail);
  }

  return (await res.json()) as T;
}

export async function streamSsePost(
  url: string,
  payload: unknown,
  onFrame: (frame: SseFrame) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  });

  if (!res.ok) {
    const msg = await res.text().catch(() => `HTTP ${res.status}`);
    throw new Error(msg || `HTTP ${res.status}`);
  }
  if (!res.body) {
    throw new Error('Streaming response body missing.');
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  const processChunk = (rawBlock: string): boolean => {
    const lines = rawBlock.split(/\r?\n/);
    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line.startsWith('data:')) continue;
      const dataStr = line.slice(5).trim();
      if (!dataStr) continue;
      if (dataStr === '[DONE]') return true;
      try {
        const parsed = JSON.parse(dataStr) as SseFrame;
        onFrame(parsed);
      } catch {
        // Ignore malformed partial frame
      }
    }
    return false;
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      if (buffer.trim()) processChunk(buffer);
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? '';
    for (const part of parts) {
      if (processChunk(part)) {
        try {
          await reader.cancel();
        } catch {
          // Ignore cancel error after [DONE]
        }
        return;
      }
    }
  }
}

export const euniceApi = {
  getHealth: () => requestJson<HealthResponse>('/api/health?include_telemetry=false'),
  getModels: () => requestJson<{ installed_models: string[]; default_model: string }>('/api/models'),

  listConversations: (limit = 30) => requestJson<Conversation[]>(`/api/conversations?limit=${limit}`),
  createConversation: (title = 'New Chat', modelName?: string, conversationId?: string) =>
    requestJson<Conversation>('/api/conversations', {
      method: 'POST',
      body: JSON.stringify({ title, model_name: modelName || null, conversation_id: conversationId || null }),
    }),
  renameConversation: (conversationId: string, title: string) =>
    requestJson<Conversation>(`/api/conversations/${encodeURIComponent(conversationId)}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    }),
  deleteConversation: (conversationId: string) =>
    requestJson<{ status: string }>(`/api/conversations/${encodeURIComponent(conversationId)}`, {
      method: 'DELETE',
    }),
  getMessages: (conversationId: string, limit = 50) =>
    requestJson<ChatMessage[]>(`/api/conversations/${encodeURIComponent(conversationId)}/messages?limit=${limit}`),
  saveConversationToMemory: (conversationId: string, title: string) =>
    requestJson<{ status: string; record: MemoryItem }>(
      `/api/conversations/${encodeURIComponent(conversationId)}/save`,
      { method: 'POST', body: JSON.stringify({ title }) },
    ),
  unpinConversation: (conversationId: string) =>
    requestJson<{ status: string; conversation_id: string }>(
      `/api/conversations/${encodeURIComponent(conversationId)}/unpin`,
      { method: 'POST' },
    ),

  streamChat: (
    params: {
      conversation_id: string;
      message: string;
      images: string[];
      model: string;
      mode: ExecutionMode;
    },
    onFrame: (frame: SseFrame) => void,
    signal?: AbortSignal,
  ) => streamSsePost('/api/chat', params, onFrame, signal),

  listTasks: (limit = 25) => requestJson<TaskItem[]>(`/api/tasks?limit=${limit}`),
  runTask: (
    params: { goal: string; conversation_id: string; model?: string },
    onFrame: (frame: SseFrame) => void,
    signal?: AbortSignal,
  ) => streamSsePost('/api/tasks/run', params, onFrame, signal),
  resolveApproval: (payload: {
    request_id: string;
    approved: boolean;
    rejection_reason?: string;
    grant_task_lease: boolean;
    lease_duration_seconds?: number;
  }) =>
    requestJson<{ status: string; request_id: string; approved: boolean }>('/api/tasks/approval', {
      method: 'POST',
      body: JSON.stringify({
        request_id: payload.request_id,
        approved: payload.approved,
        rejection_reason: payload.rejection_reason || null,
        grant_task_lease: Boolean(payload.approved && payload.grant_task_lease),
        lease_duration_seconds: payload.approved && payload.grant_task_lease ? payload.lease_duration_seconds ?? 300 : null,
      }),
    }),
  cancelTask: (taskId: string) =>
    requestJson<{ status: string; task_id: string }>(`/api/tasks/${encodeURIComponent(taskId)}/cancel`, {
      method: 'POST',
    }),

  listSchedules: (limit = 50) => requestJson<ScheduledJob[]>(`/api/schedules?limit=${limit}`),
  previewSchedule: (goal: string, runAt: number, model?: string) =>
    requestJson<SchedulePreview>('/api/schedules/preview', {
      method: 'POST',
      body: JSON.stringify({ goal, run_at: runAt, model: model || null }),
    }),
  createSchedule: (payload: {
    goal: string;
    run_at: number;
    conversation_id?: string | null;
    model?: string | null;
    steps?: TaskStep[] | null;
    pre_approved?: boolean;
  }) =>
    requestJson<ScheduledJob>('/api/schedules', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  cancelSchedule: (jobId: string) =>
    requestJson<ScheduledJob>(`/api/schedules/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' }),
  deleteSchedule: (jobId: string) =>
    requestJson<{ status: string; job_id: string }>(`/api/schedules/${encodeURIComponent(jobId)}`, {
      method: 'DELETE',
    }),

  listMemories: (category?: MemoryCategory, limit = 50) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (category) qs.set('category', category);
    return requestJson<MemoryItem[]>(`/api/memories?${qs.toString()}`);
  },
  addMemory: async (content: string, category: 'fact' | 'skill'): Promise<MemoryItem> => {
    const res = await requestJson<{ status: string; record: MemoryItem }>('/api/memories', {
      method: 'POST',
      body: JSON.stringify({ content, category }),
    });
    return res.record;
  },
  deleteMemory: (docId: string) =>
    requestJson<{ status: string }>(`/api/memories/${encodeURIComponent(docId)}`, { method: 'DELETE' }),

  listVaults: (limit = 50) => requestJson<StudyVault[]>(`/api/vaults?limit=${limit}`),
  previewVault: (path: string, maxFiles = 25) =>
    requestJson<VaultPreview>('/api/vaults/preview', {
      method: 'POST',
      body: JSON.stringify({ path, max_files: maxFiles }),
    }),
  addVault: (path: string, name?: string, generateSummaries = false) =>
    requestJson<{ status: string; vault: StudyVault; sync: unknown }>('/api/vaults', {
      method: 'POST',
      body: JSON.stringify({
        path,
        name: name || null,
        max_files: 25,
        sync_now: true,
        generate_summaries: generateSummaries,
      }),
    }),
  listVaultFiles: (vaultId: string) =>
    requestJson<VaultFile[]>(`/api/vaults/${encodeURIComponent(vaultId)}/files`),
  syncVault: (vaultId: string, generateSummaries = false) =>
    requestJson<unknown>(`/api/vaults/${encodeURIComponent(vaultId)}/sync`, {
      method: 'POST',
      body: JSON.stringify({ generate_summaries: generateSummaries }),
    }),
  summarizeVault: (vaultId: string, force = false) =>
    requestJson<{
      vault_id: string;
      vault_name: string;
      root_path: string;
      file_count: number;
      summaries: Array<Record<string, unknown>>;
      warnings: string[];
    }>(`/api/vaults/${encodeURIComponent(vaultId)}/summarize`, {
      method: 'POST',
      body: JSON.stringify({ force }),
    }),
  deleteVault: (vaultId: string) =>
    requestJson<{ status: string; vault_id: string }>(`/api/vaults/${encodeURIComponent(vaultId)}`, {
      method: 'DELETE',
    }),

  getSoul: () => requestJson<SoulSettings>('/api/soul'),
  updateSoulDials: (dials: SoulDials) =>
    requestJson<SoulSettings>('/api/soul/dials', { method: 'PATCH', body: JSON.stringify(dials) }),
  updateSoulProfile: (profile: SoulUserProfile) =>
    requestJson<SoulSettings>('/api/soul/profile', { method: 'PATCH', body: JSON.stringify(profile) }),

  listMcpServers: async (): Promise<McpServerItem[]> => {
    const res = await requestJson<{ servers: McpServerItem[] }>('/api/mcp/servers');
    return res.servers || [];
  },
  listMcpServerTools: async (serverId: string, refresh = false): Promise<McpToolSummary[]> => {
    const res = await requestJson<{ server_id: string; tools: McpToolSummary[] }>(
      `/api/mcp/servers/${encodeURIComponent(serverId)}/tools?refresh=${refresh ? 'true' : 'false'}`,
    );
    return res.tools || [];
  },
  disconnectMcpServer: (serverId: string) =>
    requestJson<{ status: string; token_removed: boolean }>(
      `/api/mcp/servers/${encodeURIComponent(serverId)}/disconnect`,
      { method: 'POST' },
    ),

  getVoiceCapabilities: () =>
    requestJson<{
      stt_ready: boolean;
      stt_model: string;
      tts_ready: boolean;
      tts_engine: string;
      sapi_voices: string[];
      websocket_ready: boolean;
    }>('/api/voice/capabilities'),

  getVoiceWebSocketUrl: (): string => {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${window.location.host}/api/voice/ws`;
  },

  synthesizeSpeechWav: async (text: string, rate = 1): Promise<Blob | null> => {
    try {
      const res = await fetch('/api/voice/tts', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, rate }),
      });
      if (!res.ok) return null;
      const ctype = (res.headers.get('content-type') || '').toLowerCase();
      if (!ctype.includes('audio')) return null;
      return await res.blob();
    } catch {
      return null;
    }
  },

  transcribeAudio: async (blob: Blob): Promise<string> => {
    const res = await fetch('/api/voice/transcribe', {
      method: 'POST',
      headers: { 'Content-Type': blob.type || 'audio/webm' },
      body: blob,
    });
    if (!res.ok) {
      let detail = `Transcription failed (HTTP ${res.status})`;
      try {
        const err = (await res.json()) as { detail?: string };
        if (err.detail) detail = err.detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }
    const data = (await res.json()) as { text?: string };
    return (data.text || '').trim();
  },
};
