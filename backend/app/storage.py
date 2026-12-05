import gzip
import hashlib
from pathlib import Path

from app.config import get_settings


def put_object(content: bytes) -> str:
    digest = hashlib.sha256(content).hexdigest()
    path = get_settings().storage_dir / digest[:2] / f"{digest}.gz"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(content, mtime=0))
    return digest


def get_object(digest: str) -> bytes | None:
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        return None
    path: Path = get_settings().storage_dir / digest[:2] / f"{digest}.gz"
    if not path.is_file():
        return None
    try:
        raw = gzip.decompress(path.read_bytes())
    except (OSError, EOFError):
        return None
    if hashlib.sha256(raw).hexdigest() != digest:
        return None
    return raw
