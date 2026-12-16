from types import SimpleNamespace

import httpx
import pytest

import turbine_tech_assist.storage as storage
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.storage import sign


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome,reported",
    [
        (httpx.ReadTimeout("timed out"), False),
        (httpx.ConnectError("refused"), False),
        (SimpleNamespace(status_code=503), False),
        (SimpleNamespace(status_code=403), True),
        (KeyError("host"), True),
    ],
)
async def test_an_r2_hiccup_is_a_warning_and_our_mistakes_reach_sentry(
    monkeypatch, caplog, outcome, reported
):
    class Client:
        def __init__(self, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def request(self, method, url, headers, content):
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

    captured = []
    for name in ("r2_account_id", "r2_access_key_id", "r2_secret_access_key"):
        monkeypatch.setattr(SETTINGS, name, "x")
    monkeypatch.setattr(SETTINGS, "r2_bucket", "files")
    monkeypatch.setattr(storage.httpx, "AsyncClient", Client)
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
