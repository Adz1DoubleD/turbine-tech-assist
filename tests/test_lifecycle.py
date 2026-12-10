from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist
from turbine_tech_assist.settings import SETTINGS


@pytest.fixture
def no_db(monkeypatch):
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    monkeypatch.setattr(turbine_tech_assist, "close_db", AsyncMock())
    monkeypatch.setattr(turbine_tech_assist, "email_news", AsyncMock())
    monkeypatch.setattr(
        turbine_tech_assist, "account_get", AsyncMock(return_value=None)
    )
    for name in ("db_url", "secret_key", "owner_id", "owner_email"):
        monkeypatch.setattr(SETTINGS, name, None)


@pytest.mark.asyncio
async def test_start_needs_a_database_a_secret_and_an_owner(no_db):
    with pytest.raises(ValueError) as e:
        await turbine_tech_assist.start_turbine_tech_assist("SITE_")

    assert str(e.value) == (
        "Turbine Tech Assist needs these settings: SITE_DB_URL, SITE_SECRET_KEY, "
        "SITE_OWNER_EMAIL"
    )


@pytest.mark.asyncio
async def test_start_loads_everything_and_needs_no_bot(no_db):
    await turbine_tech_assist.start_turbine_tech_assist(
        db_url="mysql://u:p@h/ts", secret_key="s", owner_email="boss@example.com"
    )

    turbine_tech_assist.init_turbine_tech_assist_db.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_the_owner_email_finds_the_owners_account(monkeypatch, no_db):
    monkeypatch.setattr(
        turbine_tech_assist,
        "account_get",
        AsyncMock(return_value={"user_id": 1000000000000007}),
    )

    await turbine_tech_assist.start_turbine_tech_assist(
        db_url="mysql://u:p@h/ts", secret_key="s", owner_email=" Boss@Example.com "
    )

    turbine_tech_assist.account_get.assert_awaited_once_with(email="boss@example.com")
    assert SETTINGS.owner_id == "1000000000000007"


@pytest.mark.asyncio
async def test_the_owner_is_set_by_email_only(no_db):
    with pytest.raises(TypeError, match="Unknown"):
        await turbine_tech_assist.start_turbine_tech_assist(
            db_url="mysql://u:p@h/ts", secret_key="s", owner_id="42"
        )

    await turbine_tech_assist.start_turbine_tech_assist(
        db_url="mysql://u:p@h/ts", secret_key="s", owner_email="new@example.com"
    )
    assert SETTINGS.owner_id is None


@pytest.mark.asyncio
async def test_stop_closes_the_database(no_db):
    await turbine_tech_assist.stop_turbine_tech_assist()

    turbine_tech_assist.close_db.assert_awaited_once()


def test_the_public_api_is_website_only():
    assert set(turbine_tech_assist.__all__) == {
        "add_web_routes",
        "start_turbine_tech_assist",
        "stop_turbine_tech_assist",
    }


@pytest.mark.asyncio
async def test_standalone_prints_missing_settings_without_a_traceback(
    monkeypatch, capsys
):
    import turbine_tech_assist.__main__ as standalone

    monkeypatch.setattr(standalone, "load_dotenv", lambda *a, **k: None)
    monkeypatch.setattr(standalone.sentry_sdk, "init", lambda **k: None)
    monkeypatch.setattr(
        standalone,
        "start_turbine_tech_assist",
        AsyncMock(
            side_effect=ValueError("Turbine Tech Assist needs these settings: X")
        ),
    )

    await standalone.main()

    assert "❌ Turbine Tech Assist needs these settings: X" in capsys.readouterr().out
