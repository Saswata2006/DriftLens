"""Consistent DuckDB export and isolated restore for the single-writer deployment."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from backend.storage.database import DatabaseManager

TABLES = ("models", "model_versions", "monitoring_runs", "run_metrics", "run_alerts")
BACKUP_NAME = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{8}$")


def _sql_path(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def _counts(conn: duckdb.DuckDBPyConnection) -> dict[str, int]:
    return {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in TABLES}


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_backup(db: DatabaseManager, backup_root: Path) -> Path:
    """Export while holding the database manager lock, blocking concurrent writes."""
    backup_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + secrets.token_hex(4)
    target = backup_root / name
    target.mkdir(mode=0o700)
    try:
        with db.read_connection() as conn:
            counts = _counts(conn)
            conn.execute(f"EXPORT DATABASE {_sql_path(target / 'export')}")
        files = sorted((target / "export").rglob("*"))
        checksums = {
            str(path.relative_to(target)): _digest(path) for path in files if path.is_file()
        }
        manifest = {
            "created_at": datetime.now(UTC).isoformat(),
            "counts": counts,
            "sha256": checksums,
        }
        (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        for path in files:
            if path.is_file():
                path.chmod(0o600)
            elif path.is_dir():
                path.chmod(0o700)
        (target / "manifest.json").chmod(0o600)
        return target
    except Exception:
        # A failed export is left in place for operator inspection and is not a valid backup.
        raise


def verify_backup(backup: Path) -> dict[str, int]:
    """Check manifest integrity and reject missing or altered export files."""
    manifest = json.loads((backup / "manifest.json").read_text())
    expected = manifest["sha256"]
    actual = {
        str(path.relative_to(backup)): _digest(path)
        for path in (backup / "export").rglob("*")
        if path.is_file()
    }
    if not expected or actual != expected:
        raise ValueError("Backup integrity verification failed")
    return manifest["counts"]


def restore_backup(backup: Path, destination: Path) -> dict[str, int]:
    """Import into an isolated temporary database, then publish to a new path only."""
    if destination.exists():
        raise FileExistsError(f"Restore destination already exists: {destination}")
    expected = verify_backup(backup)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="driftlens-recovery-", dir=destination.parent) as temp:
        staged = Path(temp) / "recovered.duckdb"
        conn = duckdb.connect(str(staged))
        try:
            conn.execute(f"IMPORT DATABASE {_sql_path(backup / 'export')}")
            actual = _counts(conn)
            if actual != expected:
                raise ValueError("Restored row counts do not match backup manifest")
            conn.execute("CHECKPOINT")
        finally:
            conn.close()
        if destination.exists():
            raise FileExistsError(f"Restore destination already exists: {destination}")
        os.rename(staged, destination)
    return actual


def expired_backups(backup_root: Path, *, retention_days: int) -> list[Path]:
    """List verified, expired artifacts; zero days disables retention cleanup."""
    if retention_days < 0:
        raise ValueError("Retention days must be nonnegative")
    if retention_days == 0 or not backup_root.exists():
        return []
    cutoff = datetime.now(UTC).timestamp() - retention_days * 86400
    expired = []
    for artifact in backup_root.iterdir():
        if (
            artifact.is_dir()
            and not artifact.is_symlink()
            and BACKUP_NAME.fullmatch(artifact.name)
            and artifact.stat().st_mtime < cutoff
        ):
            verify_backup(artifact)
            expired.append(artifact)
    return expired


def prune_backups(backup_root: Path, *, retention_days: int, confirm: bool = False) -> list[Path]:
    """Require explicit operator confirmation before deleting verified expired artifacts."""
    expired = expired_backups(backup_root, retention_days=retention_days)
    if confirm:
        for artifact in expired:
            shutil.rmtree(artifact)
    return expired
