"""Unified OS Connector consolidating telemetry, filesystem, study vaults, and guarded shell."""
from typing import Any, Optional

from eunice.core.schemas.contracts import ExecutionResult, RiskLevel
from eunice.execution.core.base import ActionSpec, DeclarativeConnector
from eunice.foundation.config import settings
from . import filesystem, telemetry
from .schemas import (
    DeleteFileInput,
    IndexStudyFolderInput,
    ListFilesInput,
    ListProcessesInput,
    OcrImageInput,
    QueryStudyVaultInput,
    ReadFileInput,
    RunCommandInput,
    TelemetryInput,
    WriteFileInput,
)
from .shell_runner import ShellRunner


class OSConnector(DeclarativeConnector):
    """Unified local-machine connector: telemetry, processes, files, study vaults, and shell."""

    def __init__(self, vault_service: Optional[Any] = None):
        self._vault_service = vault_service
        super().__init__({
            "get_telemetry": ActionSpec(
                schema=TelemetryInput,
                handler=telemetry.collect_telemetry,
                risk_level=RiskLevel.SAFE,
                description="Inspects laptop CPU, RAM, battery, and disk usage in a single grouped snapshot.",
                is_async=False,
            ),
            "list_processes": ActionSpec(
                schema=ListProcessesInput,
                handler=telemetry.collect_processes,
                risk_level=RiskLevel.SAFE,
                description="Lists running applications sorted by memory usage or name.",
                is_async=False,
            ),
            "list_files": ActionSpec(
                schema=ListFilesInput,
                handler=filesystem.list_directory,
                risk_level=RiskLevel.SAFE,
                description="Lists files and folders in a directory.",
                is_async=False,
            ),
            "read_file": ActionSpec(
                schema=ReadFileInput,
                handler=filesystem.read_text_file,
                risk_level=RiskLevel.SAFE,
                description="Reads text content from a file.",
                is_async=False,
            ),
            "ocr_image": ActionSpec(
                schema=OcrImageInput,
                handler=filesystem.ocr_image_file,
                risk_level=RiskLevel.SAFE,
                description="Extracts text from a local screenshot or image file using offline OCR.",
                is_async=False,
            ),
            "write_file": ActionSpec(
                schema=WriteFileInput,
                handler=filesystem.write_text_file,
                risk_level=RiskLevel.ELEVATED,
                description="Creates or overwrites a text file.",
                is_async=False,
            ),
            "delete_file": ActionSpec(
                schema=DeleteFileInput,
                handler=filesystem.delete_target,
                risk_level=RiskLevel.CRITICAL,
                description="Deletes a file or directory.",
                is_async=False,
            ),
            "index_study_folder": ActionSpec(
                schema=IndexStudyFolderInput,
                handler=self._index_study_folder,
                risk_level=RiskLevel.CRITICAL,
                description=(
                    "Registers and read-only indexes a NEW unapproved study folder for the first time "
                    "(requires human approval; do NOT use for already-indexed Study Vaults)."
                ),
                is_async=True,
            ),
            "query_study_vault": ActionSpec(
                schema=QueryStudyVaultInput,
                handler=self._query_study_vault,
                risk_level=RiskLevel.SAFE,
                description=(
                    "Reads, summarizes, explains, or quizzes from an already-approved Study Vault; "
                    "returns document summaries and cited excerpts. Always use this to summarize or "
                    "answer questions about study PDFs."
                ),
                is_async=True,
            ),
            "run_command": ActionSpec(
                schema=RunCommandInput,
                handler=self._run_command,
                risk_level=RiskLevel.ELEVATED,
                description="Runs a Windows PowerShell or CMD command inside a strict timeout (requires human approval).",
                is_async=True,
            ),
        })

    def _resolve_vault_service(self) -> Any:
        if self._vault_service is not None:
            return self._vault_service
        from eunice.foundation.bootstrap.runtime import app_runtime

        if app_runtime.study_vault_service is None:
            raise RuntimeError("Study vault service is not initialized. Boot system first.")
        return app_runtime.study_vault_service

    async def _index_study_folder(self, params: IndexStudyFolderInput) -> Any:
        svc = self._resolve_vault_service()
        vault = await svc.register_vault(raw_path=params.path, name=params.name, source="task")
        sync_res = await svc.sync_vault(
            vault_id=vault["vault_id"],
            generate_summaries=params.generate_summaries,
        )
        result = {
            "vault_id": vault["vault_id"],
            "name": vault["name"],
            **sync_res,
        }
        if params.generate_summaries:
            sum_res = await svc.summarize_vault(vault_id=vault["vault_id"])
            result["summaries"] = sum_res.get("summaries", [])
        return result

    async def _query_study_vault(self, params: QueryStudyVaultInput) -> Any:
        svc = self._resolve_vault_service()
        return await svc.query_vault(
            vault_id_or_path=params.vault_or_path,
            query=params.query,
            mode=params.mode,
            limit=params.limit,
        )

    async def _run_command(self, params: RunCommandInput) -> ExecutionResult:
        max_timeout = max(1, int(settings.safety.max_terminal_timeout))
        eff_timeout = float(min(params.timeout_seconds or max_timeout, max_timeout))
        res = await ShellRunner.run_command(
            command=params.command,
            timeout=eff_timeout,
            shell=params.shell,
        )
        structured = {
            "command": params.command,
            "shell": params.shell,
            "exit_code": res.exit_code,
            "stdout": res.output or "",
        }
        return ExecutionResult(
            success=res.success,
            output=structured if res.success else None,
            error=res.error,
            exit_code=res.exit_code,
        )

    @property
    def name(self) -> str:
        return "os"

    @property
    def description(self) -> str:
        return (
            "Manages local laptop operations: hardware telemetry, processes, "
            "guarded filesystem read/write/delete, and PowerShell/CMD commands."
        )
