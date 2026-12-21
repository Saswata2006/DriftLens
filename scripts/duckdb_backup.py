"""Offline backup verification and isolated recovery utility."""

from __future__ import annotations

import argparse
from pathlib import Path

from backend.storage.backup import create_backup, prune_backups, restore_backup, verify_backup
from backend.storage.database import DatabaseManager


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="Back up a stopped, offline database")
    backup.add_argument("database", type=Path)
    backup.add_argument("backup_root", type=Path)
    backup.add_argument("--max-bytes", type=int, default=1024 * 1024 * 1024)
    verify = commands.add_parser("verify", help="Verify artifact checksums")
    verify.add_argument("artifact", type=Path)
    restore = commands.add_parser("restore", help="Restore to a new isolated database path")
    restore.add_argument("artifact", type=Path)
    restore.add_argument("destination", type=Path)
    prune = commands.add_parser("prune", help="List expired backups; delete only with --confirm")
    prune.add_argument("backup_root", type=Path)
    prune.add_argument("--retention-days", type=int, required=True)
    prune.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    if args.command == "backup":
        if not args.database.is_file():
            parser.error("Database does not exist")
        db = DatabaseManager(args.database)
        try:
            print(create_backup(db, args.backup_root, max_bytes=args.max_bytes))
        finally:
            db.close()
    elif args.command == "verify":
        print(verify_backup(args.artifact))
    elif args.command == "restore":
        print(restore_backup(args.artifact, args.destination))
    else:
        for artifact in prune_backups(
            args.backup_root, retention_days=args.retention_days, confirm=args.confirm
        ):
            print(artifact)


if __name__ == "__main__":
    main()
