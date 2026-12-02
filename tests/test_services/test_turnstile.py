"""G5-25: kiểm token Cloudflare Turnstile (siteverify giả bằng httpx.MockTransport, không gọi mạng)."""

from __future__ import annotations

import httpx
import pytest

from src.config import get_settings
from src.services import turnstile
from src.services.turnstile import Verdict

HOST = "c5-app-t060.example.dev"


@pytest.fixture
def settings():
    return get_settings().model_copy(
        update={
            "turnstile_site_key": "1x00000000000000000000AA",
            "turnstile_secret_key": "test-secret",
            "turnstile_hostnames": f"{HOST}, other.example.dev",
            "turnstile_timeout_seconds": 1.0,
        }
    )


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _reply(body, status: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    return _client(handler)


OK = {"success": True, "action": "login", "hostname": HOST, "error-codes": []}


def test_enabled_needs_both_keys(settings):
    assert turnstile.enabled(settings) and turnstile.site_key(settings) == "1x00000000000000000000AA"
    for blank in ("turnstile_site_key", "turnstile_secret_key"):
        s = settings.model_copy(update={blank: "  "})
        assert not turnstile.enabled(s) and turnstile.site_key(s) is None


def test_ok_sends_secret_token_and_ip(settings):
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == turnstile.SITEVERIFY_URL and request.method == "POST"
        seen.update(httpx.QueryParams(request.content.decode()))
        return httpx.Response(200, json=OK)

    assert turnstile.verify("tok", "203.0.113.7", settings, _client(handler)) is Verdict.OK
    assert seen == {"secret": "test-secret", "response": "tok", "remoteip": "203.0.113.7"}


def test_hostname_case_insensitive_and_unchecked_when_unset(settings):
    assert turnstile.verify("tok", None, settings, _reply({**OK, "hostname": HOST.upper()})) is Verdict.OK
    s = settings.model_copy(update={"turnstile_hostnames": ""})
    assert turnstile.verify("tok", None, s, _reply({**OK, "hostname": "anything.test"})) is Verdict.OK


@pytest.mark.parametrize(
    "body",
    [
        {"success": False, "error-codes": ["invalid-input-response"]},
        {"success": False, "error-codes": ["timeout-or-duplicate"]},
        {"success": False},
        {"success": "true", "action": "login", "hostname": HOST},
        {**OK, "action": "signup"},
        {**OK, "action": None},
        {**OK, "hostname": "evil.example.com"},
    ],
    ids=["invalid", "duplicate", "no-codes", "success-not-bool", "wrong-action", "no-action", "wrong-host"],
)
def test_rejected_tokens_fail(settings, body):
    assert turnstile.verify("tok", None, settings, _reply(body)) is Verdict.FAILED


def test_cloudflare_testing_key_reply_has_no_action(settings):
    """Siteverify thật với secret thử 1x000…AA trả đúng dạng này (đã gọi thử 03/12): không có `action`."""
    body = {"success": True, "hostname": "example.com", "error-codes": [], "metadata": {"result_with_testing_key": True}}
    s = settings.model_copy(update={"turnstile_hostnames": ""})
    assert turnstile.verify("tok", None, s, _reply(body)) is Verdict.OK
    # Hostname vẫn được kiểm nếu đặt; key thật (không có metadata) vẫn bắt buộc action.
    assert turnstile.verify("tok", None, settings, _reply(body)) is Verdict.FAILED
    assert turnstile.verify("tok", None, s, _reply({**body, "metadata": {}})) is Verdict.FAILED


@pytest.mark.parametrize("token", [None, "", "x" * 2049])
def test_missing_or_oversized_token_fails_without_calling_cloudflare(settings, token):
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover - không được gọi
        raise AssertionError("không được gọi siteverify")

    assert turnstile.verify(token, None, settings, _client(handler)) is Verdict.FAILED


def _raise(exc: Exception) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    return _client(handler)


@pytest.mark.parametrize(
    "client",
    [
        pytest.param(lambda: _raise(httpx.ConnectTimeout("t")), id="timeout"),
        pytest.param(lambda: _raise(httpx.ConnectError("dns")), id="network"),
        pytest.param(lambda: _reply({"oops": 1}, status=502), id="http-502"),
        pytest.param(lambda: _client(lambda r: httpx.Response(200, text="<html>")), id="not-json"),
        pytest.param(lambda: _reply(["list"]), id="json-not-object"),
        pytest.param(lambda: _reply({"success": False, "error-codes": ["internal-error"]}), id="internal-error"),
        pytest.param(lambda: _reply({"success": False, "error-codes": ["invalid-input-secret"]}), id="bad-secret"),
    ],
)
def test_cloudflare_unavailable_is_fail_open(settings, client):
    """Quyết định 02/12: Cloudflare không trả lời được thì cho qua (người gọi ghi audit captcha=unavailable)."""
    assert turnstile.verify("tok", None, settings, client()) is Verdict.UNAVAILABLE
