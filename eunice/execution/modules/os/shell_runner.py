"""Safe PowerShell & CMD command runner with timeouts."""
import asyncio

from eunice.core.schemas.contracts import ExecutionResult


class ShellRunner:
    """Runs PowerShell/CMD commands with timeout limits and stdout/stderr capture."""

    @staticmethod
    async def run_command(command: str, timeout: float = 30.0, shell: str = "powershell") -> ExecutionResult:
        cmd_args = (
            ["powershell", "-NoProfile", "-Command", command]
            if shell == "powershell"
            else ["cmd.exe", "/c", command]
        )

        process = None
        try:
            process = await asyncio.create_subprocess_exec(
                *cmd_args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout)
            out_str = stdout.decode("utf-8", errors="ignore").strip()
            err_str = stderr.decode("utf-8", errors="ignore").strip()

            success = process.returncode == 0
            return ExecutionResult(
                success=success,
                output=out_str,
                error=err_str if not success else None,
                exit_code=process.returncode,
            )

        except asyncio.TimeoutError:
            if process is not None:
                try:
                    process.kill()
                    await process.wait()
                except Exception:
                    pass
            return ExecutionResult(
                success=False,
                error=f"Command timed out after {timeout} seconds",
                exit_code=-1,
            )
        except Exception as exc:
            return ExecutionResult(success=False, error=str(exc), exit_code=-1)
