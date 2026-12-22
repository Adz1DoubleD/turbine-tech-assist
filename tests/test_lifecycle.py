from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist
from turbine_tech_assist.settings import SETTINGS


@pytest.fixture
def no_db(monkeypatch):
    monkeypatch.setattr(turbine_tech_assist, "init_turbine_tech_assist_db", AsyncMock())
    monkeypatch.setattr(turbine_tech_assist, "close_db", AsyncMock())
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
        "turbine_tile",
    }


@pytest.mark.asyncio
async def test_standalone_prints_missing_settings_without_a_traceback(
    monkeypatch, capsys
):
    import turbine_tech_assist.__main__ as standalone

    monkeypatch.setattr(standalone, "load_dotenv", lambda *a, **k: None)
    sentry = {}
    monkeypatch.setattr(standalone.sentry_sdk, "init", lambda **k: sentry.update(k))
    monkeypatch.setattr(
        standalone,
        "start_turbine_tech_assist",
        AsyncMock(
            side_effect=ValueError("Turbine Tech Assist needs these settings: X")
        ),
    )

    await standalone.main()

    assert "❌ Turbine Tech Assist needs these settings: X" in capsys.readouterr().out
    assert sentry["release"].startswith("turbine-tech-assist@")
    assert [type(i).__name__ for i in sentry["integrations"]] == ["AsyncioIntegration"]


def test_the_tile_shows_alerts_while_things_wait_for_the_owner(monkeypatch):
    from turbine_tech_assist.store import DATA

    monkeypatch.setattr(SETTINGS, "owner_id", 7)
    monkeypatch.setattr(SETTINGS, "website_url", "https://turbine.example/")
    monkeypatch.setattr(DATA, "requests", {"access": {1: "a"}, "name": {}})
    monkeypatch.setattr(DATA, "waiting", [{"kind": "code", "id": 3}])
    monkeypatch.setattr(DATA, "feedback_unread", 2)
    monkeypatch.setattr(DATA, "unread_notes", {7: 4, 8: 9})
    monkeypatch.setattr(DATA, "unseen_replies", {7: 1, 8: 5})
    monkeypatch.setattr(DATA, "people_unread", 2)

    tile = turbine_tech_assist.turbine_tile()
    assert tile["href"] == "https://turbine.example/"
    assert tile["note"] == "11 alerts"
    assert DATA.admin_waiting(owner=True) == 6 and DATA.admin_waiting(owner=False) == 1
    assert turbine_tech_assist.turbine_tile("/t/")["href"] == "/t/"

    monkeypatch.setattr(SETTINGS, "website_url", None)
    monkeypatch.setattr(DATA, "requests", {"access": {}, "name": {}})
    monkeypatch.setattr(DATA, "waiting", [])
    monkeypatch.setattr(DATA, "feedback_unread", 0)
    monkeypatch.setattr(DATA, "unread_notes", {7: 1})
    monkeypatch.setattr(DATA, "unseen_replies", {})
    monkeypatch.setattr(DATA, "people_unread", 0)
    tile = turbine_tech_assist.turbine_tile()
    assert tile["note"] == "1 alert" and tile["href"] == "/turbine-tech-assist/"
