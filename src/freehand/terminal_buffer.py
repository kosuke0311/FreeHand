"""Shared output and cursor state for integrated terminals."""
from __future__ import annotations

import threading
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class TerminalBuffer(ABC):
    def __init__(self, cwd: Path, owner: str) -> None:
        self.id, self.owner, self.cwd, self.name = uuid.uuid4().hex, owner, str(cwd), ""
        self.lock = threading.Lock()
        self.output, self.offset = "", 0
        self.started = time.time()

    @abstractmethod
    def poll(self) -> int | None:
        """Return the exit code once the shell has stopped."""

    def append(self, text: str) -> None:
        with self.lock:
            self.output += text
            cut = max(0, len(self.output) - 1_000_000)
            self.output = self.output[cut:]
            self.offset += cut

    def read(self, after: int = 0) -> dict[str, Any]:
        with self.lock:
            return {"id": self.id, "cwd": self.cwd, "owner": self.owner, "started": self.started, "name": self.name,
                    "output": self.output[max(0, after - self.offset):], "reset": after < self.offset,
                    "cursor": self.offset + len(self.output), "exit": self.poll()}
