#!/usr/bin/env python3
"""
PikVaidya AI — Database Backup & Restore Utility
================================================
Creates verified SQLite binary backups (sqlite3.Connection.backup) or
PostgreSQL logical dumps (pg_dump / pg_restore) and supports restore testing.
"""

import argparse
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path


def backup_sqlite(db_path: Path, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(db_path)) as src, sqlite3.connect(str(out_path)) as dst:
        src.backup(dst)
    return out_path


def restore_sqlite(backup_path: Path, target_path: Path) -> Path:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(str(backup_path)) as src, sqlite3.connect(str(target_path)) as dst:
        src.backup(dst)
    return target_path


def backup_postgres(database_url: str, out_path: Path) -> Path:
    pg_dump = shutil.which("pg_dump")
    if not pg_dump:
        raise RuntimeError("pg_dump executable not found on PATH.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    clean_url = database_url.replace("postgresql+psycopg://", "postgresql://")
    subprocess.run([pg_dump, "-Fc", "-f", str(out_path), clean_url], check=True)
    return out_path


def restore_postgres(database_url: str, backup_path: Path) -> None:
    pg_restore = shutil.which("pg_restore")
    if not pg_restore:
        raise RuntimeError("pg_restore executable not found on PATH.")
    clean_url = database_url.replace("postgresql+psycopg://", "postgresql://")
    subprocess.run([pg_restore, "--clean", "--if-exists", "-d", clean_url, str(backup_path)], check=True)


def main():
    parser = argparse.ArgumentParser(description="PikVaidya AI DB Backup & Restore")
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("--sqlite-path", type=Path, default=Path("pikvaidya.db"))
    parser.add_argument("--database-url", type=str, default=None)
    parser.add_argument("--file", type=Path, required=False)
    args = parser.parse_args()

    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    if args.database_url and args.database_url.startswith("postgresql"):
        backup_file = args.file or Path("backups") / f"pikvaidya_{ts}.dump"
        if args.action == "backup":
            res = backup_postgres(args.database_url, backup_file)
            print(f"PostgreSQL backup written: {res} ({res.stat().st_size} bytes)")
        else:
            if not args.file or not args.file.exists():
                raise SystemExit("Provide an existing --file to restore.")
            restore_postgres(args.database_url, args.file)
            print("PostgreSQL database restored.")
        return

    backup_file = args.file or Path("backups") / f"pikvaidya_{ts}.sqlite"

    if args.action == "backup":
        res = backup_sqlite(args.sqlite_path, backup_file)
        print(f"Backup written: {res} ({res.stat().st_size} bytes)")
    else:
        if not args.file or not args.file.exists():
            raise SystemExit("Provide an existing --file to restore.")
        res = restore_sqlite(args.file, args.sqlite_path)
        print(f"Database restored to: {res}")


if __name__ == "__main__":
    main()
