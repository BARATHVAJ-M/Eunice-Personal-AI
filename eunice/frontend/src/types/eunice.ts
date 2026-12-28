export type ExecutionMode = 'auto' | 'chat' | 'task';
export type ActivePage =
  | 'chat'
  | 'tasks'
  | 'memories'
  | 'vaults'
  | 'integrations'
  | 'personality';
export type MemoryCategory = 'fact' | 'skill' | 'saved_chat';
export type MemoryFilter = 'all' | MemoryCategory;
export type TaskFilter = 'all' | 'active' | 'approval' | 'completed' | 'cancelled';

export interface Conversation {
  conversation_id: string;
  title: string;
  model_name?: string | null;
  is_pinned?: boolean | number;
  created_at?: number | null;
  updated_at?: number | null;
}

export interface ChatMessage {
  message_id: string;
  role: 'user' | 'assistant';
  content: string;
  images?: string[];
  timestamp?: number | null;
  created_at?: number | null;
  streaming?: boolean;
}

export interface PendingImage {
  id: string;
  previewUrl: string;
  base64: string;
  name: string;
}

export interface TaskStepAction {
  tool_name?: string;
  action?: string;
  parameters?: Record<string, unknown>;
}

export interface TaskStep {
  step_id?: string;
  order?: number;
  description?: string;
  title?: string;
  status?: string;
  risk_level?: string;
  risk_tier?: string;
  output?: unknown;
  error?: string | null;
  action?: TaskStepAction;
}

export interface TaskItem {
  task_id: string;
  user_goal?: string;
  goal?: string;
  status: string;
  conversation_id?: string;
  created_at?: number;
  updated_at?: number;
  steps?: TaskStep[];
  result_summary?: string | null;
  error?: string | null;
  live_status?: string | null;
}

export interface PendingApproval {
  request_id: string;
  task_id?: string;
  step_id?: string;
  step_title?: string;
  action_summary?: string;
  summary?: string;
  risk_level?: string;
  risk_tier?: string;
  command_details?: {
    tool_name?: string;
    action?: string;
    parameters?: Record<string, unknown>;
    protected_actions?: TaskStepAction[];
  };
  tool_name?: string;
  action?: string;
  parameters?: Record<string, unknown>;
  actions?: TaskStepAction[];
}

export interface ScheduledJob {
  job_id: string;
  title?: string;
  goal_text?: string;
  goal?: string;
  status: string;
  run_at?: number;
  created_at?: number;
  updated_at?: number;
  executed_at?: number | null;
  last_run_at?: number | null;
  result_summary?: string | null;
  error_text?: string | null;
  error?: string | null;
  highest_risk?: string;
  pre_approved?: boolean;
  steps?: TaskStep[];
}

export interface SchedulePreview {
  goal_text: string;
  model_name: string;
  run_at: number;
  steps: TaskStep[];
  highest_risk: string;
  requires_approval: boolean;
  confirmation_request?: PendingApproval | null;
}

export interface MemoryItem {
  doc_id: string;
  content: string;
  category: string;
  created_at?: number;
  updated_at?: number;
  metadata?: Record<string, unknown>;
}

export interface StudyVault {
  vault_id: string;
  name: string;
  root_path: string;
  file_count?: number;
  total_pages?: number;
  total_chunks?: number;
  chunk_count?: number;
  last_indexed_at?: number | null;
  last_synced_at?: number | null;
  status?: string;
}

export interface VaultPreviewFile {
  relative_path?: string;
  filename?: string;
  size_bytes?: number;
}

export interface VaultPreview {
  root_path: string;
  eligible_count?: number;
  file_count?: number;
  total_size_mb?: number;
  total_mb?: number;
  truncated?: boolean;
  warnings?: string[];
  files: VaultPreviewFile[];
}

export interface VaultFile {
  file_id?: string;
  relative_path?: string;
  filename?: string;
  size_bytes?: number;
  page_count?: number;
  chunk_count?: number;
  warning_text?: string | null;
  summary?: string | null;
  indexed_at?: number | null;
  status?: string;
}

export interface SoulDials {
  humor: number;
  honesty: number;
  bluntness: number;
  proactivity: number;
}

export interface SoulUserProfile {
  name: string;
  role: string;
  routine: string;
  ongoing_projects: string[];
  preferred_answer_format: string;
}

export interface SoulSettings {
  dials: SoulDials;
  user_profile: SoulUserProfile;
}

export interface McpToolSummary {
  name: string;
  description: string;
}

export interface McpServerItem {
  id: string;
  name: string;
  category: string;
  description: string;
  transport: string;
  auth_type: string;
  configured: boolean;
  connected: boolean;
  token_valid: boolean;
  enabled_in_registry: boolean;
  login_path: string;
  disconnect_path: string;
  redirect_uri?: string;
  scopes: string[];
  tools_count?: number | null;
  setup_hint?: string;
}

export interface HealthResponse {
  status: string;
  db_dialect: string;
  ollama_online: boolean;
  default_model: string;
  installed_models: string[];
  embedding_model: string;
}

export interface ToastNotification {
  id: string;
  type: 'info' | 'success' | 'warning' | 'error';
  message: string;
}

export interface SseFrame {
  type?: string;
  content?: string;
  message?: string;
  event_type?: string;
  task_id?: string;
  step_id?: string;
  payload?: Record<string, unknown>;
}
