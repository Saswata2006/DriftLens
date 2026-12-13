"""Thread-safe, single-process DuckDB connection and transaction manager.

Deployment Constraint:
    DuckDB uses file-level locking and is designed for single-process write
    access. Run the API with a single worker process (e.g. ``uvicorn --workers 1``).
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

import duckdb

from backend.app.core.exceptions import StorageError


class DatabaseManager:
    """Serialized, transaction-safe DuckDB manager for single-process deployment."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn: duckdb.DuckDBPyConnection | None = None

    @property
    def db_path(self) -> str:
        """Return configured DuckDB database path."""
        return self._db_path

    def _get_connection(self) -> duckdb.DuckDBPyConnection:
        if self._conn is None:
            try:
                self._conn = duckdb.connect(self._db_path)
            except duckdb.Error as exc:
                raise StorageError(f"Failed to connect to DuckDB: {exc}") from exc
        return self._conn

    @contextmanager
    def transaction(self) -> Iterator[duckdb.DuckDBPyConnection]:
        """Execute operations inside an explicit, serialized DuckDB transaction."""
        with self._lock:
            conn = self._get_connection()
            try:
                conn.execute("BEGIN TRANSACTION")
                yield conn
                conn.execute("COMMIT")
            except StorageError:
                with suppress(duckdb.Error):
                    conn.execute("ROLLBACK")
                raise
            except Exception as exc:
                with suppress(duckdb.Error):
                    conn.execute("ROLLBACK")
                raise StorageError(f"Database transaction failed: {exc}") from exc

    @contextmanager
    def read_connection(self) -> Iterator[duckdb.DuckDBPyConnection]:
        """Provide serialized read access to DuckDB."""
        with self._lock:
            conn = self._get_connection()
            try:
                yield conn
            except StorageError:
                raise
            except duckdb.Error as exc:
                raise StorageError(f"Database read failed: {exc}") from exc

    def ping(self) -> bool:
        """Return True if DuckDB responds to a simple health query."""
        with self.read_connection() as conn:
            row = conn.execute("SELECT 1").fetchone()
            return bool(row and row[0] == 1)

    def close(self) -> None:
        """Close the underlying DuckDB connection cleanly."""
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
