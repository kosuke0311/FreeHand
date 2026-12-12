"""The real browser asks where the sign-in may be kept, then shows a Copilot device code; no API key is asked for."""
from __future__ import annotations

import threading

import pytest

from freehand.runtime import copilot
import test_web_e2e as e2e
import test_workbench as wb
from test_web_workbench import start

client = wb.client
chrome_page = e2e.chrome_page


@pytest.mark.parametrize("file_sign_in", [False, True])
def test_copilot_device_login_adds_connection_in_browser(client, chrome_page, monkeypatch, file_sign_in):
    monkeypatch.setattr(copilot, "FILE_SIGN_IN", file_sign_in)
    finish = threading.Event()
    monkeypatch.setattr(copilot, "available", lambda: True)
    started = []
    def invoke(operation, *, notify=None, timeout=300, data=None):
        status = {"authenticated": True, "login": "octocat"}
        if operation == "login":
            started.append(data)
            notify({"login": {"url": "https://github.com/login/device", "code": "TEST-CODE"}})
            assert finish.wait(15)
            if not file_sign_in:
                selected = notify({"accounts": [{"accountId": "one", "login": "personal", "host": "github.com"},
                                                {"accountId": "two", "login": "octocat", "host": "github.com"}]})
                assert selected == "two"
            copilot.remember(status)
            return status
        return {"status": status, "models": [{"slug": "test-model", "name": "Test"}]}
    monkeypatch.setattr(copilot, "invoke", invoke)
    page = chrome_page
    start(page, client, wb.create(client))
    page.eval("window.open = () => null; void openSettings('account', 'copilot')")
    page.wait_for("Boolean(document.querySelector('.models-simple'))")
    page.wait_for("[...document.querySelectorAll('button')].some(b => b.textContent.includes('Sign in with GitHub'))")
    assert not page.eval("Boolean(document.querySelector('.models-simple input[type=password]'))")
    sign_in = "[...document.querySelectorAll('button')].find(b => b.textContent.includes('Sign in with GitHub'))"
    page.eval(sign_in + ".click()")
    # Issue #344: the storage question comes first; cancelling it starts no sign-in and leaves no device code.
    consent = "document.querySelector('.models-simple .signin-consent')"
    if file_sign_in:
        page.wait_for(f"{consent}?.textContent.includes('copilot-sdk')")
        assert "keychain turned off" in page.eval(consent + ".textContent")
        page.eval(f"[...{consent}.querySelectorAll('button')].find(b => b.textContent === 'Cancel').click()")
        page.wait_for(f"!{consent}")
        assert not started and not page.eval("Boolean(document.querySelector('.models-simple [role=status]'))")
        page.eval(sign_in + ".click()")
        page.wait_for(f"Boolean({consent})")
        page.eval(f"[...{consent}.querySelectorAll('button')].find(b => b.textContent === 'Continue').click()")
    try:
        page.wait_for("document.querySelector('.models-simple [role=status]')?.textContent.includes('TEST-CODE')")
        href = page.eval("document.querySelector('.models-simple [role=status] a').href")
        assert href == "https://github.com/login/device"
        assert started == [{"allow_plaintext": file_sign_in}] and not page.eval(f"Boolean({consent})")
    finally:
        finish.set()
    if not file_sign_in:
        choice = "[...document.querySelectorAll('[role=status] button')].find(b => b.textContent.includes('octocat'))"
        page.wait_for(f"Boolean({choice})")
        pending = client.request("/api/settings")[1]["signin"]["selection"]
        for request_id, account_id in [("old-selection", "two"), (pending["id"], "other")]:
            assert client.request("/api/login", {"service": "copilot", "selection": request_id,
                                                "accountId": account_id})[0] == 409
        page.eval(f"{choice}.click()")
    page.wait_for("[...document.querySelectorAll('.model-conn')].some(e => e.textContent.includes('GitHub Copilot'))")
    assert client.hub.settings(None)["provider"] == "copilot"
    page.eval("[...document.querySelectorAll('button')].find(b => b.textContent === 'Add connection').click()")
    page.wait_for("Boolean(document.querySelector('.service-tile[data-service=chatgpt]'))")
    page.eval("document.querySelector('.service-tile[data-service=chatgpt]').click()")
    page.wait_for("[...document.querySelectorAll('button')].some(b => b.textContent === 'Sign in with ChatGPT')")
    assert not page.exceptions
