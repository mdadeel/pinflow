import contextlib
import fcntl
from pathlib import Path

from pinterest_automation.config.settings import settings


class LockBusy(Exception):
    """Raised when another process already holds the publish lock."""


@contextlib.contextmanager
def publish_lock():
    """Cross-process lock held while publishing, so two runs cannot post the
    same due pin. The lock file lives in settings.log_dir."""
    lock_path = Path(settings.log_dir) / "publish.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = lock_path.open("w")
    try:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LockBusy("another run is publishing") from None
        yield
    finally:
        fh.close()
