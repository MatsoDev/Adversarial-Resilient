"""Local history for authenticated batch predictions."""

from __future__ import annotations

import json
import os
import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime

HISTORY_LIMIT = 100
SCHEMA_VERSION = 1
_INITIAL_MIGRATION = "initial_batches_and_migrations"


class PredictionHistory:
    def __init__(self, path):
        self.path = path

    def _connect(self, *, readonly: bool = False):
        if os.name == "posix":
            info = self.path.lstat()
            if stat.S_ISLNK(info.st_mode):
                raise ValueError("Prediction history path must not be a symlink")
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Prediction history path must be a regular file")
            mode = stat.S_IMODE(info.st_mode)
            if mode & 0o077:
                if os.chmod in os.supports_follow_symlinks:
                    os.chmod(self.path, mode & ~0o077, follow_symlinks=False)
                elif hasattr(os, "fchmod") and hasattr(os, "O_NOFOLLOW"):
                    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
                    fd = os.open(self.path, flags)
                    try:
                        fd_info = os.fstat(fd)
                        if not stat.S_ISREG(fd_info.st_mode):
                            raise ValueError("Prediction history path must be a regular file")
                        fd_mode = stat.S_IMODE(fd_info.st_mode)
                        if fd_mode & 0o077:
                            os.fchmod(fd, fd_mode & ~0o077)
                    finally:
                        os.close(fd)
                else:
                    raise ValueError(
                        "Cannot safely tighten prediction history permissions without "
                        "follow_symlinks=False"
                    )
        # Create files only through the private creation path in append().
        mode_flag = "ro" if readonly else "rw"
        return sqlite3.connect(f"{self.path.resolve().as_uri()}?mode={mode_flag}", uri=True)

    @staticmethod
    def _ensure_schema(db: sqlite3.Connection) -> None:
        db.execute(
            "CREATE TABLE IF NOT EXISTS batches "
            "(id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
        )
        applied = db.execute(
            "SELECT 1 FROM schema_migrations WHERE version = ?", (SCHEMA_VERSION,)
        ).fetchone()
        if not applied:
            db.execute(
                "INSERT INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
                (SCHEMA_VERSION, _INITIAL_MIGRATION, datetime.now(UTC).isoformat()),
            )

    def migrate(self) -> int:
        """Idempotently create or upgrade schema tables without losing existing rows."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.path.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
        with closing(self._connect()) as db, db:
            self._ensure_schema(db)
            row = db.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
            return int(row[0]) if row else 0

    def _regular_exists(self) -> bool:
        try:
            info = self.path.lstat()
        except FileNotFoundError:
            return False
        if os.name == "posix" and stat.S_ISLNK(info.st_mode):
            raise ValueError("Prediction history path must not be a symlink")
        if os.name == "posix" and not stat.S_ISREG(info.st_mode):
            raise ValueError("Prediction history path must be a regular file")
        return True

    def schema_version(self) -> int:
        """Return the highest applied migration version, or 0 if not yet initialized."""
        if not self._regular_exists():
            return 0
        with closing(self._connect()) as db:
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
            ).fetchone()
            if not exists:
                return 0
            row = db.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()
            return int(row[0]) if row else 0

    def append(
        self,
        result,
        representation,
        *,
        detector_status=None,
        detector_version=None,
        detector_score=None,
        detector_threshold=None,
        detector_flag=None,
        sanitizer_version=None,
    ):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.path.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
        entry = {
            "recorded_at": datetime.now(UTC).isoformat(),
            "representation": representation,
            "model_version": result["model_version"],
            "preprocessing_id": result["preprocessing_id"],
            "feature_schema_sha256": result["feature_schema_sha256"],
            "threshold": result["threshold"],
            "detector_status": detector_status,
            "predictions": result["predictions"],
        }
        optional_fields = {
            "detector_version": detector_version,
            "detector_score": detector_score,
            "detector_threshold": detector_threshold,
            "detector_flag": detector_flag,
            "sanitizer_version": sanitizer_version,
        }
        for key, value in optional_fields.items():
            if value is not None:
                entry[key] = value
        with closing(self._connect()) as db, db:
            self._ensure_schema(db)
            cursor = db.execute("INSERT INTO batches(payload) VALUES (?)", (json.dumps(entry),))
            db.execute(
                "DELETE FROM batches WHERE id <= (SELECT max(id) FROM batches) - ?",
                (HISTORY_LIMIT,),
            )
            return {"batch_id": cursor.lastrowid, **entry}

    def list(self):
        if not self._regular_exists():
            return []
        with closing(self._connect()) as db:
            # A first writer may have opened the file and still be creating the table.
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'batches'"
            ).fetchone()
            if not exists:
                return []
            has_migrations = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'schema_migrations'"
            ).fetchone()
            if not has_migrations:
                with db:
                    self._ensure_schema(db)
            rows = db.execute(
                "SELECT id, payload FROM batches ORDER BY id DESC LIMIT ?", (HISTORY_LIMIT,)
            ).fetchall()
        return [{"batch_id": batch_id, **json.loads(payload)} for batch_id, payload in rows]

    def query(
        self,
        *,
        limit: int = HISTORY_LIMIT,
        offset: int = 0,
        model_version: str | None = None,
        detector_flag: bool | None = None,
    ) -> tuple[list[dict], int]:
        """Return ``(page, total)`` matching optional filters, newest first."""
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= HISTORY_LIMIT:
            raise ValueError(f"limit must be an integer between 1 and {HISTORY_LIMIT}")
        if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
            raise ValueError("offset must be a non-negative integer")
        if detector_flag is not None and not isinstance(detector_flag, bool):
            raise ValueError("detector_flag must be a boolean or None")
        all_batches = self.list()
        filtered: list[dict] = []
        for batch in all_batches:
            if model_version is not None and batch.get("model_version") != model_version:
                continue
            # Absent/None detector_flag never matches False (unavailable != clean).
            if detector_flag is not None and batch.get("detector_flag") is not detector_flag:
                continue
            filtered.append(batch)
        total = len(filtered)
        return filtered[offset : offset + limit], total
