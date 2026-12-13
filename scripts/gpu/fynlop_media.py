#!/usr/bin/env python3
import hashlib
import json
import mimetypes
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


CATEGORIES = ("Images", "Videos", "Music", "Audio", "Voice", "AI-Writing", "Projects")
APP_CATEGORIES = {
    "comfyui": "Images",
    "music": "Music",
    "voice": "Voice",
    "tts": "Voice",
    "separate": "Audio",
    "write": "AI-Writing",
    "audiogen": "Audio",
    "musicgen": "Music",
}
EXTENSION_CATEGORIES = {
    ".png": "Images", ".jpg": "Images", ".jpeg": "Images", ".webp": "Images",
    ".gif": "Images", ".bmp": "Images",
    ".mp4": "Videos", ".webm": "Videos", ".mov": "Videos", ".mkv": "Videos",
    ".mp3": "Music", ".wav": "Music", ".flac": "Music", ".ogg": "Music",
    ".m4a": "Music", ".aac": "Music",
    ".txt": "AI-Writing", ".md": "AI-Writing", ".docx": "AI-Writing",
    ".pdf": "AI-Writing", ".rtf": "AI-Writing",
    ".json": "Projects",
}
MEDIA_ID_LENGTH = 32
CHUNK_SIZE = 1024 * 1024


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class MediaStore:
    def __init__(
        self,
        root=None,
        source_config=None,
        allowed_source_root=None,
        retention_hours=None,
        critical_free_gib=None,
    ):
        self.root = Path(root or os.environ.get("FYNLOP_MEDIA_ROOT", "/home/ubuntu/fynlop-media")).resolve()
        self.allowed_source_root = Path(
            allowed_source_root or os.environ.get("FYNLOP_MEDIA_ALLOWED_SOURCE_ROOT", "/home/ubuntu")
        ).resolve()
        self.source_config = Path(
            source_config or os.environ.get("FYNLOP_MEDIA_SOURCE_CONFIG", "/etc/fynlop/media-sources.json")
        )
        self.retention_hours = int(
            retention_hours if retention_hours is not None
            else os.environ.get("FYNLOP_MEDIA_RETENTION_HOURS", "24")
        )
        self.critical_free_gib = float(
            critical_free_gib if critical_free_gib is not None
            else os.environ.get("FYNLOP_MEDIA_CRITICAL_FREE_GIB", "5")
        )
        if self.retention_hours < 1:
            raise ValueError("Media retention must be at least one hour.")
        if self.critical_free_gib < 0:
            raise ValueError("The critical free-disk threshold cannot be negative.")
        self.database = self.root / "media.sqlite3"

    def initialize(self):
        self.root.mkdir(mode=0o750, parents=True, exist_ok=True)
        for category in CATEGORIES:
            (self.root / category).mkdir(mode=0o750, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS media (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    category TEXT NOT NULL,
                    application TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    size INTEGER NOT NULL,
                    mime_type TEXT NOT NULL,
                    relative_file TEXT NOT NULL,
                    source_key TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL CHECK(status IN
                        ('available', 'download_started', 'downloaded', 'expired', 'deleted')),
                    download_started_at TEXT,
                    downloaded_at TEXT
                )"""
            )
            connection.execute("CREATE INDEX IF NOT EXISTS media_created_idx ON media(created_at)")
            connection.execute("CREATE INDEX IF NOT EXISTS media_category_idx ON media(category)")
        return self

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(str(self.database), timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            yield connection
        except BaseException:
            connection.rollback()
            raise
        else:
            connection.commit()
        finally:
            connection.close()

    def _load_sources(self):
        if not self.source_config.is_file():
            return {}
        try:
            sources = json.loads(self.source_config.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError("The configured media-source registry is unreadable or invalid JSON.") from error
        if not isinstance(sources, dict):
            raise ValueError("The configured media-source registry must be a JSON object.")
        result = {}
        for app_id, paths in sources.items():
            if app_id not in APP_CATEGORIES or not isinstance(paths, list):
                raise ValueError("The configured media-source registry contains an unsupported application.")
            resolved_paths = []
            for value in paths:
                if not isinstance(value, str) or not value:
                    raise ValueError("Every configured media source must be a non-empty path.")
                path = Path(value).resolve(strict=True)
                try:
                    path.relative_to(self.allowed_source_root)
                except ValueError as error:
                    raise ValueError("A configured media source is outside the permitted source directory.") from error
                if not path.is_dir():
                    raise ValueError("A configured media source is not a directory.")
                if path == self.root or self.root in path.parents or path in self.root.parents:
                    raise ValueError("The media store cannot be configured as an application source.")
                resolved_paths.append(path)
            result[app_id] = resolved_paths
        return result

    @staticmethod
    def _category_for(app_id, path):
        extension = path.suffix.lower()
        if extension not in EXTENSION_CATEGORIES:
            return None
        if extension in (".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac"):
            return APP_CATEGORIES[app_id]
        return EXTENSION_CATEGORIES[extension]

    def _source_key(self, app_id, path, stat):
        fingerprint = f"{app_id}\0{path}\0{stat.st_size}\0{stat.st_mtime_ns}"
        return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()

    def _source_is_indexed(self, source_key):
        with self._connect() as connection:
            return connection.execute(
                "SELECT 1 FROM media WHERE source_key = ?", (source_key,)
            ).fetchone() is not None

    def _copy_source(self, app_id, path, category, before):
        source_key = self._source_key(app_id, path, before)
        if self._source_is_indexed(source_key):
            return False

        media_id = uuid.uuid4().hex
        relative_file = f"{category}/{media_id}{path.suffix.lower()}"
        destination = self.root / relative_file
        descriptor, temporary_name = tempfile.mkstemp(prefix=".fynlop-", dir=str(destination.parent))
        source_descriptor = None
        try:
            with os.fdopen(descriptor, "wb") as target:
                source_descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
                source_stream = os.fdopen(source_descriptor, "rb")
                source_descriptor = None
                with source_stream as source:
                    opened = os.fstat(source.fileno())
                    if not stat.S_ISREG(opened.st_mode) or (
                        before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns
                    ) != (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns):
                        raise OSError("Source changed before copy.")
                    shutil.copyfileobj(source, target, CHUNK_SIZE)
                    target.flush()
                    os.fsync(target.fileno())
                    copied = os.fstat(source.fileno())
                    if (opened.st_size, opened.st_mtime_ns) != (copied.st_size, copied.st_mtime_ns):
                        raise OSError("Source changed during copy.")
            os.replace(temporary_name, destination)
            with self._connect() as connection:
                connection.execute(
                    """INSERT INTO media
                    (id, filename, category, application, created_at, size, mime_type,
                     relative_file, source_key, status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'available')""",
                    (
                        media_id, path.name, category, app_id,
                        datetime.fromtimestamp(before.st_mtime, timezone.utc).isoformat(), before.st_size,
                        mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                        relative_file, source_key,
                    ),
                )
            return True
        except sqlite3.IntegrityError:
            if source_descriptor is not None:
                os.close(source_descriptor)
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            try:
                destination.unlink()
            except FileNotFoundError:
                pass
            if self._source_is_indexed(source_key):
                return False
            raise
        except BaseException:
            if source_descriptor is not None:
                os.close(source_descriptor)
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
            try:
                destination.unlink()
            except FileNotFoundError:
                pass
            raise

    def scan(self):
        self.initialize()
        sources = self._load_sources()
        indexed = 0
        skipped = 0
        capacity_blocked = False
        examined = 0
        for app_id, roots in sources.items():
            for source_root in roots:
                for directory, subdirectories, filenames in os.walk(source_root, followlinks=False):
                    subdirectories[:] = [
                        name for name in subdirectories
                        if not (Path(directory) / name).is_symlink()
                    ]
                    for filename in filenames:
                        examined += 1
                        if examined > 10000:
                            raise ValueError("Media scan exceeded the 10,000-file safety limit.")
                        path = Path(directory) / filename
                        if path.is_symlink():
                            skipped += 1
                            continue
                        category = self._category_for(app_id, path)
                        if not category:
                            skipped += 1
                            continue
                        try:
                            before = path.stat()
                            if not path.is_file() or before.st_size == 0:
                                skipped += 1
                                continue
                            if self._source_is_indexed(self._source_key(app_id, path, before)):
                                continue
                            if shutil.disk_usage(self.root).free - before.st_size <= self.critical_free_gib * (1024 ** 3):
                                capacity_blocked = True
                                skipped += 1
                                continue
                            if self._copy_source(app_id, path, category, before):
                                indexed += 1
                        except OSError:
                            skipped += 1
        return {
            "indexed": indexed,
            "skipped": skipped,
            "sourcesConfigured": any(sources.values()),
            "capacityBlocked": capacity_blocked,
        }

    def _record(self, row):
        return {
            "id": row["id"],
            "filename": row["filename"],
            "category": row["category"],
            "application": row["application"],
            "createdAt": row["created_at"],
            "size": row["size"],
            "mimeType": row["mime_type"],
            "status": row["status"],
        }

    def list_media(self, category=None, query=None, limit=500):
        self.initialize()
        self.cleanup_expired()
        clauses = ["status IN ('available', 'download_started', 'downloaded')"]
        values = []
        if category and category != "all":
            if category not in CATEGORIES:
                raise ValueError("Unsupported media category.")
            clauses.append("category = ?")
            values.append(category)
        if query:
            clauses.append("(filename LIKE ? OR application LIKE ?)")
            values.extend((f"%{query[:120]}%", f"%{query[:120]}%"))
        values.append(max(1, min(int(limit), 500)))
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM media WHERE {' AND '.join(clauses)} ORDER BY created_at DESC LIMIT ?",
                values,
            ).fetchall()
        return [self._record(row) for row in rows]

    def get_media(self, media_id):
        if len(media_id) != MEDIA_ID_LENGTH or any(char not in "0123456789abcdef" for char in media_id):
            raise ValueError("Invalid media identifier.")
        self.initialize()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM media WHERE id = ? AND status IN ('available', 'download_started', 'downloaded')",
                (media_id,),
            ).fetchone()
        if not row:
            raise FileNotFoundError("Media item not found.")
        path = (self.root / row["relative_file"]).resolve(strict=True)
        try:
            path.relative_to(self.root)
        except ValueError as error:
            raise ValueError("Media item is outside the storage directory.") from error
        if not path.is_file():
            raise FileNotFoundError("Media item not found.")
        return self._record(row), path

    def mark_download_started(self, media_id):
        self._update_status(media_id, "download_started", download_started_at=utc_now())

    def mark_download_failed(self, media_id):
        item, _ = self.get_media(media_id)
        if item["status"] != "download_started":
            raise ValueError("No active download is recorded for this media item.")
        self._update_status(media_id, "available", download_started_at=None)

    def mark_downloaded(self, media_id):
        item, _ = self.get_media(media_id)
        if item["status"] != "download_started":
            raise ValueError("A download must be started before it can be confirmed.")
        self._update_status(media_id, "downloaded", downloaded_at=utc_now())

    def _update_status(self, media_id, status, **updates):
        item, _ = self.get_media(media_id)
        assignments = ["status = ?"]
        values = [status]
        for column, value in updates.items():
            assignments.append(f"{column} = ?")
            values.append(value)
        values.append(item["id"])
        with self._connect() as connection:
            connection.execute(f"UPDATE media SET {', '.join(assignments)} WHERE id = ?", values)

    def delete(self, media_id):
        item, path = self.get_media(media_id)
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        with self._connect() as connection:
            connection.execute("UPDATE media SET status = 'deleted' WHERE id = ?", (item["id"],))
        return item

    def cleanup_expired(self, now=None):
        cutoff = (time.time() if now is None else now) - self.retention_hours * 3600
        self.initialize()
        removed = 0
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, relative_file, downloaded_at FROM media WHERE status = 'downloaded'"
            ).fetchall()
        for row in rows:
            try:
                downloaded = datetime.fromisoformat(row["downloaded_at"]).timestamp()
            except (TypeError, ValueError):
                continue
            if downloaded > cutoff:
                continue
            path = (self.root / row["relative_file"]).resolve()
            try:
                path.relative_to(self.root)
            except ValueError:
                continue
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                continue
            with self._connect() as connection:
                connection.execute("UPDATE media SET status = 'expired' WHERE id = ?", (row["id"],))
            removed += 1
        return removed

    def storage_status(self):
        self.initialize()
        self.cleanup_expired()
        usage = shutil.disk_usage(self.root)
        used_percent = round((usage.used / usage.total) * 100, 1) if usage.total else 0
        thresholds = [threshold for threshold in (70, 80, 90) if used_percent >= threshold]
        with self._connect() as connection:
            row = connection.execute(
                """SELECT COALESCE(SUM(size), 0) AS bytes, COUNT(*) AS count
                   FROM media WHERE status IN ('available', 'download_started', 'downloaded')"""
            ).fetchone()
        media_bytes = int(row["bytes"])
        free_gib = usage.free / (1024 ** 3)
        return {
            "disk": {
                "totalBytes": usage.total,
                "usedBytes": usage.used,
                "availableBytes": usage.free,
                "usedPercent": used_percent,
            },
            "temporaryStorage": {"bytes": media_bytes, "items": row["count"]},
            "warnings": thresholds,
            "generationAllowed": free_gib > self.critical_free_gib,
            "criticalFreeGiB": self.critical_free_gib,
            "retentionHours": self.retention_hours,
        }


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] != "cleanup":
        raise SystemExit("Usage: fynlop_media.py cleanup")
    removed = MediaStore().cleanup_expired()
    print(f"Expired downloaded media copies removed: {removed}")
