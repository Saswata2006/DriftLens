"""Application configuration settings for the DriftLens FastAPI backend."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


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
            for host in os.getenv(
                "DRIFTLENS_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]"
            ).split(",")
            if host.strip()
        ]
    )
    host: str = os.getenv("DRIFTLENS_HOST", "127.0.0.1")
    port: int = int(os.getenv("DRIFTLENS_PORT", "8000"))
