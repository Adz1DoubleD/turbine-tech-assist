"""Photos and PDFs kept in Cloudflare R2, through its S3 API with signed requests."""

import hashlib
import hmac
import logging
from datetime import UTC, datetime
from urllib.parse import quote

import aiohttp
import sentry_sdk

from .settings import SETTINGS


def sign(
    method: str,
    host: str,
    path: str,
    headers: dict[str, str],
    payload_hash: str,
    region: str,
    key_id: str,
    secret: str,
) -> str:
    amz_date = headers["x-amz-date"]
    names = sorted(k.lower() for k in headers)
    lower = {k.lower(): v.strip() for k, v in headers.items()}
    canonical = "\n".join(
        [
            method,
            path,
            "",
            "".join(f"{k}:{lower[k]}\n" for k in names),
            ";".join(names),
            payload_hash,
        ]
    )
    scope = f"{amz_date[:8]}/{region}/s3/aws4_request"
    to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical.encode()).hexdigest(),
        ]
    )
    key = f"AWS4{secret}".encode()
    for part in (amz_date[:8], region, "s3", "aws4_request"):
        key = hmac.new(key, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(key, to_sign.encode(), hashlib.sha256).hexdigest()
    return (
        f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, "
        f"SignedHeaders={';'.join(names)}, Signature={signature}"
    )


async def r2(method: str, key: str, data: bytes = b"", kind: str = "") -> bytes | None:
    if not (
        SETTINGS.r2_account_id
        and SETTINGS.r2_access_key_id
        and SETTINGS.r2_secret_access_key
        and SETTINGS.r2_bucket
    ):
        return None
    host = f"{SETTINGS.r2_account_id}.r2.cloudflarestorage.com"
    path = "/" + quote(f"{SETTINGS.r2_bucket}/{key}", safe="/-_.~")
    payload_hash = hashlib.sha256(data).hexdigest()
    headers = {
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        **({"content-type": kind} if kind else {}),
    }
    headers["authorization"] = sign(
        method,
        host,
        path,
        headers,
        payload_hash,
        "auto",
        SETTINGS.r2_access_key_id,
        SETTINGS.r2_secret_access_key,
    )
    try:
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=None, connect=60, sock_read=60)
        ) as session:
            async with session.request(
                method,
                f"https://{host}{path}",
                headers=headers,
                data=data or None,
                skip_auto_headers=("Content-Type",),
            ) as response:
                status, body = response.status, await response.read()
    except (aiohttp.ClientError, TimeoutError) as e:
        logging.warning("Turbine Tech Assist R2 %s didn't answer: %r", method, e)
        return None
    except Exception as e:
        sentry_sdk.capture_exception(e)
        return None
    if status in (200, 204):
        return body if method == "GET" else b"ok"
    if status == 429 or status >= 500:
        logging.warning("Turbine Tech Assist R2 %s failed: HTTP %s", method, status)
    elif status != 404:
        sentry_sdk.capture_message(
            f"Turbine Tech Assist R2 {method} failed: HTTP {status}",
            level="warning",
        )
    return None
