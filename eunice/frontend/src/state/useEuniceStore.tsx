import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { euniceApi, resolveEffectiveMode } from '../services/api';
import { useVoiceLoop } from '../hooks/useVoiceLoop';
import type {
  ActivePage,
  ChatMessage,
  Conversation,
  ExecutionMode,
  HealthResponse,
  McpServerItem,
  McpToolSummary,
  MemoryFilter,
  MemoryItem,
  PendingApproval,
  PendingImage,
  ScheduledJob,
  SoulDials,
  SoulSettings,
  SoulUserProfile,
  SseFrame,
  StudyVault,
  TaskFilter,
  TaskItem,
  TaskStep,
  ToastNotification,
  VaultFile,
  VaultPreview,
} from '../types/eunice';

export interface EuniceStoreContextValue {
  // Navigation & layout
  activePage: ActivePage;
  setActivePage: (page: ActivePage) => void;
  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  drawerOpen: boolean;
  setDrawerOpen: (open: boolean) => void;

  // Health & Models
  health: HealthResponse | null;
  models: string[];
  activeModel: string;
  setActiveModel: (model: string) => void;
  mode: ExecutionMode;
  setMode: (mode: ExecutionMode) => void;

  // Conversations & Messages
  conversations: Conversation[];
  activeConversationId: string | null;
  messages: ChatMessage[];
  isStreaming: boolean;
  draftText: string;
  setDraftText: (text: string) => void;
  pendingImages: PendingImage[];
  addPendingImages: (items: PendingImage[]) => void;
  removePendingImage: (id: string) => void;
  clearPendingImages: () => void;

  newChat: () => Promise<void>;
  selectConversation: (conversationId: string) => Promise<void>;
  renameConversation: (conversationId: string, title: string) => Promise<boolean>;
  deleteConversation: (conversationId: string) => Promise<void>;
  saveChatToMemory: (conversationId?: string) => Promise<boolean>;
  unpinChatFromMemory: (conversationId: string) => Promise<boolean>;
  sendPrompt: (
    rawText: string,
    opts?: { images?: PendingImage[]; fromVoice?: boolean },
  ) => Promise<void>;
  stopStreaming: () => Promise<void>;

  // Tasks & Approvals & Schedules
  activeTask: TaskItem | null;
  liveStatusText: string;
  liveThinkingText: string;
  tasks: TaskItem[];
  taskFilter: TaskFilter;
  setTaskFilter: (filter: TaskFilter) => void;
  schedules: ScheduledJob[];
  refreshTasksAndSchedules: () => Promise<void>;
  launchQuickTaskOrSchedule: (goal: string, runAt?: number) => Promise<boolean>;
  cancelTask: (taskId: string) => Promise<void>;
  cancelSchedule: (jobId: string) => Promise<void>;
  deleteSchedule: (jobId: string) => Promise<void>;
  pendingApproval: PendingApproval | null;
  resolveApproval: (approved: boolean, reason?: string, grantTaskLease?: boolean) => Promise<void>;

  // Memories View
  memories: MemoryItem[];
  memoriesLoading: boolean;
  memoryFilter: MemoryFilter;
  setMemoryFilter: (filter: MemoryFilter) => void;
  memoryError: string;
  loadMemories: () => Promise<void>;
  addMemory: (content: string, category: 'fact' | 'skill') => Promise<boolean>;
  deleteMemory: (docId: string) => Promise<void>;
  resumeSavedChat: (conversationId: string) => Promise<void>;

  // Study Vaults View
  vaults: StudyVault[];
  vaultsLoading: boolean;
  vaultBusyId: string | null;
  vaultPreview: VaultPreview | null;
  vaultFilesById: Record<string, VaultFile[]>;
  vaultError: string;
  loadVaults: () => Promise<void>;
  previewStudyVault: (path: string) => Promise<void>;
  clearVaultPreview: () => void;
  approveAndAddVault: (path: string, name: string, generateSummaries?: boolean) => Promise<boolean>;
  syncStudyVault: (vaultId: string) => Promise<void>;
  summarizeStudyVault: (vaultId: string) => Promise<void>;
  loadVaultFiles: (vaultId: string) => Promise<void>;
  deleteStudyVault: (vaultId: string) => Promise<void>;
  askVaultInChat: (vault: StudyVault) => void;

  // Personality / Soul View
  soulSettings: SoulSettings | null;
  soulLoading: boolean;
  soulSaving: boolean;
  soulError: string;
  loadSoul: () => Promise<void>;
  saveSoulSettings: (dials: SoulDials, profile: SoulUserProfile) => Promise<boolean>;

  // Unified MCP Integrations View
  mcpServers: McpServerItem[];
  mcpLoading: boolean;
  mcpToolsById: Record<string, McpToolSummary[]>;
  mcpToolsLoadingId: string | null;
  refreshMcpServers: () => Promise<void>;
  loadMcpServerTools: (serverId: string, refresh?: boolean) => Promise<void>;
  disconnectMcpServer: (serverId: string) => Promise<void>;

  // Voice & Toasts
  voice: ReturnType<typeof useVoiceLoop>;
  toasts: ToastNotification[];
  pushToast: (type: ToastNotification['type'], message: string) => void;
  dismissToast: (id: string) => void;
}

const EuniceStoreContext = createContext<EuniceStoreContextValue | null>(null);

function makeId(prefix: string): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

export const EuniceStoreProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [activePage, setActivePageState] = useState<ActivePage>('chat');
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [drawerOpen, setDrawerOpen] = useState<boolean>(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [models, setModels] = useState<string[]>(['qwen3.5:4b']);
  const [activeModel, setActiveModel] = useState<string>('qwen3.5:4b');
  const [mode, setMode] = useState<ExecutionMode>('auto');

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState<boolean>(false);
  const [draftText, setDraftText] = useState<string>('');
  const [pendingImages, setPendingImages] = useState<PendingImage[]>([]);

  const [activeTask, setActiveTask] = useState<TaskItem | null>(null);
  const [liveStatusText, setLiveStatusText] = useState<string>('');
  const [liveThinkingText, setLiveThinkingText] = useState<string>('');
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [taskFilter, setTaskFilter] = useState<TaskFilter>('all');
  const [schedules, setSchedules] = useState<ScheduledJob[]>([]);
  const [pendingApproval, setPendingApproval] = useState<PendingApproval | null>(null);

  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memoriesLoading, setMemoriesLoading] = useState<boolean>(false);
  const [memoryFilter, setMemoryFilter] = useState<MemoryFilter>('all');
  const [memoryError, setMemoryError] = useState<string>('');

  const [vaults, setVaults] = useState<StudyVault[]>([]);
  const [vaultsLoading, setVaultsLoading] = useState<boolean>(false);
  const [vaultBusyId, setVaultBusyId] = useState<string | null>(null);
  const [vaultPreview, setVaultPreview] = useState<VaultPreview | null>(null);
  const [vaultFilesById, setVaultFilesById] = useState<Record<string, VaultFile[]>>({});
  const [vaultError, setVaultError] = useState<string>('');

  const [soulSettings, setSoulSettings] = useState<SoulSettings | null>(null);
  const [soulLoading, setSoulLoading] = useState<boolean>(false);
  const [soulSaving, setSoulSaving] = useState<boolean>(false);
  const [soulError, setSoulError] = useState<string>('');

  const [mcpServers, setMcpServers] = useState<McpServerItem[]>([]);
  const [mcpLoading, setMcpLoading] = useState<boolean>(false);
  const [mcpToolsById, setMcpToolsById] = useState<Record<string, McpToolSummary[]>>({});
  const [mcpToolsLoadingId, setMcpToolsLoadingId] = useState<string | null>(null);

  const [toasts, setToasts] = useState<ToastNotification[]>([]);

  const streamAbortRef = useRef<AbortController | null>(null);
  const sendPromptRef = useRef<
    (rawText: string, opts?: { images?: PendingImage[]; fromVoice?: boolean }) => Promise<void>
  >(async () => {});
  const draftTextRef = useRef<string>('');
  draftTextRef.current = draftText;
  const pendingImagesRef = useRef<PendingImage[]>([]);
  pendingImagesRef.current = pendingImages;

  const pushToast = useCallback((type: ToastNotification['type'], message: string) => {
    const id = makeId('toast');
    setToasts((prev) => [...prev.slice(-3), { id, type, message }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const voice = useVoiceLoop({
    onTranscript: (text) => {
      setDraftText((prev) => (prev.trim() ? `${prev.trim()} ${text}` : text));
    },
    onClearInput: () => {
      setDraftText('');
    },
    onAutoSend: () => {
      const current = draftTextRef.current.trim();
      const imgs = pendingImagesRef.current;
      if (current || imgs.length > 0) {
        void sendPromptRef.current(current, { images: imgs, fromVoice: true });
      }
    },
    onError: (msg) => {
      pushToast('error', msg);
    },
  });

  const refreshMcpServers = useCallback(async () => {
    setMcpLoading(true);
    try {
      const list = await euniceApi.listMcpServers();
      setMcpServers(list);
    } catch {
      // ignore initial offline error
    } finally {
      setMcpLoading(false);
    }
  }, []);

  const refreshTasksAndSchedules = useCallback(async () => {
    try {
      const [taskList, schedList] = await Promise.all([
        euniceApi.listTasks(30),
        euniceApi.listSchedules(50),
      ]);
      setTasks(taskList);
      setSchedules(schedList);
    } catch {
      // ignore polling hiccup
    }
  }, []);

  const loadMemories = useCallback(async () => {
    setMemoriesLoading(true);
    setMemoryError('');
    try {
      const list = await euniceApi.listMemories(undefined, 100);
      setMemories(list);
    } catch (err) {
      setMemoryError(err instanceof Error ? err.message : 'Failed to load memories.');
    } finally {
      setMemoriesLoading(false);
    }
  }, []);

  const loadVaults = useCallback(async () => {
    setVaultsLoading(true);
    setVaultError('');
    try {
      const list = await euniceApi.listVaults(50);
      setVaults(list);
    } catch (err) {
      setVaultError(err instanceof Error ? err.message : 'Failed to load study vaults.');
    } finally {
      setVaultsLoading(false);
    }
  }, []);

  const loadSoul = useCallback(async () => {
    setSoulLoading(true);
    setSoulError('');
    try {
      const s = await euniceApi.getSoul();
      setSoulSettings(s);
    } catch (err) {
      setSoulError(err instanceof Error ? err.message : 'Failed to load personality settings.');
    } finally {
      setSoulLoading(false);
    }
  }, []);

  const selectConversation = useCallback(
    async (conversationId: string) => {
      setActivePageState('chat');
      setDrawerOpen(false);
      if (conversationId === activeConversationId && (isStreaming || activeTask !== null)) {
        return;
      }
      if (isStreaming) {
        pushToast('info', 'A response is still running in the current chat; wait or press Stop first.');
        return;
      }
      setActiveConversationId(conversationId);
      setActiveTask(null);
      setLiveStatusText('');
      setLiveThinkingText('');
      try {
        const msgs = await euniceApi.getMessages(conversationId, 80);
        setMessages(msgs);
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Failed to load messages.');
      }
    },
    [activeConversationId, activeTask, isStreaming, pushToast],
  );

  useEffect(() => {
    let mounted = true;
    const bootstrap = async () => {
      try {
        const [healthData, modelData, convList, taskList, schedList, serverList] = await Promise.all([
          euniceApi.getHealth(),
          euniceApi.getModels(),
          euniceApi.listConversations(40),
          euniceApi.listTasks(25).catch(() => [] as TaskItem[]),
          euniceApi.listSchedules(50).catch(() => [] as ScheduledJob[]),
          euniceApi.listMcpServers().catch(() => [] as McpServerItem[]),
        ]);
        if (!mounted) return;
        setHealth(healthData);
        const list =
          modelData.installed_models.length > 0
            ? modelData.installed_models
            : [modelData.default_model || 'qwen3.5:4b'];
        setModels(list);
        setActiveModel(modelData.default_model || list[0] || 'qwen3.5:4b');
        setConversations(convList);
        setTasks(taskList);
        setSchedules(schedList);
        setMcpServers(serverList);
      } catch (err) {
        if (mounted) {
          pushToast('warning', err instanceof Error ? err.message : 'Connecting to EUNICE backend...');
        }
      }
    };
    void bootstrap();

    const timer = window.setInterval(() => {
      void euniceApi
        .getHealth()
        .then((h) => {
          if (mounted) setHealth(h);
        })
        .catch(() => {});
    }, 20000);

    const onWindowFocus = () => {
      void euniceApi
        .listMcpServers()
        .then((list) => {
          if (mounted) setMcpServers(list);
        })
        .catch(() => {});
    };
    window.addEventListener('focus', onWindowFocus);

    return () => {
      mounted = false;
      window.clearInterval(timer);
      window.removeEventListener('focus', onWindowFocus);
    };
  }, [pushToast]);

  const setActivePage = useCallback(
    (page: ActivePage) => {
      setActivePageState(page);
      setDrawerOpen(false);
      if (page === 'tasks') {
        void refreshTasksAndSchedules();
      } else if (page === 'memories') {
        void loadMemories();
      } else if (page === 'vaults') {
        void loadVaults();
      } else if (page === 'integrations') {
        void refreshMcpServers();
      } else if (page === 'personality') {
        void loadSoul();
      }
    },
    [loadMemories, loadSoul, loadVaults, refreshMcpServers, refreshTasksAndSchedules],
  );

  const toggleSidebar = useCallback(() => {
    if (window.innerWidth <= 768) {
      setDrawerOpen((prev) => !prev);
    } else {
      setSidebarCollapsed((prev) => !prev);
    }
  }, []);

  const newChat = useCallback(async () => {
    voice.stopAll();
    setActiveConversationId(null);
    setMessages([]);
    setActiveTask(null);
    setLiveStatusText('');
    setLiveThinkingText('');
    setActivePageState('chat');
    setDrawerOpen(false);
  }, [voice]);

  const renameConversation = useCallback(
    async (conversationId: string, title: string): Promise<boolean> => {
      const clean = title.trim();
      if (!clean) return false;
      try {
        const updated = await euniceApi.renameConversation(conversationId, clean);
        setConversations((prev) =>
          prev.map((c) => (c.conversation_id === conversationId ? { ...c, title: updated.title } : c)),
        );
        return true;
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Rename failed.');
        return false;
      }
    },
    [pushToast],
  );

  const deleteConversation = useCallback(
    async (conversationId: string) => {
      try {
        await euniceApi.deleteConversation(conversationId);
        setConversations((prev) => prev.filter((c) => c.conversation_id !== conversationId));
        if (activeConversationId === conversationId) {
          setActiveConversationId(null);
          setMessages([]);
          setActiveTask(null);
        }
        pushToast('info', 'Conversation deleted.');
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Delete failed.');
      }
    },
    [activeConversationId, pushToast],
  );

  const saveChatToMemory = useCallback(
    async (conversationId?: string): Promise<boolean> => {
      const targetId = conversationId || activeConversationId;
      if (!targetId) {
        pushToast('info', 'Select or start a conversation before saving to memory.');
        return false;
      }
      const conv = conversations.find((c) => c.conversation_id === targetId);
      const title = conv?.title || 'Saved Chat';
      try {
        await euniceApi.saveConversationToMemory(targetId, title);
        setConversations((prev) =>
          prev.map((c) => (c.conversation_id === targetId ? { ...c, is_pinned: true } : c)),
        );
        pushToast('success', `"${title}" saved to Long-Term Memory.`);
        return true;
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Could not save conversation.');
        return false;
      }
    },
    [activeConversationId, conversations, pushToast],
  );

  const unpinChatFromMemory = useCallback(
    async (conversationId: string): Promise<boolean> => {
      try {
        await euniceApi.unpinConversation(conversationId);
        setConversations((prev) =>
          prev.map((c) => (c.conversation_id === conversationId ? { ...c, is_pinned: false } : c)),
        );
        setMemories((prev) => prev.filter((m) => m.doc_id !== `chat-${conversationId}`));
        pushToast('info', 'Removed conversation from Long-Term Memory.');
        return true;
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Failed to remove saved chat.');
        return false;
      }
    },
    [pushToast],
  );

  const addPendingImages = useCallback((items: PendingImage[]) => {
    if (!items.length) return;
    setPendingImages((prev) => [...prev, ...items].slice(0, 4));
  }, []);

  const removePendingImage = useCallback((id: string) => {
    setPendingImages((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const clearPendingImages = useCallback(() => {
    setPendingImages([]);
  }, []);

  const sendPrompt = useCallback(
    async (rawText: string, opts?: { images?: PendingImage[]; fromVoice?: boolean }) => {
      const text = (rawText || '').trim();
      const attachments = opts?.images ?? pendingImagesRef.current;
      const base64Images = attachments.map((i) => i.base64).filter(Boolean);
      const previewUrls = attachments.map((i) => i.previewUrl).filter(Boolean);

      if (!text && !base64Images.length) return;
      if (isStreaming) return;

      voice.clearCountdown();
      setActivePageState('chat');
      setDraftText('');
      setPendingImages([]);
      setLiveStatusText('Thinking...');
      setLiveThinkingText('');

      let convId = activeConversationId;
      if (!convId) {
        try {
          const initialTitle = text ? text.slice(0, 48) : 'Image Query';
          const created = await euniceApi.createConversation(initialTitle, activeModel);
          convId = created.conversation_id;
          setActiveConversationId(convId);
          setConversations((prev) => [created, ...prev]);
        } catch (err) {
          pushToast('error', err instanceof Error ? err.message : 'Failed to create conversation.');
          return;
        }
      }

      const userMsgId = makeId('msg-u');
      const assistantMsgId = makeId('msg-a');
      const effectiveMode = resolveEffectiveMode(mode, text);
      const nowSec = Math.floor(Date.now() / 1000);

      setMessages((prev) => [
        ...prev,
        {
          message_id: userMsgId,
          role: 'user',
          content: text || '(Attached image)',
          images: previewUrls,
          created_at: nowSec,
        },
        {
          message_id: assistantMsgId,
          role: 'assistant',
          content: '',
          created_at: nowSec,
          streaming: true,
        },
      ]);

      setIsStreaming(true);
      const isVoiceTurn = Boolean(opts?.fromVoice);
      if (voice.autoReadEnabled) {
        voice.beginReplySpeech(isVoiceTurn);
      }

      const controller = new AbortController();
      streamAbortRef.current = controller;
      let accumulated = '';
      let streamErrorText = '';

      const upsertStep = (task: TaskItem, stepId: string | undefined, patch: Partial<TaskStep>): TaskItem => {
        if (!stepId) return task;
        const steps = Array.isArray(task.steps) ? [...task.steps] : [];
        const idx = steps.findIndex((s) => s.step_id === stepId);
        if (idx >= 0) {
          steps[idx] = { ...steps[idx], ...patch };
        } else {
          steps.push({ step_id: stepId, ...patch });
        }
        return { ...task, steps };
      };

      const handleFrame = (frame: SseFrame) => {
        if (frame.type === 'token' && typeof frame.content === 'string') {
          accumulated += frame.content;
          if (voice.autoReadEnabled) {
            voice.enqueueStreamToken(frame.content);
          }
          setLiveStatusText(`Drafting reply (${accumulated.length} chars)...`);
          setMessages((prev) =>
            prev.map((m) => (m.message_id === assistantMsgId ? { ...m, content: accumulated } : m)),
          );
          return;
        }

        if (frame.type === 'error') {
          streamErrorText = frame.message || 'Model execution error.';
          setMessages((prev) =>
            prev.map((m) =>
              m.message_id === assistantMsgId
                ? { ...m, content: accumulated || `⚠️ ${streamErrorText}`, streaming: false }
                : m,
            ),
          );
          pushToast('error', streamErrorText);
          return;
        }

        const eventType = frame.event_type;
        const payload = frame.payload ?? {};

        if (eventType === 'STATUS_UPDATE') {
          const msg = String(payload.message || payload.stage || '').trim();
          if (msg) setLiveStatusText(msg);
          if (typeof payload.thinking_text === 'string' && payload.thinking_text.trim()) {
            setLiveThinkingText(payload.thinking_text.trim());
          }
          return;
        }

        if (eventType === 'TASK_CREATED') {
          const rawTask = (payload.task as Partial<TaskItem> | undefined) ?? undefined;
          const createdTask: TaskItem = {
            task_id: frame.task_id || rawTask?.task_id || makeId('task'),
            user_goal: String(rawTask?.user_goal || payload.goal || text),
            goal: String(rawTask?.user_goal || payload.goal || text),
            status: String(rawTask?.status || 'PLANNING'),
            conversation_id: convId || undefined,
            created_at: Math.floor(Date.now() / 1000),
            steps: Array.isArray(rawTask?.steps)
              ? (rawTask.steps as TaskStep[])
              : Array.isArray(payload.steps)
                ? (payload.steps as TaskStep[])
                : [],
          };
          setActiveTask(createdTask);
          setLiveStatusText(`Created plan (${createdTask.steps?.length ?? 0} steps)...`);
          return;
        }

        if (eventType === 'STEP_STARTED') {
          const rawTask = (payload.task as Partial<TaskItem> | undefined) ?? undefined;
          const stepDesc = String(payload.description || payload.title || 'Executing step');
          setLiveStatusText(`Running: ${stepDesc}`);
          setActiveTask((prev) => {
            if (!prev) return prev;
            if (Array.isArray(rawTask?.steps)) {
              return { ...prev, steps: rawTask.steps as TaskStep[], status: String(rawTask.status || 'IN_PROGRESS') };
            }
            return upsertStep(prev, frame.step_id, {
              description: stepDesc,
              title: stepDesc,
              status: 'RUNNING',
              risk_level: payload.risk_level ? String(payload.risk_level) : undefined,
              risk_tier: payload.risk_tier ? String(payload.risk_tier) : undefined,
            });
          });
          return;
        }

        if (eventType === 'STEP_COMPLETED') {
          const rawTask = (payload.task as Partial<TaskItem> | undefined) ?? undefined;
          setActiveTask((prev) => {
            if (!prev) return prev;
            if (Array.isArray(rawTask?.steps)) {
              return { ...prev, steps: rawTask.steps as TaskStep[] };
            }
            return upsertStep(prev, frame.step_id, {
              status: 'COMPLETED',
              output: payload.output,
            });
          });
          return;
        }

        if (eventType === 'STEP_FAILED') {
          const rawTask = (payload.task as Partial<TaskItem> | undefined) ?? undefined;
          setActiveTask((prev) => {
            if (!prev) return prev;
            if (Array.isArray(rawTask?.steps)) {
              return { ...prev, steps: rawTask.steps as TaskStep[] };
            }
            return upsertStep(prev, frame.step_id, {
              status: 'FAILED',
              error: payload.error ? String(payload.error) : 'Step failed',
            });
          });
          return;
        }

        if (eventType === 'APPROVAL_REQUIRED') {
          const reqId = String(payload.request_id || '');
          const cmdDetails =
            payload.command_details && typeof payload.command_details === 'object'
              ? (payload.command_details as PendingApproval['command_details'])
              : undefined;
          const resolvedRisk = String(payload.risk_level || payload.risk_tier || 'ELEVATED');
          const resolvedSummary =
            payload.action_summary || payload.summary
              ? String(payload.action_summary || payload.summary)
              : undefined;
          setLiveStatusText('Waiting for human confirmation...');
          setPendingApproval({
            request_id: reqId,
            task_id: frame.task_id,
            step_id: frame.step_id,
            step_title: payload.step_title ? String(payload.step_title) : resolvedSummary,
            action_summary: resolvedSummary,
            summary: resolvedSummary,
            risk_level: resolvedRisk,
            risk_tier: resolvedRisk,
            command_details: cmdDetails,
            tool_name: cmdDetails?.tool_name || (payload.tool_name ? String(payload.tool_name) : undefined),
            action: cmdDetails?.action || (payload.action ? String(payload.action) : undefined),
            parameters:
              cmdDetails?.parameters ??
              ((payload.parameters as Record<string, unknown> | undefined) ?? undefined),
            actions: Array.isArray(cmdDetails?.protected_actions)
              ? cmdDetails.protected_actions
              : Array.isArray(payload.actions)
                ? (payload.actions as PendingApproval['actions'])
                : undefined,
          });
          setActiveTask((prev) =>
            prev
              ? {
                  ...upsertStep(prev, frame.step_id, { status: 'AWAITING_APPROVAL' }),
                  status: 'AWAITING_APPROVAL',
                }
              : prev,
          );
          return;
        }

        if (eventType === 'APPROVAL_RESOLVED') {
          setPendingApproval(null);
          return;
        }

        if (eventType === 'TASK_STATUS_CHANGED') {
          const nextStatus = String(payload.status || 'IN_PROGRESS');
          const summary = payload.summary || payload.result_summary;
          setActiveTask((prev) =>
            prev
              ? {
                  ...prev,
                  status: nextStatus,
                  result_summary: summary ? String(summary) : prev.result_summary,
                }
              : prev,
          );
        }
      };

      try {
        await euniceApi.streamChat(
          {
            conversation_id: convId,
            message: text,
            images: base64Images,
            model: activeModel,
            mode: effectiveMode,
          },
          handleFrame,
          controller.signal,
        );
      } catch (err) {
        if ((err as { name?: string })?.name !== 'AbortError') {
          const msg = err instanceof Error ? err.message : 'Streaming failed.';
          pushToast('error', msg);
          if (!accumulated) accumulated = `⚠️ ${msg}`;
        }
      } finally {
        streamAbortRef.current = null;
        setIsStreaming(false);
        setLiveStatusText('');
        setLiveThinkingText('');
        setMessages((prev) =>
          prev.map((m) =>
            m.message_id === assistantMsgId
              ? { ...m, content: accumulated || m.content, streaming: false }
              : m,
          ),
        );
        if (voice.autoReadEnabled && accumulated) {
          voice.finishStreamingSpeech(accumulated);
        }
        void euniceApi
          .listConversations(30)
          .then((list) => setConversations(list))
          .catch(() => {});
        if (effectiveMode === 'task') {
          void refreshTasksAndSchedules();
        }
      }
    },
    [
      activeConversationId,
      activeModel,
      isStreaming,
      mode,
      pushToast,
      refreshTasksAndSchedules,
      voice,
    ],
  );

  sendPromptRef.current = sendPrompt;

  const stopStreaming = useCallback(async () => {
    if (streamAbortRef.current) {
      streamAbortRef.current.abort();
      streamAbortRef.current = null;
    }
    if (activeTask?.task_id && ['PLANNING', 'IN_PROGRESS', 'AWAITING_APPROVAL'].includes(activeTask.status)) {
      try {
        await euniceApi.cancelTask(activeTask.task_id);
        setActiveTask((prev) => (prev ? { ...prev, status: 'CANCELLED' } : prev));
      } catch {
        // ignore cancel error
      }
    }
    setPendingApproval(null);
    setIsStreaming(false);
    setLiveStatusText('');
    voice.stopAll();
  }, [activeTask, voice]);

  const cancelTask = useCallback(
    async (taskId: string) => {
      try {
        await euniceApi.cancelTask(taskId);
        setPendingApproval((prev) => (prev?.task_id === taskId ? null : prev));
        if (activeTask?.task_id === taskId) {
          setActiveTask((prev) => (prev ? { ...prev, status: 'CANCELLED' } : prev));
        }
        await refreshTasksAndSchedules();
        pushToast('info', 'Task cancelled.');
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Cancel failed.');
      }
    },
    [activeTask, pushToast, refreshTasksAndSchedules],
  );

  const cancelSchedule = useCallback(
    async (jobId: string) => {
      try {
        await euniceApi.cancelSchedule(jobId);
        await refreshTasksAndSchedules();
        pushToast('info', 'Scheduled job cancelled.');
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Cancel schedule failed.');
      }
    },
    [pushToast, refreshTasksAndSchedules],
  );

  const deleteSchedule = useCallback(
    async (jobId: string) => {
      try {
        await euniceApi.deleteSchedule(jobId);
        await refreshTasksAndSchedules();
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Delete schedule failed.');
      }
    },
    [pushToast, refreshTasksAndSchedules],
  );

  const resolveApproval = useCallback(
    async (approved: boolean, reason = '', grantTaskLease = false) => {
      if (!pendingApproval) return;
      try {
        await euniceApi.resolveApproval({
          request_id: pendingApproval.request_id,
          approved,
          rejection_reason: reason,
          grant_task_lease: grantTaskLease,
          lease_duration_seconds: 300,
        });
        setPendingApproval(null);
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Approval submission failed.');
      }
    },
    [pendingApproval, pushToast],
  );

  const launchQuickTaskOrSchedule = useCallback(
    async (goal: string, runAt?: number): Promise<boolean> => {
      const clean = goal.trim();
      if (!clean) return false;
      if (runAt && runAt > Math.floor(Date.now() / 1000)) {
        try {
          const preview = await euniceApi.previewSchedule(clean, runAt, activeModel);
          if (preview.requires_approval) {
            pushToast(
              'warning',
              'This scheduled goal requires elevated permission; run it interactively in Chat first so the Approval Shield can review steps.',
            );
            return false;
          }
          await euniceApi.createSchedule({
            goal: clean,
            run_at: runAt,
            conversation_id: activeConversationId,
            model: activeModel,
            steps: preview.steps,
            pre_approved: false,
          });
          await refreshTasksAndSchedules();
          pushToast('success', 'Task scheduled.');
          return true;
        } catch (err) {
          pushToast('error', err instanceof Error ? err.message : 'Failed to schedule task.');
          return false;
        }
      }
      setActivePageState('chat');
      await sendPromptRef.current(`task: ${clean}`, { images: [] });
      return true;
    },
    [activeConversationId, activeModel, pushToast, refreshTasksAndSchedules],
  );

  // Memories
  const addMemory = useCallback(async (content: string, category: 'fact' | 'skill'): Promise<boolean> => {
    const clean = content.trim();
    if (!clean) {
      setMemoryError('Please enter memory text.');
      return false;
    }
    setMemoryError('');
    try {
      const created = await euniceApi.addMemory(clean, category);
      setMemories((prev) => [created, ...prev]);
      return true;
    } catch (err) {
      setMemoryError(err instanceof Error ? err.message : 'Failed to save memory.');
      return false;
    }
  }, []);

  const deleteMemory = useCallback(async (docId: string) => {
    setMemoryError('');
    try {
      await euniceApi.deleteMemory(docId);
      setMemories((prev) => prev.filter((m) => m.doc_id !== docId));
      if (docId.startsWith('chat-')) {
        const cid = docId.slice('chat-'.length);
        setConversations((prev) =>
          prev.map((c) => (c.conversation_id === cid ? { ...c, is_pinned: false } : c)),
        );
      }
    } catch (err) {
      setMemoryError(err instanceof Error ? err.message : 'Failed to delete memory.');
    }
  }, []);

  const resumeSavedChat = useCallback(
    async (conversationId: string) => {
      await selectConversation(conversationId);
    },
    [selectConversation],
  );

  // Study Vaults
  const clearVaultPreview = useCallback(() => {
    setVaultPreview(null);
    setVaultError('');
  }, []);

  const previewStudyVault = useCallback(async (path: string) => {
    const clean = path.trim();
    if (!clean) {
      setVaultError('Enter a folder path first.');
      return;
    }
    setVaultError('');
    setVaultBusyId('preview');
    try {
      const preview = await euniceApi.previewVault(clean);
      setVaultPreview(preview);
    } catch (err) {
      setVaultPreview(null);
      setVaultError(err instanceof Error ? err.message : 'Preview failed.');
    } finally {
      setVaultBusyId(null);
    }
  }, []);

  const approveAndAddVault = useCallback(
    async (path: string, name: string, generateSummaries = false): Promise<boolean> => {
      const clean = path.trim();
      if (!clean) {
        setVaultError('Enter a folder path first.');
        return false;
      }
      setVaultError('');
      setVaultBusyId('add');
      try {
        await euniceApi.addVault(clean, name.trim() || undefined, generateSummaries);
        const list = await euniceApi.listVaults(50);
        setVaults(list);
        setVaultPreview(null);
        pushToast('success', 'Study vault approved and indexed.');
        return true;
      } catch (err) {
        setVaultError(err instanceof Error ? err.message : 'Failed to add vault.');
        return false;
      } finally {
        setVaultBusyId(null);
      }
    },
    [pushToast],
  );

  const syncStudyVault = useCallback(
    async (vaultId: string) => {
      setVaultError('');
      setVaultBusyId(vaultId);
      try {
        await euniceApi.syncVault(vaultId, false);
        const list = await euniceApi.listVaults(50);
        setVaults(list);
        pushToast('success', 'Vault synced cleanly.');
      } catch (err) {
        setVaultError(err instanceof Error ? err.message : 'Sync failed.');
      } finally {
        setVaultBusyId(null);
      }
    },
    [pushToast],
  );

  const summarizeStudyVault = useCallback(
    async (vaultId: string) => {
      setVaultError('');
      setVaultBusyId(vaultId);
      try {
        const res = await euniceApi.summarizeVault(vaultId, false);
        const count = Array.isArray(res.summaries) ? res.summaries.length : res.file_count;
        pushToast('success', `Generated summaries for ${count} file(s).`);
      } catch (err) {
        setVaultError(err instanceof Error ? err.message : 'Summarization failed.');
      } finally {
        setVaultBusyId(null);
      }
    },
    [pushToast],
  );

  const loadVaultFiles = useCallback(async (vaultId: string) => {
    try {
      const files = await euniceApi.listVaultFiles(vaultId);
      setVaultFilesById((prev) => ({ ...prev, [vaultId]: files }));
    } catch (err) {
      setVaultError(err instanceof Error ? err.message : 'Failed to load vault files.');
    }
  }, []);

  const deleteStudyVault = useCallback(
    async (vaultId: string) => {
      setVaultError('');
      setVaultBusyId(vaultId);
      try {
        await euniceApi.deleteVault(vaultId);
        setVaults((prev) => prev.filter((v) => v.vault_id !== vaultId));
        pushToast('info', 'Study vault removed.');
      } catch (err) {
        setVaultError(err instanceof Error ? err.message : 'Failed to remove vault.');
      } finally {
        setVaultBusyId(null);
      }
    },
    [pushToast],
  );

  const askVaultInChat = useCallback((vault: StudyVault) => {
    setActivePageState('chat');
    setDraftText(`Summarize key concepts and files in study vault "${vault.root_path}"`);
  }, []);

  // Personality / Soul
  const saveSoulSettings = useCallback(
    async (dials: SoulDials, profile: SoulUserProfile): Promise<boolean> => {
      setSoulError('');
      setSoulSaving(true);
      try {
        await euniceApi.updateSoulDials(dials);
        const latest = await euniceApi.updateSoulProfile(profile);
        setSoulSettings(latest);
        pushToast('success', 'Personality & profile updated.');
        return true;
      } catch (err) {
        setSoulError(err instanceof Error ? err.message : 'Failed to save personality settings.');
        return false;
      } finally {
        setSoulSaving(false);
      }
    },
    [pushToast],
  );

  // Unified MCP Integrations
  const loadMcpServerTools = useCallback(
    async (serverId: string, refresh = false) => {
      setMcpToolsLoadingId(serverId);
      try {
        const tools = await euniceApi.listMcpServerTools(serverId, refresh);
        setMcpToolsById((prev) => ({ ...prev, [serverId]: tools }));
        setMcpServers((prev) =>
          prev.map((s) => (s.id === serverId ? { ...s, tools_count: tools.length } : s)),
        );
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : `Failed to load tools for ${serverId}.`);
      } finally {
        setMcpToolsLoadingId(null);
      }
    },
    [pushToast],
  );

  const disconnectMcpServer = useCallback(
    async (serverId: string) => {
      try {
        await euniceApi.disconnectMcpServer(serverId);
        setMcpToolsById((prev) => {
          const next = { ...prev };
          delete next[serverId];
          return next;
        });
        await refreshMcpServers();
        pushToast('info', `${serverId.toUpperCase()} MCP disconnected.`);
      } catch (err) {
        pushToast('error', err instanceof Error ? err.message : 'Disconnect failed.');
      }
    },
    [pushToast, refreshMcpServers],
  );

  const value: EuniceStoreContextValue = {
    activePage,
    setActivePage,
    sidebarCollapsed,
    toggleSidebar,
    drawerOpen,
    setDrawerOpen,
    health,
    models,
    activeModel,
    setActiveModel,
    mode,
    setMode,
    conversations,
    activeConversationId,
    messages,
    isStreaming,
    draftText,
    setDraftText,
    pendingImages,
    addPendingImages,
    removePendingImage,
    clearPendingImages,
    newChat,
    selectConversation,
    renameConversation,
    deleteConversation,
    saveChatToMemory,
    unpinChatFromMemory,
    sendPrompt,
    stopStreaming,
    activeTask,
    liveStatusText,
    liveThinkingText,
    tasks,
    taskFilter,
    setTaskFilter,
    schedules,
    refreshTasksAndSchedules,
    launchQuickTaskOrSchedule,
    cancelTask,
    cancelSchedule,
    deleteSchedule,
    pendingApproval,
    resolveApproval,
    memories,
    memoriesLoading,
    memoryFilter,
    setMemoryFilter,
    memoryError,
    loadMemories,
    addMemory,
    deleteMemory,
    resumeSavedChat,
    vaults,
    vaultsLoading,
    vaultBusyId,
    vaultPreview,
    vaultFilesById,
    vaultError,
    loadVaults,
    previewStudyVault,
    clearVaultPreview,
    approveAndAddVault,
    syncStudyVault,
    summarizeStudyVault,
    loadVaultFiles,
    deleteStudyVault,
    askVaultInChat,
    soulSettings,
    soulLoading,
    soulSaving,
    soulError,
    loadSoul,
    saveSoulSettings,
    mcpServers,
    mcpLoading,
    mcpToolsById,
    mcpToolsLoadingId,
    refreshMcpServers,
    loadMcpServerTools,
    disconnectMcpServer,
    voice,
    toasts,
    pushToast,
    dismissToast,
  };

  return <EuniceStoreContext.Provider value={value}>{children}</EuniceStoreContext.Provider>;
};

export function useEuniceStore(): EuniceStoreContextValue {
  const ctx = useContext(EuniceStoreContext);
  if (!ctx) {
    throw new Error('useEuniceStore must be used within EuniceStoreProvider');
  }
  return ctx;
}
