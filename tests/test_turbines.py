import asyncio
import html
import json
import shutil
import subprocess
from datetime import datetime, time, timedelta
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import aiohttp
import pytest
from weather_assist import Tide, WaterLevel, WaterPoint

from site_setup import form_token, signed_in
from turbine_tech_assist import site_map, turbines
from turbine_tech_assist.actions import tidal as tidal_actions
from turbine_tech_assist.actions.transfers import read_import
from turbine_tech_assist.db.wtgs import WTG_MARKS
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA

HOME = "/turbine-tech-assist/"
TURBINE = {
    "serial": 1,
    "ip": "192.0.2.11",
    "latitude": None,
    "longitude": None,
    "aviation_light": True,
    "navigation_light": True,
    "fog_horn": False,
    "bank_height": 0.0,
}


def tides_from(day, count=8):
    start = datetime.combine(day, time(0), tzinfo=ZoneInfo("Europe/London"))
    return [
        Tide(start + timedelta(hours=6 * i), "High" if i % 2 else "Low", 4.0 * (i % 2))
        for i in range(count + 1)
    ]


@pytest.fixture
def tidal(monkeypatch, site):
    monkeypatch.setattr(SETTINGS, "wtg_prefix", "WT")
    monkeypatch.setitem(DATA.turbines, "WTA01", dict(TURBINE))
    site.vessels = [
        {"id": 1, "name": "Boat One", "draft": 1.0, "sail_time": "06:00"},
        {"id": 2, "name": "Deep Boat", "draft": 5.0, "sail_time": "06:00"},
    ]
    today = datetime.now(ZoneInfo("Europe/London")).date()
    get_tides = AsyncMock(return_value=tides_from(today))
    monkeypatch.setattr(turbines.weather, "get_tides", get_tides)
    monkeypatch.setattr(
        turbines.weather, "get_water_levels", AsyncMock(return_value=[])
    )
    return get_tides


async def test_the_farms_own_water_level_is_used_when_there_is_one(
    monkeypatch, client, tidal
):
    DATA.turbines["WTA01"].update(latitude=51.6, longitude=1.5)
    now = datetime.now(ZoneInfo("Europe/London")).replace(
        minute=0, second=0, microsecond=0
    )
    start = now.replace(hour=0)
    hourly = [
        WaterLevel(start + timedelta(hours=h), -1.0 if h % 12 < 6 else 1.0, 0.4)
        for h in range(72)
    ]
    far = WaterPoint("Far away", 51.0, 1.0, hourly)
    near = WaterPoint("L11", 51.61, 1.51, hourly)
    turbines.weather.get_water_levels.return_value = [far, near]

    text = await page(client)

    assert "hourly water level at L11, storm surge included (now +0.4 m)" in text
    assert "mean sea level 2.7 m above Chart Datum (an estimate)" in text
    tidal.assert_not_awaited()

    monkeypatch.setattr(DATA, "msl_above_cd", 3.0)
    text = await page(client)

    assert "mean sea level 3 m above Chart Datum." in text


async def page(client, q="A1"):
    r = await client.get(f"{HOME}wtg", params={"q": q}, headers=await signed_in(client))
    return await r.text()


async def test_a_turbine_lists_its_lights_and_fog_horn(client, tidal):
    text = await page(client)

    assert "<div class='card'><b>Aviation light</b></div>" in text
    assert "<div class='card'><b>Navigation light</b></div>" in text
    assert "Fog horn" not in text
    assert "<b>Tidal:</b> 0 m above Chart Datum" in text
    assert "/tidal/WTA01'>Edit</a>" not in text


async def test_a_tidal_turbine_shows_when_each_vessel_can_reach_it(client, tidal):
    text = await page(client)

    assert "<h2>Estimated access today" in text
    assert "<h2>Estimated access tomorrow" in text
    assert "<b>Boat One</b> <span class='muted'>(06:00)</span>" in text
    assert "needs" not in text
    assert text.count("06:00–09:00, 15:00–16:00") == 2
    assert text.count("No access") == 2
    assert "1 m under the keel" in text


async def test_access_says_so_when_tide_times_are_missing(client, tidal):
    tidal.return_value = []

    text = await page(client)

    assert text.count("Tide times not available") == 4


async def test_a_shift_already_under_way_uses_the_tides_from_now_on(
    monkeypatch, client, tidal
):
    noon = datetime.combine(
        datetime.now(ZoneInfo("Europe/London")).date(),
        time(12),
        tzinfo=ZoneInfo("Europe/London"),
    )

    class AtNoon(datetime):
        @classmethod
        def now(cls, tz=None):
            return noon

    monkeypatch.setattr(turbines, "datetime", AtNoon)
    events = tides_from(noon.date())
    tidal.return_value = [
        Tide(t.time + timedelta(hours=7), t.kind, t.height) for t in events
    ]

    text = await page(client)

    assert text.count("10:00–16:00") == 2
    assert "Tide times not available" not in text


async def test_a_turbine_that_is_not_tidal_has_no_access_times(client, tidal):
    DATA.turbines["WTA01"]["bank_height"] = None

    text = await page(client)

    assert "Estimated access" not in text and "Tidal:" not in text
    tidal.assert_not_awaited()


@pytest.mark.parametrize(
    ("marks", "problem"),
    [
        ("yes,,Y,yes,1.2", None),
        ("maybe,,,,", "aviation_light must be yes, no or blank"),
        (",,,,deep", "bank_height must be metres"),
        (",,,,30", "bank_height must be -20 to 20"),
    ],
)
def test_turbine_markings_are_checked_on_import(monkeypatch, marks, problem):
    monkeypatch.setattr(SETTINGS, "wtg_prefix", "WT")
    data = (
        "name,serial,ip,aviation_light,navigation_light,fog_horn,wave_radar,"
        "bank_height\n"
        f"WTA01,1,192.0.2.11,{marks}\n"
    )

    rows, errors = read_import("wtgs", "turbines.csv", data.encode())

    if problem:
        assert problem in " ".join(errors)
    else:
        assert errors == []
        assert {k: rows[0][k] for k in (*WTG_MARKS, "bank_height")} == {
            "aviation_light": True,
            "navigation_light": False,
            "fog_horn": True,
            "wave_radar": True,
            "bank_height": 1.2,
        }


async def test_the_water_under_the_keel_comes_from_the_vessels_page(
    client, site, tidal
):
    site.keel_clearance = 0.5

    text = await page(client)

    assert text.count("06:00–09:25, 14:35–16:00") == 2
    assert "0.5 m under the keel" in text


@pytest.fixture
def banks(monkeypatch, site, tidal):
    site.admins[4444] = "admin"
    DATA.turbines["WTA02"] = {**TURBINE, "bank_height": None}
    DATA.turbines["WTOSS1"] = {**TURBINE, "bank_height": None}
    saved = []

    async def wtg_bank_set(wtg, height):
        saved.append((wtg, height))

    monkeypatch.setattr(tidal_actions, "wtg_bank_set", wtg_bank_set)
    yield saved
    del DATA.turbines["WTA02"], DATA.turbines["WTOSS1"]


async def admin_post(client, path, data):
    headers = await signed_in(client, 4444)
    token = await form_token(client, headers)
    return await client.post(
        f"{HOME}{path}", data={"csrf": token, **data}, headers=headers
    )


@pytest.mark.parametrize(
    ("typed", "message", "saved"),
    [
        ("2,85 m", "Mean sea level is now 2.85 m above Chart Datum.", 2.85),
        ("deep", "must be a number of metres", None),
        ("12", "must be 0 to 10 m", None),
    ],
)
async def test_an_admin_sets_mean_sea_level_from_the_chart(
    monkeypatch, client, banks, typed, message, saved
):
    stored = {}

    async def setting_save(name, value):
        stored[name] = value

    monkeypatch.setattr(tidal_actions, "setting_save", setting_save)
    monkeypatch.setattr(DATA, "msl_above_cd", None)
    before = await (
        await client.get(f"{HOME}tidal", headers=await signed_in(client, 4444))
    ).text()

    text = await (await admin_post(client, "tidal/datum", {"datum": typed})).text()

    assert "This is an estimate (2.7 m" in before
    assert message in text
    assert DATA.msl_above_cd == saved
    assert stored == ({"msl_above_cd": str(saved)} if saved else {})
    assert ("This is an estimate" in text) is (saved is None)


async def test_admins_see_the_tidal_turbines(client, banks):
    headers = await signed_in(client, 4444)

    text = await (await client.get(f"{HOME}tidal", headers=headers)).text()
    panel = await (await client.get(f"{HOME}admin", headers=headers)).text()
    other = await client.get(f"{HOME}tidal", headers=await signed_in(client))

    assert "<b>WTA01</b><br><span class='muted'>Bank: 0 m" in text
    assert "WTA02" not in text
    assert f"href='{HOME}tidal'>Tidal Turbines (1)</a>" in panel
    assert other.status == 403


@pytest.mark.parametrize(
    ("wtg", "bank", "message", "saved"),
    [
        (
            "a2",
            "1,2",
            "WTA02 is tidal: the bank is 1.2 m above Chart Datum.",
            [("WTA02", 1.2)],
        ),
        ("SS1", "1", "SS1 isn&#x27;t a turbine on the list.", []),
        ("Z9", "1", "Z9 isn&#x27;t a turbine on the list.", []),
        ("A2", "high", "must be a number of metres", []),
        ("A2", "-25", "must be -20 to 20 m", []),
    ],
)
async def test_an_admin_makes_a_turbine_tidal(client, banks, wtg, bank, message, saved):
    r = await admin_post(client, "tidal", {"wtg": wtg, "bank_height": bank})

    assert message in await r.text()
    assert banks == saved


async def test_an_admin_changes_a_bank_height_or_makes_it_not_tidal(client, banks):
    changed = await admin_post(client, "tidal/WTA01", {"bank_height": "0.4"})
    removed = await admin_post(client, "tidal/A1", {"bank_height": ""})
    gone = await client.get(f"{HOME}tidal/A1", headers=await signed_in(client, 4444))

    assert "WTA01 is tidal: the bank is 0.4 m" in await changed.text()
    assert "WTA01 is no longer tidal." in await removed.text()
    assert banks == [("WTA01", 0.4), ("WTA01", None)]
    assert gone.status == 404


async def test_admins_get_an_edit_button_by_the_tidal_box(client, banks):
    r = await client.get(f"{HOME}wtg?q=A1", headers=await signed_in(client, 4444))

    assert f"href='{HOME}tidal/WTA01'>Edit</a>" in await r.text()


def map_data(text):
    raw = text.split("data-map='", 1)[1].split("'", 1)[0]
    return json.loads(html.unescape(raw))


async def test_the_site_map_marks_tidal_turbines_and_the_selected_one(client, tidal):
    DATA.turbines["WTA01"].update(latitude=51.6, longitude=1.4)
    DATA.turbines["WTA02"] = {
        **TURBINE,
        "latitude": 51.7,
        "longitude": 1.5,
        "bank_height": None,
    }
    DATA.turbines["WTOSS1"] = {**TURBINE, "latitude": 51.65, "longitude": 1.45}
    headers = await signed_in(client)

    try:
        everything = await (await client.get(f"{HOME}wtg", headers=headers)).text()
        one = await page(client)
    finally:
        del DATA.turbines["WTA02"], DATA.turbines["WTOSS1"]

    assert sorted(map_data(everything)["points"]) == [
        ["A01", 51.6, 1.4, "tidal", False],
        ["A02", 51.7, 1.5, "wtg", False],
        ["OSS1", 51.65, 1.45, "oss", False],
    ]
    assert ["A01", 51.6, 1.4, "tidal", True] in map_data(one)["points"]
    assert "Selected</span>" not in everything and "Selected</span>" in one
    assert "<h2>Site map</h2>" in one
    assert f"<script src='{HOME}leaflet.js'></script>" in everything
    assert "MarineTraffic" not in everything
    assert "data-layer='farms'" not in everything
    assert "data-layer='cables'" not in everything


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_the_map_script_is_valid(tmp_path):
    path = tmp_path / "map.js"
    path.write_text(site_map.SCRIPT, encoding="utf-8")

    check = subprocess.run(["node", "--check", str(path)], capture_output=True)

    assert check.returncode == 0, check.stderr.decode()


async def test_the_map_library_is_served_and_kept_for_no_signal(client):
    headers = await signed_in(client)

    script = await client.get(f"{HOME}leaflet.js", headers=headers)
    style = await client.get(f"{HOME}leaflet.css", headers=headers)
    worker = await (await client.get(f"{HOME}sw.js")).text()

    assert script.headers["Content-Type"].startswith("text/javascript")
    assert "Leaflet 1.9.4" in await script.text()
    assert style.headers["Content-Type"].startswith("text/css")
    assert "(leaflet\\.(js|css)|windfarms\\.json)$" in worker


async def test_saved_cables_show_first_and_other_farms_load_when_asked(
    monkeypatch, client, tidal
):
    DATA.turbines["WTA01"].update(latitude=51.6, longitude=1.4)
    DATA.map_layers["cables"] = (
        0.0,
        [{"line": [[51.6, 1.4], [51.61, 1.41]], "export": False}],
    )
    monkeypatch.setattr(
        site_map.windfarms,
        "get_windfarms",
        lambda: [
            {
                "name": "Next Door",
                "status": "Production",
                "mw": 300,
                "turbines": 100,
                "rings": [[[51.7, 1.6], [51.8, 1.7], [51.7, 1.7]]],
            },
            {
                "name": "Our Farm",
                "status": "Production",
                "mw": 630,
                "turbines": 175,
                "rings": [[[51.5, 1.3], [51.7, 1.5], [51.5, 1.5]]],
            },
        ],
    )
    headers = await signed_in(client)

    text = await (await client.get(f"{HOME}wtg", headers=headers)).text()
    farms = await (await client.get(f"{HOME}windfarms.json", headers=headers)).json()

    assert map_data(text)["cables"] == [
        {"line": [[51.6, 1.4], [51.61, 1.41]], "export": False}
    ]
    assert "data-layer='cables' data-default='on'" in text
    assert "data-layer='farms' aria-pressed='false'>Other Wind Farms" in text
    assert text.index("data-layer='cables'") < text.index("data-layer='farms'")
    assert "not for anchoring or digging" in text and "EMODnet" in text
    assert map_data(text)["corridors"] == [] and "Crown Estate" not in text

    DATA.map_layers["corridors"] = (0.0, [{"name": "Export", "rings": [[[51.3, 1.0]]]}])
    text = await (await client.get(f"{HOME}wtg", headers=headers)).text()

    assert map_data(text)["corridors"][0]["name"] == "Export"
    assert "Export cable corridor</span>" in text and "© The Crown Estate" in text
    assert [(f["name"], f["own"]) for f in farms] == [
        ("Next Door", False),
        ("Our Farm", True),
    ]


class FakeEmodnet:
    def __init__(self, reply):
        self.reply = reply

    def __call__(self, **kwargs):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def get(self, url, raise_for_status=False):
        self.url, self.checked = url, raise_for_status
        return self

    async def json(self, content_type=None):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


async def test_other_wind_farms_come_from_emodnet_and_are_kept(monkeypatch):
    from turbine_tech_assist import windfarms

    emodnet = FakeEmodnet(
        {
            "features": [
                {
                    "properties": {
                        "name": "Farm A",
                        "status": "Production",
                        "power_mw": 300,
                        "n_turbines": 100,
                    },
                    "geometry": {
                        "type": "MultiPolygon",
                        "coordinates": [
                            [
                                [
                                    [1.0, 51.0],
                                    [1.0001, 51.0001],
                                    [1.1, 51.0],
                                    [1.1, 51.1],
                                ]
                            ]
                        ],
                    },
                },
                {
                    "properties": {"name": "Farm B", "status": "Planned"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [2.0, 52.0],
                                [2.1, 52.0],
                                [2.1, 52.1],
                            ]
                        ],
                    },
                },
            ]
        }
    )
    saved = AsyncMock()
    monkeypatch.setattr(windfarms.aiohttp, "ClientSession", emodnet)
    monkeypatch.setattr(windfarms, "setting_save", saved)

    first = windfarms.get_windfarms()
    await asyncio.gather(*windfarms.RUNNING.values())
    found = windfarms.get_windfarms()

    assert first == [] and windfarms.RUNNING == {}
    assert "windfarmspoly" in emodnet.url
    assert found == [
        {
            "name": "Farm A",
            "status": "Production",
            "mw": 300,
            "turbines": 100,
            "rings": [[[51.0, 1.0], [51.0, 1.1], [51.1, 1.1]]],
        }
    ]
    name, value = saved.await_args.args
    assert name == "map:windfarms" and json.loads(value)["data"] == found


@pytest.mark.parametrize(
    "error,reported",
    [
        (TimeoutError(), False),
        (aiohttp.ClientConnectionError("refused"), False),
        (KeyError("features"), True),
    ],
)
async def test_an_unanswered_emodnet_is_tried_again_later_and_later(
    monkeypatch, caplog, error, reported
):
    from turbine_tech_assist import windfarms

    emodnet = FakeEmodnet(error)
    captured = []
    monkeypatch.setattr(windfarms.aiohttp, "ClientSession", emodnet)
    monkeypatch.setattr(windfarms, "FAILS", {})
    monkeypatch.setattr(windfarms.sentry_sdk, "capture_exception", captured.append)
    waits = []

    for _ in range(7):
        DATA.map_layers.clear()
        windfarms.get_windfarms()
        await asyncio.gather(*windfarms.RUNNING.values())
        when, farms = DATA.map_layers["windfarms"]
        waits.append(round(when + windfarms.SAVE_FOR - windfarms.time.time()))

    assert waits == [600, 1200, 2400, 4800, 9600, 19200, 21600]
    assert farms == [] and emodnet.checked
    warned = [r for r in caplog.records if r.levelname == "WARNING"]
    assert captured == ([error] * 7 if reported else [])
    assert len(warned) == (0 if reported else 7)


@pytest.fixture
def viewers(monkeypatch, site):
    site.admins[4444] = "admin"
    monkeypatch.setattr(
        DATA,
        "viewers",
        [{"name": "Turbine", "link": "https://example.com/v", "user": "crew"}],
    )
    saved = {}

    async def setting_save(name, value):
        saved[name] = json.loads(value)

    monkeypatch.setattr(turbines, "setting_save", setting_save)
    return saved


async def test_the_turbine_map_shows_the_interactive_viewers(client, viewers):
    headers = await signed_in(client)

    text = await (await client.get(f"{HOME}wtg", headers=headers)).text()

    assert "<h2>Interactive Viewers</h2>" in text
    assert "<b>Turbine</b><br>User: <code>crew</code>" in text
    assert "href='https://example.com/v' target='_blank'" in text
    assert "wtg/viewers" not in text


async def test_an_admin_edits_the_interactive_viewers(client, viewers):
    headers = await signed_in(client, 4444)
    page = await (await client.get(f"{HOME}wtg/viewers", headers=headers)).text()
    assert "Add a viewer" in page and "value='crew'" in page

    sent = await admin_post(
        client,
        "wtg/viewers",
        {
            "name0": "",
            "link0": "",
            "name1": " Sub Station ",
            "link1": "https://example.com/s",
            "password1": "pw",
        },
    )

    assert sent.status == 200
    assert viewers["viewers"] == [
        {"name": "Sub Station", "link": "https://example.com/s", "password": "pw"}
    ]


@pytest.mark.parametrize(
    ("typed", "message"),
    [
        ({"name0": "", "link0": "https://example.com/v"}, "Give each viewer a name"),
        ({"name0": "Turbine", "link0": "javascript:alert(1)"}, "has to start with"),
    ],
)
async def test_a_viewer_needs_a_name_and_a_web_link(client, viewers, typed, message):
    sent = await admin_post(client, "wtg/viewers", typed)

    assert message in await sent.text()
    assert viewers == {}


async def test_only_admins_edit_the_interactive_viewers(client, viewers):
    headers = await signed_in(client)

    page = await client.get(
        f"{HOME}wtg/viewers", headers=headers, allow_redirects=False
    )

    assert page.status in (302, 403, 404)


async def test_live_vessels_shows_marinetraffic_around_the_turbines(client):
    DATA.turbines["WTA01"].update(latitude=51.6, longitude=1.4)
    DATA.turbines["WTA02"] = {**TURBINE, "latitude": 51.7, "longitude": 1.5}
    headers = await signed_in(client)

    try:
        home = await (await client.get(HOME, headers=headers)).text()
        live = await (await client.get(f"{HOME}live-vessels", headers=headers)).text()
    finally:
        del DATA.turbines["WTA02"]
        DATA.turbines["WTA01"].update(latitude=None, longitude=None)
    hidden = await (await client.get(HOME, headers=headers)).text()
    gone = await client.get(f"{HOME}live-vessels", headers=headers)

    assert f"<a href='{HOME}live-vessels'>" in home
    assert home.index("<b>Turbine Map</b>") < home.index("<b>Live Vessels</b>")
    assert "centery:51.6500/centerx:1.4500/" in live
    assert "sandbox='allow-scripts allow-same-origin allow-popups'" in live
    assert "Live Vessels" not in hidden and gone.status == 404
