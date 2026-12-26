from types import SimpleNamespace

import aiohttp
import pytest

import turbine_tech_assist.storage as storage
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.storage import sign


def fake_r2(monkeypatch, outcome, sent=None):
    class Answer:
        async def __aenter__(self):
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        async def __aexit__(self, *exc):
            return False

    class Session:
        def __init__(self, timeout):
            assert timeout.connect == 60 and timeout.sock_read == 60

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        def request(self, method, url, headers, data, skip_auto_headers):
            if sent is not None:
                sent.append((method, url, headers, data, skip_auto_headers))
            return Answer()

    for name in ("r2_account_id", "r2_access_key_id", "r2_secret_access_key"):
        monkeypatch.setattr(SETTINGS, name, "x")
    monkeypatch.setattr(SETTINGS, "r2_bucket", "files")
    monkeypatch.setattr(storage.aiohttp, "ClientSession", Session)


def answer(status, body=b""):
    async def read():
        return body

    return SimpleNamespace(status=status, read=read)


@pytest.mark.asyncio
async def test_r2_sends_uploads_and_hands_back_downloads(monkeypatch):
    sent = []
    fake_r2(monkeypatch, answer(200, b"photo"), sent)

    assert await storage.r2("GET", "photos/a b.jpg") == b"photo"
    assert await storage.r2("PUT", "photos/a.jpg", b"x", "image/jpeg") == b"ok"

    method, url, headers, data, skip = sent[0]
    assert (method, url, data) == (
        "GET",
        "https://x.r2.cloudflarestorage.com/files/photos/a%20b.jpg",
        None,
    )
    assert "content-type" not in headers and skip == ("Content-Type",)
    method, url, headers, data, skip = sent[1]
    assert (method, data, headers["content-type"]) == ("PUT", b"x", "image/jpeg")
    assert headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=x/")


@pytest.mark.asyncio
async def test_r2_says_nothing_about_a_missing_file(monkeypatch, caplog):
    captured = []
    fake_r2(monkeypatch, answer(404))
    monkeypatch.setattr(
        storage.sentry_sdk, "capture_message", lambda text, **k: captured.append(text)
    )

    assert await storage.r2("DELETE", "photos/a.jpg") is None
    assert not captured and not caplog.records


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome,reported",
    [
        (TimeoutError("timed out"), False),
        (aiohttp.ClientConnectionError("refused"), False),
        (answer(503), False),
        (answer(403), True),
        (KeyError("host"), True),
    ],
)
async def test_an_r2_hiccup_is_a_warning_and_our_mistakes_reach_sentry(
    monkeypatch, caplog, outcome, reported
):
    captured = []
    fake_r2(monkeypatch, outcome)
    monkeypatch.setattr(storage.sentry_sdk, "capture_exception", captured.append)
    monkeypatch.setattr(
        storage.sentry_sdk, "capture_message", lambda text, **k: captured.append(text)
    )

    assert await storage.r2("GET", "photos/a.jpg") is None

    warned = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(captured) == int(reported) and len(warned) == int(not reported)


def test_signing_matches_amazons_published_example():
    headers = {
        "Host": "examplebucket.s3.amazonaws.com",
        "Range": "bytes=0-9",
        "x-amz-content-sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "x-amz-date": "20130524T000000Z",
    }

    auth = sign(
        "GET",
        "examplebucket.s3.amazonaws.com",
        "/test.txt",
        headers,
        headers["x-amz-content-sha256"],
        "us-east-1",
        "AKIAIOSFODNN7EXAMPLE",
        "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
    )

    assert auth == (
        "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/"
        "aws4_request, SignedHeaders=host;range;x-amz-content-sha256;x-amz-date, "
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41"
    )
