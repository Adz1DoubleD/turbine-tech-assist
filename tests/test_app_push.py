import base64
import json

import pytest
from py_vapid import Vapid02

from site_setup import APPROVED, form_token, signed_in
from turbine_tech_assist import app as install
from turbine_tech_assist.settings import SETTINGS

HOME = "/turbine-tech-assist/"
PHONE = {
    "endpoint": "https://push.example.com/abc",
    "keys": {"p256dh": "k", "auth": "a"},
    "expirationTime": None,
}


@pytest.fixture
def key(monkeypatch):
    vapid = Vapid02()
    vapid.generate_keys()
    raw = vapid.private_key.private_numbers().private_value.to_bytes(32, "big")
    monkeypatch.setattr(
        SETTINGS, "push_key", base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    )


@pytest.fixture
def phones(monkeypatch, site):
    saved = []

    async def push_save(user_id, phone):
        saved.append((user_id, phone))

    monkeypatch.setattr(install, "push_save", push_save)
    return saved


async def post_phone(client, phone):
    headers = await signed_in(client)
    token = await form_token(client, headers)
    return await client.post(
        f"{HOME}push", data={"csrf": token, "phone": phone}, headers=headers
    )


async def test_a_phone_that_allows_notifications_is_remembered(client, phones):
    r = await post_phone(client, json.dumps(PHONE))

    assert r.status == 200
    [(uid, saved)] = phones
    assert uid == APPROVED and saved.pop("device")
    assert saved == {
        "endpoint": PHONE["endpoint"],
        "keys": {"p256dh": "k", "auth": "a"},
    }


@pytest.mark.parametrize(
    "phone",
    ["not json", json.dumps({"endpoint": "http://x", "keys": PHONE["keys"]}), "{}"],
)
async def test_anything_else_is_refused(client, phones, phone):
    r = await post_phone(client, phone)

    assert r.status == 400 and phones == []


async def test_tapping_a_notification_marks_it_seen_and_opens_it(
    client, site, monkeypatch
):
    hidden = []

    notes = {
        4: [{"user_id": APPROVED, "path": "codes/E100"}],
        5: [{"user_id": APPROVED, "path": "admin#approvals"}],
        6: [{"user_id": 1, "path": "codes/E1"}],
    }

    async def push_targets(note_id):
        return notes.get(note_id, [])

    async def notes_hide(user_id, note_id):
        hidden.append((user_id, note_id))

    monkeypatch.setattr(install, "push_targets", push_targets)
    monkeypatch.setattr(install, "notes_hide", notes_hide)
    headers = await signed_in(client)

    async def opens(note_id):
        r = await client.get(
            f"{HOME}open/{note_id}", headers=headers, allow_redirects=False
        )
        return r.headers["Location"]

    assert await opens(4) == f"{HOME}codes/E100" and hidden[0] == (APPROVED, 4)
    assert await opens(5) == f"{HOME}admin#approvals"
    assert await opens(6) == f"{HOME}profile"
    assert await opens(9) == f"{HOME}profile"


async def test_phones_are_only_offered_when_the_site_has_a_key(client, site, key):
    headers = await signed_in(client)

    with_key = await (await client.get(f"{HOME}profile", headers=headers)).text()

    assert "id='push-tip'" not in with_key and "id='push-row'" in with_key
    assert f"src='{HOME}push.js' data-key='B" in with_key


async def test_no_key_means_no_offer(client, site):
    headers = await signed_in(client)

    page = await (await client.get(f"{HOME}profile", headers=headers)).text()

    assert "push-row" not in page
    assert f"src='{HOME}push.js' data-key=''" in page


async def test_the_service_worker_shows_and_opens_notifications(client, site):
    sw = await (await client.get(f"{HOME}sw.js")).text()
    script = await (
        await client.get(f"{HOME}push.js", headers=await signed_in(client))
    ).text()

    assert "addEventListener('push'" in sw and "showNotification(" in sw
    assert "addEventListener('notificationclick'" in sw and "openWindow(u)" in sw
    assert "(pointer: coarse)" in script and "pushManager.subscribe" in script


async def test_one_popup_asks_first_for_forms_and_links(client, site):
    headers = await signed_in(client)
    page = await (await client.get(f"{HOME}profile", headers=headers)).text()
    script = await (await client.get(f"{HOME}push.js", headers=headers)).text()

    assert page.count("closest('a[data-ask]')") == 1 and "data-ask" not in script
    assert page.count("className='confirm'") == 1
    assert (
        "document.addEventListener('submit',ask,true);"
        "document.addEventListener('click',ask)" in page
    )
    assert (
        '<h2></h2><p></p><form method="post" enctype="multipart/form-data">'
        '<input type="hidden" name="csrf"><div class="actions"><button type="submit">'
        '</button><button type="button" class="quiet">Cancel</button></div></form>'
    ) in page
    assert "b.textContent=o.yes||'Yes'" in page
    assert "form?!t.hasAttribute('data-safe'):t.hasAttribute('data-danger')" in page
    assert "o.sure=1;d.close();t.requestSubmit()" in page
    assert "f.elements.csrf.value=s.dataset.token" in page


async def test_turning_a_phone_off_forgets_it(client, phones, monkeypatch):
    dropped = []

    async def push_drop(endpoint, user_id=None):
        dropped.append((endpoint, user_id))

    monkeypatch.setattr(install, "push_drop", push_drop)
    headers = await signed_in(client)
    token = await form_token(client, headers)
    r = await client.post(
        f"{HOME}push", data={"csrf": token, "off": PHONE["endpoint"]}, headers=headers
    )

    assert r.status == 200 and phones == []
    assert dropped == [(PHONE["endpoint"], APPROVED)]


async def test_a_phone_that_already_has_a_key_is_told_so(client):
    headers = await signed_in(client)
    script = await (await client.get(f"{HOME}push.js", headers=headers)).text()

    assert "e.name==='InvalidStateError'?'have':e" in script
    assert script.count("This phone already has it.") == 2
    assert "Fingerprint or Face ID" in script
