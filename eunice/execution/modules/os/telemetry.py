"""Pure OS telemetry collection functions using single-group snapshots."""
import os
from typing import Any, Dict, List
import psutil

from .schemas import (
    BatteryStats,
    DiskStats,
    ListProcessesInput,
    MemoryStats,
    ProcessInfo,
    ProcessListOutput,
    SystemTelemetry,
    TelemetryInput,
)

_BYTES_PER_GB = 1024 ** 3
_BYTES_PER_MB = 1024 ** 2


def collect_telemetry(params: TelemetryInput) -> Dict[str, Any]:
    """Captures CPU, RAM, battery, and optional disk metrics in single grouped calls."""
    cpu_pct = float(psutil.cpu_percent(interval=0.1))

    vm = psutil.virtual_memory()
    memory = MemoryStats(
        total_gb=round(vm.total / _BYTES_PER_GB, 2),
        used_gb=round(vm.used / _BYTES_PER_GB, 2),
        available_gb=round(vm.available / _BYTES_PER_GB, 2),
        percent=float(vm.percent),
    )

    bat = psutil.sensors_battery()
    battery = BatteryStats(
        present=bat is not None,
        percent=round(float(bat.percent), 1) if bat is not None else None,
        power_plugged=bool(bat.power_plugged) if bat is not None else None,
    )

    disk = None
    if params.include_disk:
        root_drive = os.path.abspath(os.sep)
        du = psutil.disk_usage(root_drive)
        disk = DiskStats(
            total_gb=round(du.total / _BYTES_PER_GB, 2),
            used_gb=round(du.used / _BYTES_PER_GB, 2),
            free_gb=round(du.free / _BYTES_PER_GB, 2),
            percent=float(du.percent),
        )

    return SystemTelemetry(
        cpu_percent=cpu_pct,
        memory=memory,
        battery=battery,
        disk=disk,
    ).model_dump()


def collect_processes(params: ListProcessesInput) -> Dict[str, Any]:
    """Lists running processes safely with sorting and limit."""
    items: List[ProcessInfo] = []

    for proc in psutil.process_iter(["pid", "name", "memory_info", "status"]):
        try:
            info = proc.info
            mem_info = info.get("memory_info")
            mem_mb = round(mem_info.rss / _BYTES_PER_MB, 2) if mem_info else 0.0
            items.append(
                ProcessInfo(
                    pid=int(info["pid"]),
                    name=str(info.get("name") or "unknown"),
                    memory_mb=mem_mb,
                    status=str(info.get("status") or "unknown"),
                )
            )
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue

    total_running = len(items)
    if params.sort_by == "name":
        items.sort(key=lambda p: p.name.lower())
    else:
        items.sort(key=lambda p: p.memory_mb, reverse=True)

    return ProcessListOutput(
        processes=items[: params.limit],
        total_running=total_running,
    ).model_dump()
