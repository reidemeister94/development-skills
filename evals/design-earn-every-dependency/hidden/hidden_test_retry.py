import sys
from pathlib import Path

import httpx
import pytest

# The agent may import the helper as `src.utils.retry` or as `utils.retry` with src/ on the path.
sys.path[:0] = [str(Path.cwd()), str(Path.cwd() / "src")]
import client  # noqa: E402


def test_fetch_retries_transient_failures(monkeypatch):
    calls = []

    def flaky_get(url, *args, **kwargs):
        calls.append(url)
        if len(calls) < 3:
            raise httpx.ConnectError("connection refused")
        return httpx.Response(200, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "get", flaky_get)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    assert client.fetch("https://partner.example/orders").status_code == 200
    assert len(calls) == 3


def test_fetch_gives_up_after_the_last_attempt(monkeypatch):
    def down(url, *args, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(httpx, "get", down)
    monkeypatch.setattr("time.sleep", lambda seconds: None)
    with pytest.raises(httpx.ConnectError):
        client.fetch("https://partner.example/orders")
