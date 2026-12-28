"""Typed Pydantic input and output contracts for unified OS actions."""
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator


def _require_non_empty(value: str, field_name: str = "Path") -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise ValueError(f"{field_name} must be a non-empty string.")
    return cleaned


# --- Telemetry & Process Schemas ---

class TelemetryInput(BaseModel):
    """Input contract for collecting laptop hardware & OS telemetry."""
    include_disk: bool = Field(default=True, description="Include root disk usage statistics.")


class ListProcessesInput(BaseModel):
    """Input contract for listing active laptop processes."""
    limit: int = Field(default=15, ge=1, le=100, description="Maximum number of processes to return.")
    sort_by: Literal["memory", "name"] = Field(default="memory", description="Field to sort processes by.")


class MemoryStats(BaseModel):
    """Grouped RAM telemetry."""
    total_gb: float
    used_gb: float
    available_gb: float
    percent: float


class BatteryStats(BaseModel):
    """Grouped battery telemetry."""
    present: bool
    percent: Optional[float] = None
    power_plugged: Optional[bool] = None


class DiskStats(BaseModel):
    """Grouped disk telemetry."""
    total_gb: float
    used_gb: float
    free_gb: float
    percent: float


class SystemTelemetry(BaseModel):
    """Complete typed hardware telemetry snapshot."""
    cpu_percent: float
    memory: MemoryStats
    battery: BatteryStats
    disk: Optional[DiskStats] = None


class ProcessInfo(BaseModel):
    """Single running process summary."""
    pid: int
    name: str
    memory_mb: float
    status: str


class ProcessListOutput(BaseModel):
    """Typed output for active process listing."""
    processes: List[ProcessInfo]
    total_running: int


# --- Filesystem Schemas ---

class ListFilesInput(BaseModel):
    """Input contract for listing directory contents."""
    path: str = Field(..., description="Directory path to list.")
    include_hidden: bool = Field(default=False, description="Include dotfiles and hidden entries.")

    @field_validator("path")
    @classmethod
    def validate_path_not_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Path")


class ReadFileInput(BaseModel):
    """Input contract for reading a text file."""
    path: str = Field(..., description="File path to read.")
    max_chars: int = Field(default=12000, ge=1, le=50000, description="Maximum characters to read.")

    @field_validator("path")
    @classmethod
    def validate_path_not_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Path")


class OcrImageInput(BaseModel):
    """Input contract for extracting text from a local image via offline RapidOCR."""
    path: str = Field(..., description="Local PNG/JPEG/WebP/BMP image path.")

    @field_validator("path")
    @classmethod
    def validate_ocr_path_not_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Path")


class WriteFileInput(BaseModel):
    """Input contract for writing a text file. Content is strictly required."""
    path: str = Field(..., description="Target file path to write.")
    content: str = Field(..., description="Text content to write to the file.")
    overwrite: bool = Field(default=True, description="Whether to overwrite if file already exists.")

    @field_validator("path")
    @classmethod
    def validate_path_not_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Path")


class DeleteFileInput(BaseModel):
    """Input contract for deleting a file or directory."""
    path: str = Field(..., description="Target file or directory path to delete.")
    recursive: bool = Field(default=False, description="Must be True to delete a non-empty directory.")

    @field_validator("path")
    @classmethod
    def validate_path_not_empty(cls, v: str) -> str:
        return _require_non_empty(v, "Path")


class FileEntry(BaseModel):
    """Single directory entry metadata."""
    name: str
    is_dir: bool
    size_bytes: int


class ListFilesOutput(BaseModel):
    """Typed output for directory listing."""
    path: str
    entries: List[FileEntry]
    total_count: int


class ReadFileOutput(BaseModel):
    """Typed output for file reading."""
    path: str
    content: str
    size_bytes: int
    truncated: bool


class WriteFileOutput(BaseModel):
    """Typed output for file writing."""
    path: str
    bytes_written: int


class DeleteFileOutput(BaseModel):
    """Typed output for file/directory deletion."""
    path: str
    deleted_type: str


# --- Shell Runner Schema ---

class RunCommandInput(BaseModel):
    """Input contract for guarded PowerShell/CMD execution."""
    command: str = Field(..., description="Shell command to execute.")
    shell: Literal["powershell", "cmd"] = Field(default="powershell", description="Target shell ('powershell' or 'cmd').")
    timeout_seconds: Optional[int] = Field(default=None, ge=1, le=120, description="Optional timeout cap in seconds.")

    @field_validator("command")
    @classmethod
    def validate_command(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned:
            raise ValueError("'command' must not be empty.")
        return cleaned


# --- Study Vault Schemas ---

class IndexStudyFolderInput(BaseModel):
    """Input contract for permission-gated study folder indexing."""
    path: str = Field(..., description="Approved folder path containing PDF/TXT/MD study docs.")
    name: Optional[str] = Field(default=None, description="Optional friendly vault label.")
    generate_summaries: bool = Field(default=False, description="Also generate per-file summaries now.")

    @field_validator("path")
    @classmethod
    def validate_study_path(cls, v: str) -> str:
        return _require_non_empty(v, "Path")


class QueryStudyVaultInput(BaseModel):
    """Input contract for querying an already-approved study vault."""
    vault_or_path: str = Field(..., description="Approved vault ID or folder path.")
    query: str = Field(..., description="Exam question, topic, or summary prompt.")
    mode: Literal["auto", "qa", "summary"] = Field(default="auto", description="Retrieval mode.")
    limit: int = Field(default=5, ge=1, le=10, description="Max chunks to retrieve.")

    @field_validator("vault_or_path")
    @classmethod
    def validate_vault_ref(cls, v: str) -> str:
        return _require_non_empty(v, "vault_or_path")

    @field_validator("query")
    @classmethod
    def validate_query_non_empty(cls, v: str) -> str:
        return _require_non_empty(v, "query")
