import io

import pytest

import turbine_tech_assist.weather as wq
from turbine_tech_assist.settings import SETTINGS

VALUES = {
    "cefas_buoy": "B9",
    "windquest_api_key": "k",
    "windquest_api_token": "t",
    "windquest_location": "Site",
    "timezone": "UTC",
}


@pytest.fixture
def site_settings(monkeypatch):
    for name, value in VALUES.items():
        monkeypatch.setattr(SETTINGS, name, value)
        monkeypatch.setattr(wq.weather_assist.SETTINGS, name, None)


@pytest.mark.asyncio
async def test_the_sites_settings_are_passed_to_weather_assist(
    monkeypatch, site_settings
):
    seen = {}

    async def get_weather(tomorrow=False, brief=False):
        seen.update(vars(wq.weather_assist.SETTINGS), tomorrow=tomorrow)
        return "W", io.BytesIO(b"png")

    monkeypatch.setattr(wq.weather_assist, "get_weather", get_weather)

    text, image = await wq.get_weather(tomorrow=True)

    assert (text, image.getvalue()) == ("W", b"png")
    assert seen == {**VALUES, "tomorrow": True}


def test_the_cefas_link_uses_the_sites_buoy(site_settings):
    assert wq.cefas_page_url() == "https://wavenet.cefas.co.uk/details/B9/INT"


@pytest.mark.parametrize(
    ("buoy", "key", "enabled"),
    [(None, None, False), ("B1", None, True), (None, "k", True)],
)
def test_weather_shows_only_when_set_up(monkeypatch, buoy, key, enabled):
    monkeypatch.setattr(SETTINGS, "cefas_buoy", buoy)
    monkeypatch.setattr(SETTINGS, "windquest_api_key", key)

    assert wq.is_enabled() is enabled
