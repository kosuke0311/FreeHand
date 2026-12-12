"""One Copilot sign-in can ask the browser to select a GitHub account."""
from __future__ import annotations

import queue
import secrets
import threading
import time
from typing import Any

from freehand.runtime.copilot import CopilotError


class AccountSelection:
    """Keep each reply tied to its sign-in, even when another window starts a new one."""

    def __init__(self, state: dict, ready: threading.Event, timeout: float):
        self.state = state
        self.ready = ready
        self.deadline = time.monotonic() + timeout
        self.lock = threading.Lock()
        self.pending: queue.Queue[str | None] | None = None
        self.closed = False

    def ask(self, accounts: list[dict]) -> str:
        answers: queue.Queue[str | None] = queue.Queue(maxsize=1)
        with self.lock:
            if self.closed:
                raise CopilotError("This Copilot sign-in was replaced.")
            self.pending = answers
            self.state.update(selection={"id": secrets.token_urlsafe(16), "accounts": accounts}, url=None, code=None)
            self.ready.set()
        try:
            answer = answers.get(timeout=max(0, self.deadline - time.monotonic()))
        except queue.Empty:
            self.close()
            raise CopilotError("Copilot account selection timed out. Start sign-in again.") from None
        if answer is None:
            raise CopilotError("This Copilot sign-in was replaced.")
        return answer

    def answer(self, selection_id: Any, account_id: Any) -> bool:
        with self.lock:
            offered = self.state.get("selection")
            if (self.pending is None or not offered or offered["id"] != selection_id
                    or account_id not in [a["accountId"] for a in offered["accounts"]]):
                return False
            self.pending.put_nowait(account_id)
            self.pending = None
            self.state.pop("selection")
            return True

    def close(self) -> None:
        with self.lock:
            self.closed = True
            if self.pending is not None:
                self.pending.put_nowait(None)
                self.pending = None
            self.state.pop("selection", None)
