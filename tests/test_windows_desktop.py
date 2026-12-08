"""Windows desktop process boundaries, exercised without a model account."""
import os
import subprocess
import time

import pytest

from freehand.runtime import filelock, shellenv
from freehand.terminals import Terminal
from repl_driver import wait_until


pytestmark = pytest.mark.skipif(os.name != "nt", reason="requires native Windows and Git for Windows")


def test_session_lock_can_be_probed_without_releasing_its_owner(tmp_path):
    path = tmp_path / "session.lock"
    with path.open("a+") as owner:
        filelock.acquire(owner)
        assert filelock.held(path)
        assert filelock.held(path)
    assert not filelock.held(path)


def test_git_bash_timeout_stops_the_child(tmp_path):
    script = "touch started; (sleep 3; touch leaked) & wait"
    proc = subprocess.Popen([shellenv.bash_executable(), "-lc", script], cwd=tmp_path)
    try:
        wait_until((tmp_path / "started").exists, what="Git Bash in project directory")
    finally:
        shellenv.kill_shell(proc)
    assert proc.wait(timeout=5) != 0
    time.sleep(3.2)
    assert not (tmp_path / "leaked").exists()


def test_integrated_terminal_runs_in_selected_folder_and_reports_exit(tmp_path):
    folder = tmp_path / "work 日本語"
    folder.mkdir()
    term = Terminal(folder, "session")
    try:
        term.resize(35, 110)
        term.write("echo $((6*7)) > result.txt; cat result.txt\r")
        wait_until(lambda: "42" in term.read()["output"], what="ConPTY command output")
        assert (folder / "result.txt").read_text().strip() == "42"
        term.write("exit 7\r")
        wait_until(lambda: term.poll() is not None, what="terminal exit")
        assert term.read()["exit"] == 7
    finally:
        term.close()
