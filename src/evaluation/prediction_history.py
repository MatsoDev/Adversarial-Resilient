"""Local history for authenticated batch predictions."""

import json
import os
import sqlite3
import stat
from contextlib import closing
from datetime import UTC, datetime

HISTORY_LIMIT = 100


class PredictionHistory:
    def __init__(self, path):
        self.path = path

    def _connect(self):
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
        return sqlite3.connect(f"{self.path.resolve().as_uri()}?mode=rw", uri=True)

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
            db.execute(
                "CREATE TABLE IF NOT EXISTS batches (id INTEGER PRIMARY KEY AUTOINCREMENT, payload TEXT NOT NULL)"
            )
            cursor = db.execute("INSERT INTO batches(payload) VALUES (?)", (json.dumps(entry),))
            db.execute(
                "DELETE FROM batches WHERE id <= (SELECT max(id) FROM batches) - ?",
                (HISTORY_LIMIT,),
            )
            return {"batch_id": cursor.lastrowid, **entry}

    def list(self):
        if not self.path.is_file():
            return []
        with closing(self._connect()) as db:
            # A first writer may have opened the file and still be creating the table.
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'batches'"
            ).fetchone()
            if not exists:
                return []
            rows = db.execute(
                "SELECT id, payload FROM batches ORDER BY id DESC LIMIT ?", (HISTORY_LIMIT,)
            ).fetchall()
        return [{"batch_id": batch_id, **json.loads(payload)} for batch_id, payload in rows]
