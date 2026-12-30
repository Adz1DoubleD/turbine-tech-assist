import base64
import json
import time

import turbine_tech_assist.devices as web_devices
from site_setup import APPROVED, signed_in
from turbine_tech_assist.actions import local_now
from turbine_tech_assist.core import signature
from turbine_tech_assist.store import DATA

HOME = "/turbine-tech-assist/"
TODAY = local_now().date().isoformat()


def log_in_on(device, nonce="n1", uid=APPROVED, name="Sam"):
    """Cookie headers for a login on one of the person's devices, and its form
    token."""
    DATA.names.setdefault(uid, name)
    who = base64.urlsafe_b64encode(json.dumps([None, name]).encode()).decode()
    expiry = int(time.time()) + 3600
    body = f"{uid}.{device}.{nonce}.{expiry}.{who}"
    return (
        {"Cookie": f"turbine_tech_assist_session={body}.{signature(body)}"},
        signature(f"form:{uid}:{expiry}"),
    )


def two_devices():
    DATA.devices[APPROVED] = [
        {"id": "phone", "name": "iPhone · Safari", "used": TODAY, "session": "n1"},
        {"id": "pc", "name": "Windows PC · Chrome", "used": TODAY, "session": "n2"},
    ]
    DATA.passkeys[APPROVED] = [
        {"id": "k1", "device": "phone", "key": "x"},
        {"id": "k2", "device": "pc", "key": "y"},
    ]


async def test_a_login_from_before_devices_is_moved_over_without_logging_out(client):
    r = await client.get(
        f"{HOME}profile",
        headers={**await signed_in(client), "User-Agent": "Mozilla (iPhone) Safari"},
    )

    assert r.status == 200 and "<h2>My Devices</h2>" in await r.text()
    [device] = DATA.devices[APPROVED]
    assert device["name"] == "iPhone · Safari" and device["session"]
    session = r.cookies["turbine_tech_assist_session"].value
    assert session.split(".")[1] == device["id"] and len(session.split(".")) == 6


async def test_this_device_shows_rename_fingerprint_and_log_out(client):
    two_devices()
    headers, _ = log_in_on("phone")

    text = await (await client.get(f"{HOME}profile", headers=headers)).text()

    assert "iPhone · Safari<span class='sub'>This device · Used today</span>" in text
    assert (
        f"href='{HOME}devices/phone/rename' data-ask='Rename device' data-field='Name' "
        "data-max='40' data-value='iPhone · Safari' data-yes='Save'>Rename</a>"
    ) in text
    assert "Fingerprint or Face ID</span><span class='muted'>On</span>" in text
    assert "devices/pc/rename" not in text
    assert "Windows PC · Chrome<span class='sub'>Used today</span>" in text
    assert "data-confirm='Log out Windows PC · Chrome?' data-yes='Log Out'" in text
    assert "data-yes='Log Out All'" in text and text.count("data-safe ") == 2
    assert "class='danger'" not in text


async def test_one_device_has_no_log_out_all(client):
    DATA.devices[APPROVED] = [{"id": "phone", "name": "iPhone", "session": "n1"}]
    headers, _ = log_in_on("phone")

    text = await (await client.get(f"{HOME}profile", headers=headers)).text()

    assert "Log Out All" not in text
    assert "Fingerprint or Face ID</span><span class='muted'>Off</span>" in text


async def test_logging_out_another_device_drops_its_fingerprint_and_notifications(
    client,
):
    two_devices()
    headers, token = log_in_on("phone")

    r = await client.post(
        f"{HOME}devices/pc/remove",
        data={"csrf": token},
        headers=headers,
        allow_redirects=False,
    )

    assert r.status == 302 and r.headers["Location"] == f"{HOME}profile"
    assert [d["id"] for d in DATA.devices[APPROVED]] == ["phone"]
    assert [k["id"] for k in DATA.passkeys[APPROVED]] == ["k1"]
    web_devices.push_forget.assert_awaited_with(APPROVED, {"pc"})
    pc, _ = log_in_on("pc", "n2")
    gone = await client.get(f"{HOME}profile", headers=pc, allow_redirects=False)
    assert "<h1>Log in</h1>" in await gone.text()


async def test_log_out_all_keeps_this_device(client):
    two_devices()
    headers, token = log_in_on("phone")

    await client.post(
        f"{HOME}devices/others/remove", data={"csrf": token}, headers=headers
    )

    assert [d["id"] for d in DATA.devices[APPROVED]] == ["phone"]


async def test_someone_elses_device_is_left_alone(client):
    two_devices()
    DATA.devices[9] = [{"id": "theirs", "name": "Mac", "session": "n9"}]
    headers, token = log_in_on("phone")

    await client.post(
        f"{HOME}devices/theirs/remove", data={"csrf": token}, headers=headers
    )

    assert DATA.devices[9] == [{"id": "theirs", "name": "Mac", "session": "n9"}]
    assert len(DATA.devices[APPROVED]) == 2


async def test_a_device_can_be_renamed(client):
    two_devices()
    headers, token = log_in_on("phone")

    page = await client.get(f"{HOME}devices/pc/rename", headers=headers)
    await client.post(
        f"{HOME}devices/pc/rename",
        data={"csrf": token, "name": "  Work laptop  "},
        headers=headers,
    )

    assert page.status == 404
    assert DATA.devices[APPROVED][1]["name"] == "Work laptop"


async def test_logging_out_ends_only_this_devices_session(client):
    two_devices()
    headers, token = log_in_on("phone")

    await client.post(f"{HOME}logout", data={"csrf": token}, headers=headers)

    phone, pc = DATA.devices[APPROVED]
    assert "session" not in phone and pc["session"] == "n2"


async def test_turning_fingerprint_off_removes_only_this_devices_key(client):
    two_devices()
    headers, token = log_in_on("phone")

    r = await client.post(
        f"{HOME}passkey/remove", data={"csrf": token}, headers=headers
    )

    assert r.status == 200
    assert [k["id"] for k in DATA.passkeys[APPROVED]] == ["k2"]


async def test_the_login_page_offers_fingerprint_only_once_someone_has_one(client):
    before = await (await client.get(f"{HOME}login")).text()
    two_devices()
    after = await (await client.get(f"{HOME}login")).text()

    assert "Log In with Fingerprint" not in before
    assert "Log In with Fingerprint or Face ID" in after
    assert "or use your password" in after


async def test_a_bad_fingerprint_login_is_refused(client):
    r = await client.post(f"{HOME}passkey/login", json={"credential": {"id": "nope"}})
    garbled = await client.post(f"{HOME}passkey/login", data="not json")
    listed = await client.post(f"{HOME}passkey/login", json=[1, 2])

    assert r.status == 403 and garbled.status == 403 and listed.status == 403


async def test_fingerprint_login_challenges_are_capped(client, monkeypatch):
    from turbine_tech_assist import passkeys

    monkeypatch.setattr(passkeys, "CHALLENGES", {})
    monkeypatch.setattr(passkeys, "MAX_CHALLENGES", 3)

    for _ in range(5):
        r = await client.post(f"{HOME}passkey/login/options")
        assert r.status == 200

    assert len(passkeys.CHALLENGES) == 3


async def test_fingerprint_login_uses_the_website_address(client, monkeypatch):
    from turbine_tech_assist import passkeys
    from turbine_tech_assist.settings import SETTINGS

    monkeypatch.setattr(SETTINGS, "website_url", None)
    by_request = await (await client.post(f"{HOME}passkey/login/options")).json()
    monkeypatch.setattr(SETTINGS, "website_url", "https://turbine.example:8443/tta/")
    by_setting = await (await client.post(f"{HOME}passkey/login/options")).json()

    assert by_request["rpId"] == "127.0.0.1"
    assert by_setting["rpId"] == "turbine.example"
    assert passkeys.site(None) == ("turbine.example", "https://turbine.example:8443")


def test_used_today_follows_the_site_time_zone(monkeypatch):
    from datetime import datetime

    monkeypatch.setattr(web_devices, "local_now", lambda: datetime(2026, 3, 2, 0, 30))

    assert web_devices.used_text({"used": "2026-03-02"}) == "Used today"
    assert web_devices.used_text({"used": "2026-03-01"}) == "Used yesterday"
    assert web_devices.used_text({"used": "2026-02-20"}) == "Used 20 Feb"


async def test_opening_a_form_only_address_is_a_styled_page_not_found(client):
    r = await client.get(
        f"{HOME}logout", headers={**await signed_in(client), "Accept": "text/html"}
    )

    assert r.status == 404 and "<h1 data-gone>Page not found</h1>" in await r.text()
