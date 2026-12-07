import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import pytest


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "smoke_e2e.py"
SPEC = importlib.util.spec_from_file_location("smoke_e2e", SCRIPT)
smoke = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(smoke)


def test_login_response_exposes_session_cookie_to_smoke_client(monkeypatch):
    response = MagicMock()
    response.status = 200
    response.headers = {"Content-Type": "application/json", "Set-Cookie": "pandacode_session=session-value; HttpOnly; Path=/"}
    response.read.return_value = b'{"username":"owner"}'
    response.__enter__.return_value = response
    monkeypatch.setattr(smoke.urllib.request, "urlopen", lambda *_args, **_kwargs: response)

    result = smoke.api_request("http://example.test", "/api/auth/login", method="POST", payload={"username": "owner"})

    assert result["session_cookie"] == "session-value"


def test_authenticated_smoke_request_sends_session_cookie_not_bearer(monkeypatch):
    response = MagicMock()
    response.status = 200
    response.headers = {"Content-Type": "application/json"}
    response.read.return_value = b'{"username":"owner"}'
    response.__enter__.return_value = response
    requests = []

    def open_request(request, **_kwargs):
        requests.append(request)
        return response

    monkeypatch.setattr(smoke.urllib.request, "urlopen", open_request)
    smoke.api_request("http://example.test", "/api/auth/me", session_cookie="session-value")

    assert requests[0].get_header("Cookie") == "pandacode_session=session-value"
    assert requests[0].get_header("Authorization") is None
