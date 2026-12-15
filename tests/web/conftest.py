from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from web_setup import APPROVED, TOKEN

import turbine_tech_assist.actions.users as user_actions
import turbine_tech_assist.web.account as web_account
import turbine_tech_assist.web.asking as web_asking
import turbine_tech_assist.web.auth as web_auth
import turbine_tech_assist.web.browse as web_browse
import turbine_tech_assist.web.devices as web_devices
import turbine_tech_assist.web.login as web_login
import turbine_tech_assist.web.people as web_people
import turbine_tech_assist.web.search as web_search
from turbine_tech_assist import add_web_routes, windfarms
from turbine_tech_assist.db import CHANGES
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA


@pytest.fixture
def site(monkeypatch, tmp_path):
    monkeypatch.setattr(web_devices, "register", AsyncMock())
    monkeypatch.setattr(web_auth, "user_seen", AsyncMock())
    monkeypatch.setattr(web_devices, "devices_save", AsyncMock())
    monkeypatch.setattr(web_devices, "passkeys_save", AsyncMock())
    monkeypatch.setattr(web_devices, "push_forget", AsyncMock())
    monkeypatch.setattr(web_auth, "SEEN", {})
    monkeypatch.setattr(web_browse, "get_neighbours", AsyncMock(return_value=(4, 6)))
    monkeypatch.setattr(windfarms, "get_windfarms", lambda: [])
    monkeypatch.setattr(
        web_people, "users_get", AsyncMock(return_value=[{"user_id": APPROVED}])
    )
    monkeypatch.setattr(user_actions, "deletes_count", AsyncMock(return_value={}))
    for module in (web_people, web_account, web_asking):
        monkeypatch.setattr(module, "feedback_get", AsyncMock(return_value=[]))
    for module in (web_browse, web_search):
        monkeypatch.setattr(module, "stat_add", AsyncMock())
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "pump.jpg").write_bytes(b"jpeg-bytes")
    (tmp_path / "secret.txt").write_text("not for the web")
    DATA.codes = {
        "E100": {
            "id": 5,
            "code": "E100",
            "advice": "Reset <the> pump",
            "parts": "Seal kit",
        },
        "E101": {"id": 6, "code": "E101", "advice": "", "parts": ""},
    }
    DATA.parts = [
        {
            "id": 1,
            "part_no": "PN123",
            "stock_no": "998877",
            "location": "B016",
            "description": "YAW MOTOR",
        }
    ]
    DATA.approved = {APPROVED}
    DATA.devices = {}
    DATA.passkeys = {}
    DATA.content = [
        {
            "id": 1,
            "parent_id": None,
            "type": "folder",
            "title": "Gearbox",
            "body": None,
            "sort_order": 0,
        },
        {
            "id": 2,
            "parent_id": 1,
            "type": "page",
            "title": "Oil change",
            "body": "Use *new* oil, see [manual](https://example.com/m)",
            "sort_order": 0,
        },
        {
            "id": 3,
            "parent_id": None,
            "type": "page",
            "title": "Lost",
            "body": "",
            "sort_order": -1,
        },
    ]
    DATA.attachments = [
        {"id": 10, "node_id": 2, "type": "photo", "path": "images/pump.jpg"},
        {"id": 11, "node_id": 3, "type": "document", "path": "pdf/gone.pdf"},
        {"id": 12, "node_id": 3, "type": "document", "path": "../secret.txt"},
    ]
    monkeypatch.setattr(SETTINGS, "secret_key", TOKEN)
    monkeypatch.setattr(SETTINGS, "owner_id", "9999")
    monkeypatch.setattr(SETTINGS, "name", "Turbine Tech Assist")
    monkeypatch.setattr(SETTINGS, "files_dir", tmp_path)
    return DATA


@pytest.fixture(autouse=True)
def accounts(monkeypatch):
    store: dict[int, dict] = {}
    mail: list[tuple[str, str, str]] = []

    async def account_get(email=None, user_id=None):
        found = next(
            (
                a
                for a in store.values()
                if (email is not None and a["email"] == email)
                or (email is None and a["user_id"] == user_id)
            ),
            None,
        )
        return dict(found, locked=found.get("locked", 0)) if found else None

    async def account_add(email, name, password_hash, user_id=None):
        if any(a["email"] == email for a in store.values()):
            return None
        user_id = user_id or max([0, *store]) + 1
        store[user_id] = {
            "user_id": user_id,
            "email": email,
            "name": name,
            "password_hash": password_hash,
            "verified": 0,
            "failed_logins": 0,
        }
        return user_id

    async def account_update(user_id, **fields):
        store[user_id].update(fields)

    async def account_failed(user_id, limit=5, minutes=15):
        a = store[user_id]
        a["failed_logins"] += 1
        if a["failed_logins"] >= limit:
            a["failed_logins"], a["locked"] = 0, 1

    async def send_email(to, subject, text):
        mail.append((to, subject, text))
        return True

    choices: dict[int, set[str]] = {}
    notes: list[dict] = []

    async def alert_choices():
        return {k: set(v) for k, v in choices.items()}

    async def alert_choices_save(user_id, kinds):
        choices[user_id] = set(kinds)

    async def notes_get(user_id, limit=50):
        return [dict(n) for n in notes if n["new"] and n.get("for") in (None, user_id)]

    async def notes_read(user_id, newest, changes):
        for n in notes:
            if n["id"] <= newest and (n["kind"] in CHANGES) == changes:
                n["new"] = 0

    async def notes_hide(user_id, note_id):
        for n in notes:
            if n["id"] == note_id:
                n["new"] = 0

    for module in (web_auth, web_account, web_login, web_people):
        for name, fake in (
            ("account_get", account_get),
            ("account_add", account_add),
            ("account_update", account_update),
            ("account_failed", account_failed),
            ("alert_choices", alert_choices),
            ("alert_choices_save", alert_choices_save),
            ("notes_get", notes_get),
            ("notes_read", notes_read),
            ("notes_hide", notes_hide),
        ):
            if hasattr(module, name):
                monkeypatch.setattr(module, name, fake)

    async def grant_access(user_id):
        DATA.approved.add(user_id)

    async def register(user):
        return None

    monkeypatch.setattr(web_login, "grant_access", grant_access)
    monkeypatch.setattr(web_login, "register", register)
    monkeypatch.setattr(web_login, "send_email", send_email)
    monkeypatch.setattr(web_login, "SENT", {})
    monkeypatch.setattr(DATA, "invites", {})
    monkeypatch.setattr(web_login, "setting_save", AsyncMock())
    monkeypatch.setattr(web_login, "users_get", AsyncMock(return_value=[]))
    return SimpleNamespace(
        store=store,
        mail=mail,
        choices=choices,
        notes=notes,
    )


@pytest.fixture
async def client(site):
    app = web.Application()
    add_web_routes(app)
    async with TestClient(TestServer(app)) as c:
        yield c
