"""Atomic I/O, cross-platform file locking, hashing, and timestamp helpers (stdlib only)."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows path
    fcntl = None  # type: ignore[assignment]

try:
    import msvcrt
except ImportError:  # pragma: no cover - POSIX path
    msvcrt = None  # type: ignore[assignment]


def _resolve_jakarta_tz() -> dt.tzinfo:
    try:
        return ZoneInfo("Asia/Jakarta")
    except ZoneInfoNotFoundError:  # pragma: no cover - Windows without tzdata
        return dt.timezone(dt.timedelta(hours=7), name="WIB")


JAKARTA_TZ: dt.tzinfo = _resolve_jakarta_tz()


class LockBusyError(RuntimeError):
    """Raised when a single-run lock is already held by another process."""


def try_acquire_nonblocking_lock(fd: int) -> None:
    """Acquire an exclusive non-blocking advisory lock (POSIX flock or Windows msvcrt)."""
    if fcntl is not None:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError as exc:
            raise LockBusyError("Lock already held") from exc
    if msvcrt is not None:  # pragma: no cover - Windows path
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            raise LockBusyError("Lock already held") from exc
    raise OSError("No supported advisory file locking backend available on this platform")


def release_nonblocking_lock(fd: int) -> None:
    """Release an advisory file lock acquired via try_acquire_nonblocking_lock."""
    if fcntl is not None:
        fcntl.flock(fd, fcntl.LOCK_UN)
        return
    if msvcrt is not None:  # pragma: no cover - Windows path
        try:
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        return


def now_iso_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def now_jakarta_iso() -> str:
    return dt.datetime.now(JAKARTA_TZ).replace(microsecond=0).isoformat()


def compute_sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, payload: Any) -> None:
    text = json.dumps(payload, indent=2, sort_keys=False, ensure_ascii=False) + "\n"
    atomic_write_text(path, text)


class FileLock:
    """Non-blocking single-run advisory lock (POSIX flock / Windows msvcrt) with PID metadata."""

    def __init__(self, lock_path: Path):
        self.lock_path = lock_path
        self._fp: Any = None

    def acquire(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fp = self.lock_path.open("a+", encoding="utf-8")
        try:
            try_acquire_nonblocking_lock(fp.fileno())
        except LockBusyError as exc:
            fp.close()
            raise LockBusyError(f"Lock already held: {self.lock_path}") from exc
        except BaseException:
            fp.close()
            raise
        fp.seek(0)
        fp.truncate()
        fp.write(json.dumps({"pid": os.getpid(), "acquired_at": now_iso_utc()}) + "\n")
        fp.flush()
        os.fsync(fp.fileno())
        self._fp = fp

    def release(self) -> None:
        if self._fp is not None:
            try:
                release_nonblocking_lock(self._fp.fileno())
            finally:
                self._fp.close()
                self._fp = None

    def __enter__(self) -> "FileLock":
        self.acquire()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.release()
