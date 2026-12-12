"""Integrated Git Bash terminal backed by Windows ConPTY."""
from __future__ import annotations

import os
import threading
from pathlib import Path

from freehand.runtime.shellprocess import bash_executable, kill_windows_tree
from freehand.terminal_buffer import TerminalBuffer


class WindowsTerminal(TerminalBuffer):
    def __init__(self, cwd: Path, owner: str) -> None:
        from winpty import Backend, PtyProcess

        super().__init__(cwd, owner)
        env = {**os.environ, "TERM": "xterm-256color", "CHERE_INVOKING": "1"}
        self.process = PtyProcess.spawn([bash_executable(), "--login", "-i"], cwd=str(cwd), env=env,
                                        dimensions=(30, 100), backend=Backend.ConPTY)
        threading.Thread(target=self._read, daemon=True, name="freehand-terminal").start()

    def _read(self) -> None:
        try:
            while True:
                self.append(self.process.read(16384))
        except (EOFError, OSError):
            pass

    def poll(self) -> int | None:
        return self.process.exitstatus if not self.process.pty.isalive() else None

    def write(self, text: str) -> None:
        if len(text.encode()) > 65536:
            raise ValueError("Terminal input is limited to 64 KB.")
        try:
            self.process.write(text)
        except (EOFError, OSError):
            raise ValueError("This terminal has closed.") from None

    def resize(self, rows: int, cols: int) -> None:
        if self.poll() is None:
            self.process.setwinsize(max(2, min(rows, 200)), max(10, min(cols, 500)))

    def close(self) -> None:
        if self.poll() is None:
            # The shell may own a foreground program that also holds the console open.
            kill_windows_tree(self.process.pid)
        self.process.close(force=True)
