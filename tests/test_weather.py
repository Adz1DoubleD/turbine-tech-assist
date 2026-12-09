import pytest

import turbine_tech_assist.weather as wq


def buttons(block):
    return [
        (b.text, b.callback_data or b.url)
        for row in block["reply_markup"].inline_keyboard
        for b in row
    ]


@pytest.mark.parametrize("buoy", [None, "BUOY1"])
@pytest.mark.asyncio
async def test_weather_block_keyboard(monkeypatch, buoy):
    async def data(**k):
        return "WEATHER", None

    monkeypatch.setattr(wq.weather_assist, "get_weather", data)
    monkeypatch.setattr(wq.SETTINGS, "cefas_buoy", buoy)

    block = await wq.weather_block()

    expected = [("📅 View Tomorrow", "turbine:weather:tomorrow")]
    if buoy:
        expected.append(
            ("🌍 Cefas Wavenet", "https://wavenet.cefas.co.uk/details/BUOY1/INT")
        )
    expected += [
        ("🔄 Refresh", "turbine:weather"),
        ("🔙 Back", "turbine:home"),
    ]
    assert block["text"] == "WEATHER"
    assert buttons(block) == expected


@pytest.mark.asyncio
async def test_weather_block_for_host_bot(monkeypatch):
    async def data(**k):
        return "WEATHER", None

    monkeypatch.setattr(wq.weather_assist, "get_weather", data)

    block = await wq.weather_block(
        is_tomorrow=True, base="weather:work", back=None, close=True
    )

    assert buttons(block) == [
        ("☀️ View Today", "weather:work"),
        ("🔄 Refresh", "weather:work:tomorrow"),
        ("❌ Close", "cancel"),
    ]


@pytest.mark.parametrize(
    "data, tomorrow",
    [
        ("turbine:weather", False),
        ("turbine:weather:tomorrow", True),
    ],
)
@pytest.mark.asyncio
async def test_handle_button_sends_block(monkeypatch, data, tomorrow):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    seen = {}

    async def block(is_tomorrow=False, **k):
        seen["tomorrow"] = is_tomorrow
        return {"text": "W", "image": None, "reply_markup": None}

    monkeypatch.setattr(wq, "weather_block", block)
    query = SimpleNamespace(
        data=data, message=SimpleNamespace(text="old"), edit_message_text=AsyncMock()
    )

    await wq.handle_button(SimpleNamespace(callback_query=query), SimpleNamespace())

    assert seen["tomorrow"] is tomorrow
    assert query.edit_message_text.await_args.kwargs["text"] == "W"


@pytest.mark.asyncio
async def test_the_bots_settings_are_passed_to_weather_assist(monkeypatch):
    from turbine_tech_assist.settings import SETTINGS

    seen = {}

    async def data(tomorrow=False, brief=False):
        seen.update(vars(wq.weather_assist.SETTINGS))
        return "W", None

    monkeypatch.setattr(wq.weather_assist, "get_weather", data)
    for name, value in {
        "cefas_buoy": "B9",
        "windquest_api_key": "k",
        "windquest_api_token": "t",
        "windquest_location": "Site",
        "timezone": "UTC",
    }.items():
        monkeypatch.setattr(SETTINGS, name, value)
        monkeypatch.setattr(wq.weather_assist.SETTINGS, name, None)

    await wq.weather_block()

    assert seen == {
        "cefas_buoy": "B9",
        "windquest_api_key": "k",
        "windquest_api_token": "t",
        "windquest_location": "Site",
        "timezone": "UTC",
    }
