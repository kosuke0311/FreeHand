"""Launching and stopping shell processes on POSIX and Git for Windows."""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
from pathlib import Path


def bash_executable() -> str:
    if os.name != "nt":
        return shutil.which("bash") or shutil.which("sh") or "bash"
    # A bare bash.exe on PATH may be the Windows launcher for WSL.
    git = shutil.which("git.exe")
    roots = [Path(git).resolve().parent.parent] if git else []
    for var, suffix in (("ProgramFiles", "Git"), ("LOCALAPPDATA", "Programs/Git")):
        if os.environ.get(var):
            roots.append(Path(os.environ[var]) / suffix)
    for root in roots:
        candidate = root / "bin" / "bash.exe"
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError("Install Git for Windows with Git on PATH, then reopen Freehand.")


def kill_windows_tree(pid: int) -> None:
    taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
    subprocess.run([str(taskkill), "/T", "/F", "/PID", str(pid)], capture_output=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)


def kill_shell(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if os.name == "nt":
        kill_windows_tree(proc.pid)
        if proc.poll() is None:
            proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
