"""System metrics collector using psutil and the Windows PDH CPU utility counter."""

from __future__ import annotations

import platform
import time
import ctypes
from dataclasses import dataclass
from typing import Any

import psutil


class _PdhCounterValueUnion(ctypes.Union):
    _fields_ = [
        ("long_value", ctypes.c_long),
        ("ulong_value", ctypes.c_ulong),
        ("large_value", ctypes.c_longlong),
        ("double_value", ctypes.c_double),
        ("string_value", ctypes.c_wchar_p),
    ]


class _PdhCounterValue(ctypes.Structure):
    _fields_ = [
        ("status", ctypes.c_ulong),
        ("value", _PdhCounterValueUnion),
    ]


class _WindowsCpuUtilityCounter:
    """Read the Windows CPU utility counter used by Task Manager."""

    PDH_FMT_DOUBLE = 0x00000200
    PDH_CSTATUS_VALID_DATA = 0
    PDH_CSTATUS_NEW_DATA = 1

    def __init__(self) -> None:
        self._pdh = ctypes.WinDLL("pdh")
        self._query = ctypes.c_void_p()
        self._counter = ctypes.c_void_p()
        self._configure_functions()

        status = self._pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query))
        if status != 0:
            raise OSError(f"PdhOpenQueryW failed with status 0x{status:08X}")

        status = self._pdh.PdhAddEnglishCounterW(
            self._query,
            r"\Processor Information(_Total)\% Processor Utility",
            0,
            ctypes.byref(self._counter),
        )
        if status != 0:
            self.close()
            raise OSError(f"PdhAddEnglishCounterW failed with status 0x{status:08X}")

        try:
            self._collect()
        except OSError:
            self.close()
            raise

    def _configure_functions(self) -> None:
        self._pdh.PdhOpenQueryW.argtypes = [
            ctypes.c_wchar_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._pdh.PdhOpenQueryW.restype = ctypes.c_ulong
        self._pdh.PdhAddEnglishCounterW.argtypes = [
            ctypes.c_void_p,
            ctypes.c_wchar_p,
            ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        self._pdh.PdhAddEnglishCounterW.restype = ctypes.c_ulong
        self._pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
        self._pdh.PdhCollectQueryData.restype = ctypes.c_ulong
        self._pdh.PdhGetFormattedCounterValue.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_ulong),
            ctypes.POINTER(_PdhCounterValue),
        ]
        self._pdh.PdhGetFormattedCounterValue.restype = ctypes.c_ulong
        self._pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]
        self._pdh.PdhCloseQuery.restype = ctypes.c_ulong

    def _collect(self) -> None:
        status = self._pdh.PdhCollectQueryData(self._query)
        if status != 0:
            raise OSError(f"PdhCollectQueryData failed with status 0x{status:08X}")

    def read_percent(self) -> float:
        self._collect()
        value = _PdhCounterValue()
        value_type = ctypes.c_ulong()
        status = self._pdh.PdhGetFormattedCounterValue(
            self._counter,
            self.PDH_FMT_DOUBLE,
            ctypes.byref(value_type),
            ctypes.byref(value),
        )
        if status != 0:
            raise OSError(
                f"PdhGetFormattedCounterValue failed with status 0x{status:08X}"
            )
        if value.status not in (self.PDH_CSTATUS_VALID_DATA, self.PDH_CSTATUS_NEW_DATA):
            raise OSError(
                "Windows CPU utility counter returned invalid data "
                f"(status 0x{value.status:08X})"
            )
        return value.value.double_value

    def close(self) -> None:
        if self._query:
            status = self._pdh.PdhCloseQuery(self._query)
            if status != 0:
                raise OSError(f"PdhCloseQuery failed with status 0x{status:08X}")
        self._query = ctypes.c_void_p()


@dataclass
class MetricsSample:
    """A single point-in-time system sample."""

    cpu_percent: float
    memory_total: int
    memory_available: int
    memory_percent: float
    disk_total: int
    disk_used: int
    disk_percent: float
    network_sent: int
    network_recv: int
    network_sent_rate: float
    network_recv_rate: float
    uptime_seconds: float
    process_count: int
    cpu_count: int
    platform_name: str
    top_processes: list[dict[str, Any]]


class Collector:
    """Collects system telemetry at a configured interval.

    Designed to be non-blocking: each collect() call is a fast snapshot.

    Process CPU percentages are normalised by CPU count to use a system-wide
    0-100% scale. On Windows, the system gauge uses processor utility to match
    Task Manager, while per-process values remain psutil CPU-time percentages.
    """

    latest_sample: "MetricsSample | None" = None

    def __init__(self, sample_interval_seconds: int = 5, redact_process_names: bool = False) -> None:
        self.sample_interval_seconds = sample_interval_seconds
        self.redact_process_names = redact_process_names
        self._last_net: dict[str, int] | None = None
        self._last_time: float | None = None
        self._boot_time = psutil.boot_time()
        self._cpu_count = psutil.cpu_count(logical=True) or 1
        self._windows_cpu_counter = (
            _WindowsCpuUtilityCounter() if platform.system() == "Windows" else None
        )
        if self._windows_cpu_counter is None:
            # Prime system CPU counter so the first collect() returns a real value.
            psutil.cpu_percent(interval=None)

    def collect(self) -> MetricsSample:
        """Take one snapshot of current system metrics."""

        # Windows Task Manager reports processor utility; psutil's Windows
        # percentage reports processor time, which can be substantially lower.
        if self._windows_cpu_counter is not None:
            cpu_percent = self._windows_cpu_counter.read_percent()
        else:
            # interval=None measures average usage since the previous sample.
            cpu_percent = psutil.cpu_percent(interval=None)
        cpu_percent = max(0.0, min(cpu_percent, 100.0))

        # Memory
        mem = psutil.virtual_memory()

        # Disk (primary partition)
        disk = psutil.disk_usage("/")

        # Network
        net = psutil.net_io_counters()
        now = time.time()
        network_sent = net.bytes_sent
        network_recv = net.bytes_recv
        elapsed = now - self._last_time if self._last_time is not None else 0
        if self._last_net is None or elapsed <= 0:
            network_sent_rate = 0.0
            network_recv_rate = 0.0
        else:
            network_sent_rate = max(0, net.bytes_sent - self._last_net["sent"]) / elapsed
            network_recv_rate = max(0, net.bytes_recv - self._last_net["recv"]) / elapsed
        self._last_net = {"sent": net.bytes_sent, "recv": net.bytes_recv}
        self._last_time = now

        uptime = now - self._boot_time

        # Processes — normalise per-core CPU % to system-wide %
        procs: list[dict[str, Any]] = []
        try:
            for p in psutil.process_iter():
                try:
                    with p.oneshot():
                        pid = p.pid
                        if pid == 0:
                            continue  # System Idle Process
                        name = "Process" if self.redact_process_names else (p.name() or "")
                        raw_cpu = p.cpu_percent(interval=None) or 0.0
                        p_mem = p.memory_info()
                        memory_bytes = p_mem.rss if p_mem else 0
                        memory_percent = p.memory_percent() or 0.0

                        procs.append(
                            {
                                "pid": pid,
                                "name": name,
                                "cpu_percent": round(raw_cpu / self._cpu_count, 2),
                                "memory_bytes": memory_bytes,
                                "memory_percent": memory_percent,
                            }
                        )
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
        except psutil.Error:
            procs = []

        top = sorted(procs, key=lambda x: x["cpu_percent"], reverse=True)[:10]

        sample = MetricsSample(
            cpu_percent=cpu_percent,
            memory_total=mem.total,
            memory_available=mem.available,
            memory_percent=mem.percent,
            disk_total=disk.total,
            disk_used=disk.used,
            disk_percent=disk.percent,
            network_sent=network_sent,
            network_recv=network_recv,
            network_sent_rate=network_sent_rate,
            network_recv_rate=network_recv_rate,
            uptime_seconds=uptime,
            process_count=len(procs),
            cpu_count=self._cpu_count,
            platform_name=platform.platform(),
            top_processes=top,
        )
        Collector.latest_sample = sample
        return sample

    def close(self) -> None:
        """Release platform-specific metric handles."""
        if self._windows_cpu_counter is not None:
            self._windows_cpu_counter.close()

    def to_dict(self, sample: MetricsSample) -> dict[str, Any]:
        return {
            "cpu_percent": sample.cpu_percent,
            "cpu_count": sample.cpu_count,
            "memory_total": sample.memory_total,
            "memory_available": sample.memory_available,
            "memory_percent": sample.memory_percent,
            "disk_total": sample.disk_total,
            "disk_used": sample.disk_used,
            "disk_percent": sample.disk_percent,
            "network_sent": sample.network_sent,
            "network_recv": sample.network_recv,
            "network_sent_rate": sample.network_sent_rate,
            "network_recv_rate": sample.network_recv_rate,
            "uptime_seconds": sample.uptime_seconds,
            "process_count": sample.process_count,
            "platform": sample.platform_name,
            "top_processes": sample.top_processes,
        }
