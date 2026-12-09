"""Start-up settings and their environment variables."""

import os
from types import SimpleNamespace
from typing import Any

NOISE_FILTERS = (
    "httpx.ReadError",
    "RemoteProtocolError",
    "Timed out",
    "Query is too old",
    "query id is invalid",
    "Task was destroyed",
    "Bad Gateway",
    "Conflict: terminated by other getUpdates",
    "Service Unavailable",
    "Network is unreachable",
    "ConnectError",
    "Request timeout",
    "Internal Server Error",
    "Gateway Timeout",
    "Message is not modified",
    "BrokenPipeError",
    "Broken pipe",
)

ENV_VARS = {
    "name": "BOT_NAME",
    "wtg_prefix": "WTG_PREFIX",
    "part_no_label": "PART_NO_LABEL",
    "stock_no_label": "STOCK_NO_LABEL",
    "location_label": "LOCATION_LABEL",
    "token": "BOT_TOKEN",
    "owner_id": "OWNER_ID",
    "alerts_chat_id": "ALERTS_CHAT_ID",
    "db_url": "DB_URL",
    "timezone": "TIMEZONE",
    "cefas_buoy": "CEFAS_BUOY",
    "windquest_location": "WINDQUEST_LOCATION",
    "website_url": "WEBSITE_URL",
    "windquest_api_key": "WINDQUEST_API_KEY",
    "windquest_api_token": "WINDQUEST_API_TOKEN",
    "test_mode": "TEST_MODE",
    "announce_updates": "ANNOUNCE_UPDATES",
    "files_repo": "FILES_REPO",
    "files_repo_branch": "FILES_REPO_BRANCH",
    "files_repo_token": "FILES_REPO_TOKEN",
    "smtp_user": "SMTP_USER",
    "smtp_password": "SMTP_PASSWORD",
    "smtp_host": "SMTP_HOST",
    "smtp_port": "SMTP_PORT",
    "r2_account_id": "R2_ACCOUNT_ID",
    "r2_access_key_id": "R2_ACCESS_KEY_ID",
    "r2_secret_access_key": "R2_SECRET_ACCESS_KEY",
    "r2_bucket": "R2_BUCKET",
    "moved": "MOVED",
    "allowed_email_domains": "ALLOWED_EMAIL_DOMAINS",
}

SETTINGS = SimpleNamespace(
    name="Turbine Tech Assist",
    wtg_prefix="",
    part_no_label="Part No",
    stock_no_label="Stock No",
    location_label="Location",
    token=None,
    owner_id=None,
    db_url=None,
    env_prefix="",
    alerts_chat_id=None,
    timezone="Europe/London",
    noise_filters=NOISE_FILTERS,
    notify_settings={},
    content=None,
    content_items=None,
    files_dir=None,
    cefas_buoy=None,
    windquest_api_key=None,
    windquest_api_token=None,
    windquest_location=None,
    website_url=None,
    test_mode=False,
    announce_updates=True,
    files_repo=None,
    files_repo_branch="main",
    files_repo_token=None,
    smtp_user=None,
    smtp_password=None,
    smtp_host="smtp.gmail.com",
    smtp_port="587",
    r2_account_id=None,
    r2_access_key_id=None,
    r2_secret_access_key=None,
    r2_bucket=None,
    moved=False,
    allowed_email_domains=None,
)

NOTIFY_DEFAULTS = {"added": 1, "edited": 0, "deleted": 1}


def setup(env_prefix: str = "", **options: Any) -> None:
    unknown = set(options) - set(vars(SETTINGS)) | (
        set(options) & {"content", "content_items", "notify_settings", "env_prefix"}
    )
    if unknown:
        raise TypeError(f"Unknown Turbine Tech Assist settings: {sorted(unknown)}")
    SETTINGS.env_prefix = env_prefix
    for name, var in ENV_VARS.items():
        value = os.environ.get(f"{env_prefix}{var}")
        if value:
            setattr(SETTINGS, name, value)
    for name, value in options.items():
        setattr(SETTINGS, name, value)


SKIPPED_WORDS = [
    "bracket",
    "support",
    "hose",
    "pipe",
    "cover",
    "plate",
    "cable",
    "seal",
    "kit",
    "fitting",
]
