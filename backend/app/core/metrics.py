"""Bounded operational counters, separate from scientific monitoring reports."""

from __future__ import annotations

import threading
from collections import Counter


class OperationalMetrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._requests: Counter[tuple[str, str, int]] = Counter()
        self._analyses: Counter[str] = Counter()
        self._backups: Counter[str] = Counter()
        self._auth: Counter[str] = Counter()

    def request(self, endpoint: str, method: str, status: int) -> None:
        with self._lock:
            self._requests[(endpoint, method, status)] += 1

    def analysis(self, outcome: str) -> None:
        with self._lock:
            self._analyses[outcome] += 1

    def backup(self, outcome: str) -> None:
        with self._lock:
            self._backups[outcome] += 1

    def authentication(self, outcome: str) -> None:
        with self._lock:
            self._auth[outcome] += 1

    def snapshot(self, active_runs: int, max_concurrent_runs: int, database_ready: bool) -> dict:
        with self._lock:
            return {
                "requests": [
                    {"endpoint": route, "method": method, "status": status, "count": count}
                    for (route, method, status), count in sorted(self._requests.items())
                ],
                "analysis_outcomes": dict(self._analyses),
                "backup_outcomes": dict(self._backups),
                "authentication_outcomes": dict(self._auth),
                "active_monitoring_runs": active_runs,
                "max_concurrent_runs": max_concurrent_runs,
                "database_ready": database_ready,
            }
