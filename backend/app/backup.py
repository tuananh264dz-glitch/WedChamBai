import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.engine import Engine


RESTORE_NOTES = """Online Judge backup restore notes

This archive contains a consistent SQLite snapshot and all files from the configured object store.
It intentionally does not contain .env, authentication secrets, API keys, Docker images, or judge cache.

To restore: stop the Compose services, extract database/online_judge.db into the backend data volume
as online_judge.db, and extract objects/ into the configured STORAGE_DIR. Keep the matching .env
secrets from the deployment. Start the backend so Alembic can apply any newer migrations, then
start the other services. Keep the original data directory until the restored instance is verified.
"""


def create_backup_archive(engine: Engine, storage_dir: Path) -> tuple[Path, Path, dict]:
    if engine.dialect.name != "sqlite":
        raise ValueError("Backup export hiện chỉ hỗ trợ SQLite")
    database_name = engine.url.database
    if not database_name or database_name == ":memory:":
        raise ValueError("Không thể export database SQLite trong bộ nhớ")
    database_path = Path(database_name)
    if not database_path.is_absolute():
        database_path = (Path.cwd() / database_path).resolve()
    storage_path = storage_dir if storage_dir.is_absolute() else (Path.cwd() / storage_dir).resolve()
    if not database_path.is_file():
        raise FileNotFoundError("Không tìm thấy file database SQLite")

    work_dir = Path(tempfile.mkdtemp(prefix="online-judge-backup-"))
    snapshot_path = work_dir / "online_judge.db"
    archive_path = work_dir / "online-judge-backup.zip"
    try:
        target = sqlite3.connect(snapshot_path)
        raw = engine.raw_connection()
        try:
            raw.driver_connection.backup(target)
            target.commit()
        finally:
            target.close()
            raw.close()

        schema_version = None
        with sqlite3.connect(snapshot_path) as snapshot:
            try:
                row = snapshot.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
                schema_version = row[0] if row else None
            except sqlite3.Error:
                pass

        object_count = 0
        object_bytes = 0
        with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            archive.write(snapshot_path, "database/online_judge.db")
            if storage_path.exists():
                for current, dirs, files in os.walk(storage_path, followlinks=False):
                    dirs[:] = sorted(d for d in dirs if not (Path(current) / d).is_symlink())
                    for filename in sorted(files):
                        source = Path(current) / filename
                        if source.is_symlink() or not source.is_file():
                            continue
                        relative = source.relative_to(storage_path).as_posix()
                        archive.write(source, f"objects/{relative}", compress_type=zipfile.ZIP_STORED)
                        object_count += 1
                        object_bytes += source.stat().st_size

            manifest = {
                "format": "online-judge-backup-v1",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "database": "database/online_judge.db",
                "alembic_version": schema_version,
                "object_prefix": "objects/",
                "object_file_count": object_count,
                "object_bytes": object_bytes,
                "secrets_included": False,
            }
            archive.writestr("MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            archive.writestr("RESTORE.md", RESTORE_NOTES)
        return work_dir, archive_path, manifest
    except Exception:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise
