"""Copilot device login through Windows Credential Manager and the SDK's session-scoped account picker."""
from __future__ import annotations

import asyncio
import contextlib
import json
import sys
from typing import Any, Awaitable, Callable

from freehand.runtime.copilot import CopilotError


async def login(client: Any, sdk: Any, emit: Callable[[dict], Any], params: dict,
                status: Callable[[Any], Awaitable[dict]]) -> dict:
    async def choose(accounts: list[dict]) -> str:
        emit({"accounts": accounts})
        line = await asyncio.to_thread(sys.stdin.readline)
        return json.loads(line)["accountId"]

    params["execution"]["max_tool_turns"] = 0
    params["github"]["fetch_managed_settings"] = False
    params["tools"] = {"available_tools": []}
    session = await client.create_session(**params)
    flow = None
    try:
        api = session.rpc.accounts.login
        flow = await api.begin(sdk.AuthLoginBeginRequest(kind=sdk.LoginProviderKind.GIT_HUB,
                                                        method=sdk.AuthLoginMethod.DEVICE_CODE))
        step = flow.step
        while True:
            data = step.to_dict()
            kind = data.get("kind")
            result = data.get("result") or {}
            disposition = result.get("status")
            if kind == "completed" or disposition in ("needs-account-selection", "needs-plaintext-consent"):
                if disposition == "completed":
                    flow = None
                    return await status(client)
                if disposition == "needs-plaintext-consent":
                    raise CopilotError("Copilot could not use Windows Credential Manager. "
                                       "Freehand refused plaintext token storage. "
                                       "Check access to your credential store and retry sign-in.")
                if disposition != "needs-account-selection":
                    raise CopilotError("GitHub Copilot sign-in was declined or did not complete.")
                accounts = [{k: a[k] for k in ("accountId", "login", "host")} for a in result.get("accounts") or []
                            if all(isinstance(a.get(k), str) and a[k] for k in ("accountId", "login", "host"))]
                if not accounts:
                    raise CopilotError("Open GitHub Copilot sign-in in Freehand to select an account.")
                selected = await choose(accounts)
                if selected not in [a["accountId"] for a in accounts]:
                    raise CopilotError("No offered GitHub Copilot account was selected.")
                step = await api.advance(sdk.AuthLoginAdvanceRequest(flow_id=flow.flow_id, input=selected))
                continue
            if kind == "device-code":
                if str(data.get("verificationUri") or "").rstrip("/") != "https://github.com/login/device":
                    raise CopilotError("Copilot returned an unexpected GitHub verification address.")
                emit({"login": {"url": data["verificationUri"], "code": data["userCode"]}})
            elif kind != "awaiting":
                if kind == "error":
                    raise CopilotError("GitHub authorization failed or expired. Run `freehand login copilot` again.")
                raise CopilotError("The GitHub Copilot SDK requested an unsupported sign-in step.")
            step = await api.advance(sdk.AuthLoginAdvanceRequest(flow_id=flow.flow_id))
    finally:
        if flow:
            with contextlib.suppress(Exception):
                await session.rpc.accounts.login.cancel(sdk.AuthLoginCancelRequest(flow_id=flow.flow_id))
        with contextlib.suppress(Exception):
            await client.delete_session(session.session_id)
