"""Advisory locks on dedicated lock files, released when the caller closes the file."""
from __future__ import annotations

import errno
import os
import time
from pathlib import Path
from typing import IO


def acquire(stream: IO, *, blocking: bool = True, shared: bool = False) -> None:
    if os.name != "nt":
        import fcntl
        mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
        fcntl.flock(stream, mode if blocking else mode | fcntl.LOCK_NB)
        return
    import msvcrt
    # Windows permits locking a byte beyond EOF, so an empty lock file needs no initialization.
    stream.seek(0)
    while True:
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            return
        except OSError as exc:
            if exc.errno != errno.EACCES:
                raise
            if not blocking:
                raise BlockingIOError(exc.errno, exc.strerror) from exc
            time.sleep(0.05)


def held(path: Path) -> bool:
    try:
        with path.open("rb") as stream:
            acquire(stream, blocking=False, shared=True)
    except BlockingIOError:
        return True
    except FileNotFoundError:
        pass
    return False
