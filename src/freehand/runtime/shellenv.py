"""The environment bash commands get (`shell_environment_policy`). Standard library only.

Freehand does not sandbox commands, so this is not a security boundary; it keeps API keys and tokens out of commands
for people who ask for that, so the model does not see them in a command's output by accident.
"""
from __future__ import annotations

import fnmatch
import os
import shutil
import signal
import subprocess
from pathlib import Path
from typing import Any

CORE_ENV = {"HOME", "LANG", "LC_ALL", "LC_CTYPE", "LOGNAME", "PATH", "SHELL", "TERM", "TMPDIR", "USER", "TZ",
            "FREEHAND_HOME", "FREEHAND_SESSION"}
DEFAULT_ENV_EXCLUDES = ("*KEY*", "*SECRET*", "*TOKEN*")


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


def filter_env(env: dict[str, str], env_policy: dict[str, Any] | None = None) -> dict[str, str]:
    """Subprocess environment filtering according to `shell_environment_policy`.

    Defaults to inherit="all" with ignore_default_excludes=True so user workflows keep working out of the box;
    setting ignore_default_excludes=False drops variables matching *KEY*, *SECRET*, *TOKEN* (case-insensitive).
    """
    if not isinstance(env_policy, dict) or not env_policy:
        return dict(env)
    inherit = str(env_policy.get("inherit") or "all").lower()
    if inherit == "none":
        out: dict[str, str] = {}
    elif inherit == "core":
        out = {k: v for k, v in env.items() if k in CORE_ENV}
    else:
        out = dict(env)
    ignore_defaults = env_policy.get("ignore_default_excludes", True)
    excludes = list(DEFAULT_ENV_EXCLUDES) if ignore_defaults is False else []
    excludes += [str(p) for p in (env_policy.get("exclude") or []) if isinstance(p, str)]
    if excludes:
        pats = [p.upper() for p in excludes]
        out = {k: v for k, v in out.items() if not any(fnmatch.fnmatchcase(k.upper(), p) for p in pats)}
    only = [str(p).upper() for p in (env_policy.get("include_only") or []) if isinstance(p, str)]
    if only:
        out = {k: v for k, v in out.items() if any(fnmatch.fnmatchcase(k.upper(), p) for p in only)}
    for k, v in (env_policy.get("set") or {}).items():
        if isinstance(k, str) and v is not None:
            out[k] = str(v)
    return out
