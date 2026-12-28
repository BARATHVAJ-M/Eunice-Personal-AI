-- EUNICE SQLite Database Schema
CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    model_name TEXT NOT NULL,
    is_pinned INTEGER NOT NULL DEFAULT 0,
    expires_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    message_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    model_name TEXT,
    timestamp REAL NOT NULL,
    metadata_json TEXT DEFAULT '{}',
    FOREIGN KEY(conversation_id) REFERENCES conversations(conversation_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tasks (
    task_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    user_goal TEXT NOT NULL,
    model_name TEXT NOT NULL,
    status TEXT NOT NULL,
    result_summary TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS task_steps (
    step_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    order_num INTEGER NOT NULL,
    description TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    action_name TEXT NOT NULL,
    parameters_json TEXT DEFAULT '{}',
    risk_level TEXT NOT NULL,
    status TEXT NOT NULL,
    dependencies_json TEXT DEFAULT '[]',
    output_text TEXT,
    error_text TEXT,
    started_at REAL,
    completed_at REAL,
    FOREIGN KEY(task_id) REFERENCES tasks(task_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
    task_id TEXT,
    step_id TEXT,
    action_type TEXT NOT NULL,
    command_details TEXT,
    risk_level TEXT NOT NULL,
    user_approved INTEGER NOT NULL,
    timestamp REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS scheduled_jobs (
    job_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    title TEXT NOT NULL,
    goal_text TEXT NOT NULL,
    model_name TEXT NOT NULL,
    steps_json TEXT DEFAULT '[]',
    run_at REAL NOT NULL,
    status TEXT NOT NULL,
    pre_approved INTEGER NOT NULL DEFAULT 0,
    highest_risk TEXT NOT NULL DEFAULT 'SAFE',
    result_summary TEXT,
    error_text TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    executed_at REAL
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS vector_documents (
    doc_id TEXT PRIMARY KEY,
    text TEXT NOT NULL,
    embedding_json TEXT NOT NULL DEFAULT '[]',
    embedding_blob BLOB,
    metadata_json TEXT DEFAULT '{}',
    category TEXT,
    vault_id TEXT,
    file_id TEXT,
    updated_at REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS study_vaults (
    vault_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    root_path TEXT NOT NULL UNIQUE,
    approved_by_user INTEGER NOT NULL DEFAULT 1,
    read_only INTEGER NOT NULL DEFAULT 1,
    max_files INTEGER NOT NULL DEFAULT 25,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    last_indexed_at REAL
);

CREATE TABLE IF NOT EXISTS study_files (
    file_id TEXT PRIMARY KEY,
    vault_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    page_count INTEGER NOT NULL DEFAULT 0,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    warning_text TEXT,
    indexed_at REAL NOT NULL,
    FOREIGN KEY(vault_id) REFERENCES study_vaults(vault_id) ON DELETE CASCADE,
    UNIQUE(vault_id, relative_path)
);

CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conversation_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_conversations_pinned_updated ON conversations(is_pinned DESC, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_conversations_expiry ON conversations(expires_at) WHERE is_pinned = 0 AND expires_at IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_tasks_updated ON tasks(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_tasks_conv ON tasks(conversation_id);
CREATE INDEX IF NOT EXISTS idx_steps_task ON task_steps(task_id);
CREATE INDEX IF NOT EXISTS idx_audit_task_ts ON audit_logs(task_id, timestamp ASC);
CREATE INDEX IF NOT EXISTS idx_scheduled_jobs_due ON scheduled_jobs(status, run_at);
CREATE INDEX IF NOT EXISTS idx_study_files_vault ON study_files(vault_id);
CREATE INDEX IF NOT EXISTS idx_vec_category_updated ON vector_documents(category, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_vec_vault_file ON vector_documents(vault_id, file_id);
