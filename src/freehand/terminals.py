"""User-operated PTYs. They do not send commands or output to the agent."""
from __future__ import annotations

import codecs
import os
import select
import signal
import struct
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any


class TerminalBuffer:
    def __init__(self, cwd: Path, owner: str) -> None:
        self.id, self.owner, self.cwd, self.name = uuid.uuid4().hex, owner, str(cwd), ""
        self.lock = threading.Lock()
        self.output, self.offset = "", 0
        self.started = time.time()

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


class PosixTerminal(TerminalBuffer):
    def __init__(self, cwd: Path, owner: str) -> None:
        import fcntl
        import termios
        super().__init__(cwd, owner)
        self.fd, slave = os.openpty()
        try:
            os.set_blocking(self.fd, False)
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 100, 0, 0))
            shell = os.environ.get("SHELL") or "/bin/bash"
            env = {**os.environ, "TERM": "xterm-256color", "COLORTERM": "truecolor"}
            command = ([sys.executable, "__terminal__", shell] if getattr(sys, "frozen", False)
                       else [sys.executable, "-m", "freehand.terminal_child", shell])
            self.process = subprocess.Popen(command, cwd=cwd, stdin=slave, stdout=slave, stderr=slave,
                                            start_new_session=True, env=env)
        except BaseException:
            os.close(self.fd)
            raise
        finally:
            os.close(slave)
        threading.Thread(target=self._read, daemon=True, name="freehand-terminal").start()

    def _read(self) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        try:
            while True:
                select.select([self.fd], [], [])
                try:
                    data = os.read(self.fd, 16384)
                except BlockingIOError:
                    continue
                if not data:
                    break
                self.append(decoder.decode(data))
        except OSError:
            pass
        finally:
            self.process.wait()
            os.close(self.fd)

    def poll(self) -> int | None:
        return self.process.poll()

    def write(self, text: str) -> None:
        if self.process.poll() is not None:
            raise ValueError("This terminal has exited. Start a new terminal.")
        data = text.encode()
        if len(data) > 65536:
            raise ValueError("Terminal input is limited to 64 KB.")
        deadline = time.monotonic() + 2
        while data:
            if time.monotonic() >= deadline:
                raise ValueError("Terminal input is blocked; only part of the paste may have been accepted.")
            try:
                data = data[os.write(self.fd, data):]
            except BlockingIOError:
                select.select([], [self.fd], [], 0.1)
            except OSError:
                raise ValueError("This terminal has closed.") from None

    def resize(self, rows: int, cols: int) -> None:
        import fcntl
        import termios
        if self.process.poll() is None:
            fcntl.ioctl(self.fd, termios.TIOCSWINSZ,
                        struct.pack("HHHH", max(2, min(rows, 200)), max(10, min(cols, 500)), 0, 0))
            os.killpg(self.process.pid, signal.SIGWINCH)

    def close(self) -> None:
        if self.process.poll() is not None:
            return
        try:
            os.killpg(self.process.pid, signal.SIGHUP)
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            os.killpg(self.process.pid, signal.SIGKILL)
            self.process.wait(timeout=2)
        except ProcessLookupError:
            pass


class WindowsTerminal(TerminalBuffer):
    def __init__(self, cwd: Path, owner: str) -> None:
        from winpty import Backend, PtyProcess
        from freehand.runtime.shellenv import bash_executable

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
            from freehand.runtime.shellenv import kill_windows_tree
            kill_windows_tree(self.process.pid)
        self.process.close(force=True)


Terminal = WindowsTerminal if os.name == "nt" else PosixTerminal
