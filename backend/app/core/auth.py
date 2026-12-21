"""Single-owner, process-local sessions and password verification."""

from __future__ import annotations

import secrets
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass

from argon2 import Type, extract_parameters
from pwdlib import PasswordHash

from backend.app.core.config import AppSettings

COOKIE_NAME = "driftlens_session"
MAX_RATE_LIMIT_ADDRESSES = 4096
_password_hash = PasswordHash.recommended()


@dataclass
class Session:
    csrf_token: str
    expires_at: float


class AuthManager:
    """Keep opaque sessions in one backend process; restart invalidates sessions."""

    def __init__(self, settings: AppSettings) -> None:
        if not settings.owner_username or not settings.owner_password_hash:
            raise RuntimeError("Owner authentication configuration is required")
        if any(
            limit <= 0
            for limit in (
                settings.session_ttl_seconds,
                settings.login_attempts_per_minute,
                settings.expensive_requests_per_minute,
                settings.max_sessions,
            )
        ):
            raise ValueError("Authentication limits must be positive")
        self._validate_password_hash(settings.owner_password_hash)
        self.settings = settings
        self._sessions: dict[str, Session] = {}
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._expensive: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow_login(self, client_ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if not self._admit_address(self._attempts, client_ip, now):
                return False
            attempts = self._attempts[client_ip]
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if len(attempts) >= self.settings.login_attempts_per_minute:
                return False
            attempts.append(now)
            return True

    @staticmethod
    def _validate_password_hash(encoded: str) -> None:
        if len(encoded) > 512 or not encoded.startswith("$argon2id$"):
            raise ValueError("Owner password must use a valid Argon2id hash")
        try:
            params = extract_parameters(encoded)
            if not (
                params.type is Type.ID
                and params.version == 19
                and 65536 <= params.memory_cost <= 262144
                and 3 <= params.time_cost <= 10
                and 1 <= params.parallelism <= 8
                and params.salt_len >= 16
                and params.hash_len >= 32
            ):
                raise ValueError("Argon2id hash parameters are outside supported limits")
            _password_hash.verify(secrets.token_urlsafe(32), encoded)
        except Exception as exc:
            raise ValueError("Owner password must use a valid Argon2id hash") from exc

    def authenticate(
        self, username: str, password: str, previous_token: str | None = None
    ) -> str | None:
        valid_password = _password_hash.verify(password, self.settings.owner_password_hash)
        if not (secrets.compare_digest(username, self.settings.owner_username) and valid_password):
            return None
        token = secrets.token_urlsafe(32)
        with self._lock:
            now = time.monotonic()
            if previous_token:
                self._sessions.pop(previous_token, None)
            self._sessions = {
                key: session for key, session in self._sessions.items() if session.expires_at > now
            }
            if len(self._sessions) >= self.settings.max_sessions:
                self._sessions.pop(next(iter(self._sessions)))
            self._sessions[token] = Session(
                csrf_token=secrets.token_urlsafe(32),
                expires_at=now + self.settings.session_ttl_seconds,
            )
        return token

    def allow_expensive(self, client_ip: str) -> bool:
        now = time.monotonic()
        with self._lock:
            if not self._admit_address(self._expensive, client_ip, now):
                return False
            attempts = self._expensive[client_ip]
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if len(attempts) >= self.settings.expensive_requests_per_minute:
                return False
            attempts.append(now)
            return True

    @staticmethod
    def _admit_address(buckets: dict[str, deque[float]], address: str, now: float) -> bool:
        if address in buckets:
            return True
        if len(buckets) < MAX_RATE_LIMIT_ADDRESSES:
            return True
        for key, attempts in list(buckets.items()):
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if not attempts:
                del buckets[key]
        return len(buckets) < MAX_RATE_LIMIT_ADDRESSES

    def session(self, token: str | None) -> Session | None:
        if not token:
            return None
        with self._lock:
            session = self._sessions.get(token)
            if session and session.expires_at <= time.monotonic():
                self._sessions.pop(token, None)
                return None
            return session

    def logout(self, token: str | None) -> None:
        if token:
            with self._lock:
                self._sessions.pop(token, None)
