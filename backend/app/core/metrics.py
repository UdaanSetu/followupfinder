"""Lightweight, zero-dependency Prometheus metrics collector (HTTP + CPU/RAM/FDs)."""

from __future__ import annotations

import gc
import os
import resource
import threading
import time
from collections import defaultdict
from pathlib import Path
from threading import Lock
from typing import Any

_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def _escape_label(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def collect_process_metrics() -> dict[str, Any]:
    """Read CPU seconds, RSS/virtual memory bytes, open FDs, and Python threads."""
    usage = resource.getrusage(resource.RUSAGE_SELF)
    cpu_seconds = round(float(usage.ru_utime + usage.ru_stime), 6)

    rss_bytes = int(usage.ru_maxrss * 1024)
    vm_bytes = rss_bytes
    proc_status = Path("/proc/self/status")
    if proc_status.is_file():
        try:
            for line in proc_status.read_text().splitlines():
                if line.startswith("VmRSS:"):
                    rss_bytes = int(line.split()[1]) * 1024
                elif line.startswith("VmSize:"):
                    vm_bytes = int(line.split()[1]) * 1024
        except Exception:
            pass

    open_fds = 0
    fd_dir = Path("/proc/self/fd")
    if fd_dir.is_dir():
        try:
            open_fds = len(os.listdir(fd_dir))
        except Exception:
            open_fds = 0

    return {
        "cpu_seconds_total": cpu_seconds,
        "memory_rss_bytes": rss_bytes,
        "memory_rss_mb": round(rss_bytes / (1024 * 1024), 2),
        "memory_virtual_bytes": vm_bytes,
        "open_fds": open_fds,
        "threads": threading.active_count(),
        "gc_counts": list(gc.get_count()),
    }


class MetricsRegistry:
    """Thread-safe Prometheus 0.0.4 text format metrics registry."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._start_time = time.time()
        self._in_progress = 0
        self._request_counts: dict[tuple[str, str, int], int] = defaultdict(int)
        self._duration_sums: dict[tuple[str, str], float] = defaultdict(float)
        self._duration_totals: dict[tuple[str, str], int] = defaultdict(int)
        self._duration_buckets: dict[tuple[str, str, float], int] = defaultdict(int)

    def inc_in_progress(self) -> None:
        with self._lock:
            self._in_progress += 1

    def dec_in_progress(self) -> None:
        with self._lock:
            self._in_progress = max(0, self._in_progress - 1)

    def observe_request(self, method: str, path: str, status_code: int, duration_seconds: float) -> None:
        with self._lock:
            self._request_counts[(method, path, status_code)] += 1
            self._duration_sums[(method, path)] += duration_seconds
            self._duration_totals[(method, path)] += 1
            for bound in _BUCKETS:
                if duration_seconds <= bound:
                    self._duration_buckets[(method, path, bound)] += 1

    def uptime_seconds(self) -> float:
        return round(max(0.0, time.time() - self._start_time), 3)

    def render_prometheus(self, app_name: str, app_version: str) -> str:
        proc = collect_process_metrics()
        lines: list[str] = [
            "# HELP followupfinder_app_info Build and application metadata.",
            "# TYPE followupfinder_app_info gauge",
            f'followupfinder_app_info{{app="{_escape_label(app_name)}",version="{_escape_label(app_version)}"}} 1',
            "# HELP followupfinder_process_uptime_seconds Backend process uptime in seconds.",
            "# TYPE followupfinder_process_uptime_seconds gauge",
            f"followupfinder_process_uptime_seconds {self.uptime_seconds():.3f}",
            "# HELP process_cpu_seconds_total Total user and system CPU time spent in seconds.",
            "# TYPE process_cpu_seconds_total counter",
            f"process_cpu_seconds_total {proc['cpu_seconds_total']}",
            "# HELP process_resident_memory_bytes Resident memory size in bytes.",
            "# TYPE process_resident_memory_bytes gauge",
            f"process_resident_memory_bytes {proc['memory_rss_bytes']}",
            "# HELP process_virtual_memory_bytes Virtual memory size in bytes.",
            "# TYPE process_virtual_memory_bytes gauge",
            f"process_virtual_memory_bytes {proc['memory_virtual_bytes']}",
            "# HELP process_open_fds Number of open file descriptors.",
            "# TYPE process_open_fds gauge",
            f"process_open_fds {proc['open_fds']}",
            "# HELP python_threads Active Python threads.",
            "# TYPE python_threads gauge",
            f"python_threads {proc['threads']}",
        ]

        with self._lock:
            lines.extend(
                [
                    "# HELP followupfinder_http_requests_in_progress Active HTTP requests.",
                    "# TYPE followupfinder_http_requests_in_progress gauge",
                    f"followupfinder_http_requests_in_progress {self._in_progress}",
                    "# HELP followupfinder_http_requests_total Total HTTP requests handled.",
                    "# TYPE followupfinder_http_requests_total counter",
                ]
            )
            for (method, path, status), count in sorted(self._request_counts.items()):
                lines.append(
                    f'followupfinder_http_requests_total{{method="{_escape_label(method)}",'
                    f'path="{_escape_label(path)}",status="{status}"}} {count}'
                )

            lines.extend(
                [
                    "# HELP followupfinder_http_request_duration_seconds HTTP request latency.",
                    "# TYPE followupfinder_http_request_duration_seconds histogram",
                ]
            )
            for (method, path), total in sorted(self._duration_totals.items()):
                m = _escape_label(method)
                p = _escape_label(path)
                for bound in _BUCKETS:
                    b_count = self._duration_buckets.get((method, path, bound), 0)
                    lines.append(
                        f'followupfinder_http_request_duration_seconds_bucket{{method="{m}",path="{p}",le="{bound}"}} {b_count}'
                    )
                lines.append(
                    f'followupfinder_http_request_duration_seconds_bucket{{method="{m}",path="{p}",le="+Inf"}} {total}'
                )
                lines.append(
                    f'followupfinder_http_request_duration_seconds_sum{{method="{m}",path="{p}"}} {self._duration_sums[(method, path)]:.6f}'
                )
                lines.append(
                    f'followupfinder_http_request_duration_seconds_count{{method="{m}",path="{p}"}} {total}'
                )

        return "\n".join(lines) + "\n"


metrics_registry = MetricsRegistry()
