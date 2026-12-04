from __future__ import annotations

import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path


BACKUP_PATTERN = "dz-media-*.sqlite3"


def backup_directory(database_path: Path) -> Path:
    return Path(database_path).expanduser().resolve().parent / "backups"


def _integrity_ok(path: Path) -> bool:
    with sqlite3.connect(str(path), timeout=30) as connection:
        result = connection.execute("PRAGMA integrity_check").fetchone()
    return bool(result and result[0] == "ok")


def create_database_backup(database_path: Path) -> Path:
    source_path = Path(database_path).expanduser().resolve()
    if not source_path.exists():
        raise FileNotFoundError("Database file does not exist")
    directory = backup_directory(source_path)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    filename = f"dz-media-{stamp}-{uuid.uuid4().hex[:8]}.sqlite3"
    destination_path = directory / filename
    try:
        with sqlite3.connect(str(source_path), timeout=30) as source:
            with sqlite3.connect(str(destination_path), timeout=30) as destination:
                source.backup(destination)
        if not _integrity_ok(destination_path):
            raise sqlite3.DatabaseError("Backup integrity check failed")
        return destination_path
    except Exception:
        destination_path.unlink(missing_ok=True)
        raise


def restore_database_backup(database_path: Path, backup_path: Path) -> None:
    target_path = Path(database_path).expanduser().resolve()
    source_path = Path(backup_path).expanduser().resolve()
    if not source_path.is_file() or not _integrity_ok(source_path):
        raise sqlite3.DatabaseError("Backup is missing or corrupt")
    if target_path == source_path:
        raise ValueError("Backup and active database paths must differ")
    with sqlite3.connect(str(source_path), timeout=30) as source:
        with sqlite3.connect(str(target_path), timeout=30) as destination:
            source.backup(destination)
