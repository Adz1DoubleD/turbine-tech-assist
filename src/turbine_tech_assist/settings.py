"""Start-up settings and their environment variables."""

import os
from types import SimpleNamespace
from typing import Any

ENV_VARS = {
    "name": "SITE_NAME",
    "wtg_prefix": "WTG_PREFIX",
    "part_no_label": "PART_NO_LABEL",
    "stock_no_label": "STOCK_NO_LABEL",
    "location_label": "LOCATION_LABEL",
    "owner_id": "OWNER_ID",
    "owner_email": "OWNER_EMAIL",
    "secret_key": "SECRET_KEY",
    "db_url": "DB_URL",
    "timezone": "TIMEZONE",
    "cefas_buoy": "CEFAS_BUOY",
    "windquest_location": "WINDQUEST_LOCATION",
    "website_url": "WEBSITE_URL",
    "windquest_api_key": "WINDQUEST_API_KEY",
    "windquest_api_token": "WINDQUEST_API_TOKEN",
    "test_mode": "TEST_MODE",
    "smtp_user": "SMTP_USER",
    "smtp_password": "SMTP_PASSWORD",
    "smtp_host": "SMTP_HOST",
    "smtp_port": "SMTP_PORT",
    "smtp_from": "SMTP_FROM",
    "r2_account_id": "R2_ACCOUNT_ID",
    "r2_access_key_id": "R2_ACCESS_KEY_ID",
    "r2_secret_access_key": "R2_SECRET_ACCESS_KEY",
    "r2_bucket": "R2_BUCKET",
    "allowed_email_domains": "ALLOWED_EMAIL_DOMAINS",
}

SETTINGS = SimpleNamespace(
    name="Turbine Tech Assist",
    wtg_prefix="",
    part_no_label="Part No",
    stock_no_label="Stock No",
    location_label="Location",
    owner_id=None,
    owner_email=None,
    secret_key=None,
    db_url=None,
    env_prefix="",
    timezone="Europe/London",
    content=None,
    content_items=None,
    files_dir=None,
    cefas_buoy=None,
    windquest_api_key=None,
    windquest_api_token=None,
    windquest_location=None,
    website_url=None,
    test_mode=False,
    smtp_user=None,
    smtp_password=None,
    smtp_host="smtp.gmail.com",
    smtp_port="587",
    smtp_from=None,
    r2_account_id=None,
    r2_access_key_id=None,
    r2_secret_access_key=None,
    r2_bucket=None,
    allowed_email_domains=None,
)


def setup(env_prefix: str = "", **options: Any) -> None:
    unknown = set(options) - set(vars(SETTINGS)) | (
        set(options) & {"content", "content_items", "env_prefix"}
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
