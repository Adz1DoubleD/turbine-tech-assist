import io
import zipfile
from unittest.mock import AsyncMock

import pytest
from aiohttp import FormData
from web_setup import form_token, signed_in

from turbine_tech_assist.actions import transfers as transfer_actions
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA
from turbine_tech_assist.web import transfers

OWNER = 9999
ADMIN = 4444
CSV = b"name,serial,ip\nWTA01,1000001,192.0.2.11\nWTA09,1000009,192.0.2.19\n"


@pytest.fixture
def db(monkeypatch, site):
    site.admins[ADMIN] = "admin"
    saved = AsyncMock()
    monkeypatch.setattr(transfer_actions, "wtgs_replace", saved)

    async def tables(name):
        return [{"code": "E1", "advice": "Reset"}] if name == "codes" else []

    monkeypatch.setattr(transfers, "db_tables", tables)
    monkeypatch.setattr(transfer_actions, "db_tables", tables)
    monkeypatch.setattr(SETTINGS, "wtg_prefix", "WT")
    return saved


async def send(client, data, user_id=OWNER):
    headers = await signed_in(client, user_id)
    form = FormData()
    form.add_field("csrf", await form_token(client, headers))
    for key, value in data.items():
        if key == "file":
            form.add_field(
                "file", value, filename="turbines.csv", content_type="text/csv"
            )
        else:
            form.add_field(key, value)
    return await client.post("/turbine-tech-assist/import", data=form, headers=headers)


async def test_an_import_is_checked_then_saved(client, db):
    preview = await (await send(client, {"kind": "wtgs", "file": CSV})).text()
    checked = preview.split("name='checked' value='")[1].split("'")[0]
    r = await send(client, {"kind": "wtgs", "confirm": "1", "checked": checked})

    assert "2 turbines" in preview
    assert "1 new, 0 changed, 2 removed." in preview
    assert "</svg>Imported 2 turbines." in await r.text()
    assert db.await_args.args[0][1] == {
        "wtg": "WTA09",
        "serial": "1000009",
        "ip": "192.0.2.19",
        "latitude": None,
        "longitude": None,
        "aviation_light": False,
        "navigation_light": False,
        "fog_horn": False,
        "wave_radar": False,
        "bank_height": None,
    }
    assert DATA.turbines["WTA09"]["ip"] == "192.0.2.19"


async def test_a_bad_import_saves_nothing(client, db):
    r = await send(client, {"kind": "wtgs", "file": b"name,serial,ip\nB7,1,2\n"})

    assert "Nothing was saved." in await r.text()
    db.assert_not_awaited()


async def test_only_the_owner_imports(client, db):
    r = await send(client, {"kind": "wtgs", "file": CSV}, ADMIN)

    assert r.status == 403
    db.assert_not_awaited()


async def test_admins_download_a_table_as_csv(client, db):
    headers = await signed_in(client, ADMIN)

    r = await client.get("/turbine-tech-assist/export/codes.csv", headers=headers)
    empty = await client.get("/turbine-tech-assist/export/parts.csv", headers=headers)
    zipped = await client.get(
        "/turbine-tech-assist/export/everything.zip", headers=headers
    )

    assert r.headers["Content-Type"].startswith("text/csv")
    assert "E1" in await r.text()
    assert "Spare Parts is empty." in await empty.text()
    assert zipped.status == 403


async def test_the_owner_downloads_everything(client, db):
    headers = await signed_in(client, OWNER)

    r = await client.get("/turbine-tech-assist/export/everything.zip", headers=headers)

    names = zipfile.ZipFile(io.BytesIO(await r.read())).namelist()
    assert names == ["fault_codes.csv"]


@pytest.mark.parametrize(
    ("lat", "lon", "problem"),
    [
        ("51.5", "1.5", None),
        ("", "", None),
        ("51.5", "", "give both latitude and longitude"),
        ("95", "1.5", "give both latitude and longitude"),
        ("51° 30'", "1.5", "must be decimal degrees"),
    ],
)
def test_turbine_positions_are_checked_on_import(lat, lon, problem):
    from turbine_tech_assist.actions.transfers import read_import

    data = f"name,serial,ip,latitude,longitude\nWTA01,1,192.0.2.11,{lat},{lon}\n"
    rows, errors = read_import("wtgs", "turbines.csv", data.encode())

    if problem:
        assert problem in " ".join(errors)
    else:
        assert errors == []
        assert (rows[0]["latitude"], rows[0]["longitude"]) == (
            (float(lat), float(lon)) if lat else (None, None)
        )


def test_substations_can_be_imported_with_turbines():
    from turbine_tech_assist.actions.transfers import read_import

    data = (
        "name,serial,ip,latitude,longitude\n"
        "WTA01,1,192.0.2.11,51.5,1.5\n"
        "WTOSS1,,,51.6,1.4\n"
        "WTXX1,,,51.6,1.4\n"
    )
    rows, errors = read_import("wtgs", "turbines.csv", data.encode())

    assert [r["wtg"] for r in rows][:2] == ["WTA01", "WTOSS1"]
    assert errors == [
        "Row 4: WTXX1 isn't a turbine name like WTA05 or a substation name like WTOSS1."
    ]
