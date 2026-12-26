"""Application configuration settings for the DriftLens FastAPI backend."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit


def _cookie_secure() -> bool:
    value = os.getenv("DRIFTLENS_COOKIE_SECURE", "true").lower()
    if value not in {"true", "false"}:
        raise ValueError("DRIFTLENS_COOKIE_SECURE must be true or false")
    return value == "true"


def validate_cors_origins(origins: list[str]) -> list[str]:
    """Allow exact loopback frontend origins only in this local deployment."""
    if not origins:
        raise ValueError("At least one local CORS origin is required")
    for origin in origins:
        try:
            parsed = urlsplit(origin)
            valid = (
                parsed.scheme in {"http", "https"}
                and parsed.hostname in {"localhost", "127.0.0.1", "::1"}
                and parsed.port != 0
                and not parsed.username
                and not parsed.password
                and not parsed.path
                and not parsed.query
                and not parsed.fragment
                and origin == parsed.geturl()
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("CORS origins must be exact local frontend origins")
    return origins


@dataclass(frozen=True)
class AppSettings:
    """Validated runtime settings for API, storage, upload limits, and concurrency."""

    db_path: Path = Path(os.getenv("DRIFTLENS_DB_PATH", "data/driftlens.duckdb"))
    data_dir: Path = Path(os.getenv("DRIFTLENS_DATA_DIR", "data"))
    max_file_size_bytes: int = int(
        os.getenv("DRIFTLENS_MAX_FILE_SIZE_BYTES", str(25 * 1024 * 1024))
    )
    max_combined_upload_bytes: int = int(
        os.getenv("DRIFTLENS_MAX_COMBINED_UPLOAD_BYTES", str(50 * 1024 * 1024))
    )
    max_request_body_bytes: int = int(
        os.getenv("DRIFTLENS_MAX_REQUEST_BODY_BYTES", str(52 * 1024 * 1024))
    )
    max_rows: int = int(os.getenv("DRIFTLENS_MAX_ROWS", "250000"))
    max_columns: int = int(os.getenv("DRIFTLENS_MAX_COLUMNS", "100"))
    max_field_size_chars: int = int(os.getenv("DRIFTLENS_MAX_FIELD_SIZE_CHARS", "131072"))
    max_cells: int = int(os.getenv("DRIFTLENS_MAX_CELLS", "2000000"))
    max_estimated_dataframe_bytes: int = int(
        os.getenv("DRIFTLENS_MAX_ESTIMATED_DATAFRAME_BYTES", str(256 * 1024 * 1024))
    )
    max_concurrent_runs: int = int(os.getenv("DRIFTLENS_MAX_CONCURRENT_RUNS", "1"))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            origin.strip()
            for origin in os.getenv(
                "DRIFTLENS_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
            ).split(",")
            if origin.strip()
        ]
    )
    allowed_hosts: list[str] = field(
        default_factory=lambda: [
            host.strip()
            for host in os.getenv("DRIFTLENS_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]").split(",")
            if host.strip()
        ]
    )
    host: str = os.getenv("DRIFTLENS_HOST", "127.0.0.1")
    port: int = int(os.getenv("DRIFTLENS_PORT", "8000"))
    owner_username: str = field(default_factory=lambda: os.getenv("DRIFTLENS_OWNER_USERNAME", ""))
    owner_password_hash: str = field(
        default_factory=lambda: os.getenv("DRIFTLENS_OWNER_PASSWORD_HASH", "")
    )
    session_ttl_seconds: int = int(os.getenv("DRIFTLENS_SESSION_TTL_SECONDS", "3600"))
    cookie_secure: bool = field(default_factory=_cookie_secure)
    login_attempts_per_minute: int = int(os.getenv("DRIFTLENS_LOGIN_ATTEMPTS_PER_MINUTE", "5"))
    expensive_requests_per_minute: int = int(
        os.getenv("DRIFTLENS_EXPENSIVE_REQUESTS_PER_MINUTE", "60")
    )
    upload_timeout_seconds: int = int(os.getenv("DRIFTLENS_UPLOAD_TIMEOUT_SECONDS", "120"))
    max_sessions: int = int(os.getenv("DRIFTLENS_MAX_SESSIONS", "16"))
    backup_dir: Path = Path(os.getenv("DRIFTLENS_BACKUP_DIR", "data/backups"))
    backup_retention_days: int = int(os.getenv("DRIFTLENS_BACKUP_RETENTION_DAYS", "0"))
    max_backup_bytes: int = int(os.getenv("DRIFTLENS_MAX_BACKUP_BYTES", str(1024 * 1024 * 1024)))
