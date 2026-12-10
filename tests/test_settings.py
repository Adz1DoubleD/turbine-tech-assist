import pytest

from turbine_tech_assist.helpers import is_test_mode
from turbine_tech_assist.settings import (
    ENV_VARS,
    SETTINGS,
    setup,
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ENV_VARS.values():
        monkeypatch.delenv(var, raising=False)
        monkeypatch.delenv(f"TURBINE_TECH_ASSIST_{var}", raising=False)
    monkeypatch.delenv("TURBINE_TECH_ASSIST_NAME", raising=False)


def test_setup_reads_its_own_environment(monkeypatch):
    for var, value in {
        "SITE_NAME": "Site Turbine Tech Assist",
        "WTG_PREFIX": "ST",
        "SECRET_KEY": "s3cret",
        "OWNER_EMAIL": "boss@example.com",
        "DB_URL": "mysql://u:p@h/ts",
        "TIMEZONE": "UTC",
        "CEFAS_BUOY": "BUOY1",
        "WINDQUEST_LOCATION": "Site 1",
        "WINDQUEST_API_KEY": "key",
        "WINDQUEST_API_TOKEN": "tok",
        "ALLOWED_EMAIL_DOMAINS": "example.com",
    }.items():
        monkeypatch.setenv(var, value)

    setup()

    assert (SETTINGS.name, SETTINGS.wtg_prefix) == ("Site Turbine Tech Assist", "ST")
    assert SETTINGS.secret_key == "s3cret" and "OWNER_ID" not in ENV_VARS.values()
    assert (SETTINGS.owner_email, SETTINGS.timezone) == ("boss@example.com", "UTC")
    assert SETTINGS.db_url == "mysql://u:p@h/ts"
    assert (SETTINGS.cefas_buoy, SETTINGS.windquest_location) == ("BUOY1", "Site 1")
    assert (SETTINGS.windquest_api_key, SETTINGS.windquest_api_token) == ("key", "tok")
    assert SETTINGS.allowed_email_domains == "example.com"


def test_the_old_bot_settings_are_gone():
    for name in ("token", "alerts_chat_id", "files_repo", "announce_updates"):
        assert not hasattr(SETTINGS, name)
    assert "BOT_TOKEN" not in ENV_VARS.values()
    with pytest.raises(TypeError, match="Unknown"):
        setup(token="123:abc")


def test_a_host_prefix_reads_only_the_prefixed_names(monkeypatch):
    monkeypatch.setattr(SETTINGS, "secret_key", None)
    monkeypatch.setattr(SETTINGS, "owner_email", None)
    monkeypatch.setenv("SECRET_KEY", "host-own")
    monkeypatch.setenv("SITE_OWNER_EMAIL", "boss@example.com")

    setup("SITE_")

    assert SETTINGS.secret_key is None
    assert SETTINGS.owner_email == "boss@example.com"
    assert SETTINGS.env_prefix == "SITE_"


def test_a_host_reads_the_prefixed_windquest_names(monkeypatch):
    monkeypatch.setenv("TURBINE_TECH_ASSIST_WINDQUEST_API_KEY", "new-key")

    setup("TURBINE_TECH_ASSIST_")

    assert SETTINGS.windquest_api_key == "new-key"


def test_the_part_number_labels_default_and_can_be_renamed(monkeypatch):
    monkeypatch.setattr(SETTINGS, "part_no_label", "Part No")
    monkeypatch.setattr(SETTINGS, "stock_no_label", "Stock No")

    setup("TURBINE_TECH_ASSIST_")

    assert (SETTINGS.part_no_label, SETTINGS.stock_no_label) == ("Part No", "Stock No")

    monkeypatch.setenv("TURBINE_TECH_ASSIST_PART_NO_LABEL", "Maker No")
    monkeypatch.setenv("TURBINE_TECH_ASSIST_STOCK_NO_LABEL", "Store No")

    setup("TURBINE_TECH_ASSIST_")

    assert (SETTINGS.part_no_label, SETTINGS.stock_no_label) == ("Maker No", "Store No")


def test_setup_arguments_override_environment(monkeypatch):
    monkeypatch.setenv("BOT_NAME", "From Env")

    setup(name="From Code", files_dir="/media")

    assert SETTINGS.name == "From Code"
    assert SETTINGS.files_dir == "/media"


def test_blank_environment_values_are_ignored(monkeypatch):
    monkeypatch.setattr(SETTINGS, "name", "Kept")
    monkeypatch.setenv("BOT_NAME", "")

    setup()

    assert SETTINGS.name == "Kept"


@pytest.mark.parametrize(
    "value,expected",
    [("1", True), ("true", True), ("on", True), (True, True)]
    + [("0", False), ("false", False), ("", False), (False, False), (None, False)],
)
def test_test_mode_values(monkeypatch, value, expected):
    monkeypatch.setattr(SETTINGS, "test_mode", value)

    assert is_test_mode() is expected


def test_test_mode_is_off_without_the_variable(monkeypatch):
    monkeypatch.setattr(SETTINGS, "test_mode", False)
    monkeypatch.delenv("DYNO", raising=False)

    setup()

    assert is_test_mode() is False


def test_test_mode_is_read_from_the_environment(monkeypatch):
    monkeypatch.setattr(SETTINGS, "test_mode", False)
    monkeypatch.setenv("TEST_MODE", "1")

    setup()

    assert is_test_mode() is True


def test_stray_spaces_around_a_setting_are_ignored(monkeypatch):
    monkeypatch.setenv("TURBINE_TECH_ASSIST_CEFAS_BUOY", "  BUOY1 ")
    monkeypatch.setenv("TURBINE_TECH_ASSIST_WINDQUEST_LOCATION", " ")

    setup("TURBINE_TECH_ASSIST_")

    assert SETTINGS.cefas_buoy == "BUOY1"
    assert SETTINGS.windquest_location != " "
