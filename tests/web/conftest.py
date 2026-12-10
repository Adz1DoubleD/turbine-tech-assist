from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from web_setup import APPROVED, TOKEN

import turbine_tech_assist
import turbine_tech_assist.web.account as web_account
import turbine_tech_assist.web.auth as web_auth
import turbine_tech_assist.web.browse as web_browse
import turbine_tech_assist.web.login as web_login
from turbine_tech_assist import add_web_routes
from turbine_tech_assist.settings import SETTINGS


@pytest.fixture
def site(monkeypatch, tmp_path):
    monkeypatch.setattr(web_auth, "register", AsyncMock())
    monkeypatch.setattr(web_browse, "get_neighbours", AsyncMock(return_value=(4, 6)))
    (tmp_path / "images").mkdir()
    (tmp_path / "images" / "pump.jpg").write_bytes(b"jpeg-bytes")
    (tmp_path / "secret.txt").write_text("not for the web")
    data = {
        "codes": {
            "E100": {
                "id": 5,
                "code": "E100",
                "advice": "Reset <the> pump",
                "parts": "Seal kit",
            },
            "E101": {"id": 6, "code": "E101", "advice": "", "parts": ""},
        },
        "parts": [
            {
                "id": 1,
                "part_no": "PN123",
                "stock_no": "998877",
                "location": "B016",
                "description": "YAW MOTOR",
            }
        ],
        "turbine_tech_assist_admins": {},
        "turbine_tech_assist_approved": {APPROVED},
        "io_boards": {
            "io1": [
                {"pin": "X1.1", "description": "24V <supply>", "section": "Power"},
                {"pin": "X2.1", "description": "nan", "section": "Signals"},
            ]
        },
    }
    monkeypatch.setattr(
        turbine_tech_assist,
        "application",
        SimpleNamespace(bot_data=data, bot=SimpleNamespace(username="ts_bot")),
    )
    monkeypatch.setattr(SETTINGS, "secret_key", TOKEN)
    monkeypatch.setattr(SETTINGS, "owner_id", "9999")
    monkeypatch.setattr(SETTINGS, "name", "Turbine Tech Assist")
    monkeypatch.setattr(SETTINGS, "files_dir", tmp_path)
    monkeypatch.setattr(
        SETTINGS,
        "content_items",
        {
            "nodes": [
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
            ],
            "attachments": [
                {"id": 10, "node_id": 2, "type": "photo", "path": "images/pump.jpg"},
                {"id": 11, "node_id": 3, "type": "document", "path": "pdf/gone.pdf"},
                {"id": 12, "node_id": 3, "type": "document", "path": "../secret.txt"},
            ],
        },
    )
    return data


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
        user_id = user_id or max([10**15, *store]) + 1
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

    tables: dict[str, dict[int, set[str]]] = {"email_muted": {}, "email_wanted": {}}

    async def email_muted(table="email_muted"):
        return tables[table]

    async def email_mute_toggle(user_id, kind, table="email_muted"):
        kinds = tables[table].setdefault(user_id, set())
        if kind in kinds:
            kinds.discard(kind)
            return True
        kinds.add(kind)
        return False

    for module in (web_auth, web_account, web_login):
        for name, fake in (
            ("account_get", account_get),
            ("account_add", account_add),
            ("account_update", account_update),
            ("account_failed", account_failed),
            ("email_muted", email_muted),
            ("email_mute_toggle", email_mute_toggle),
        ):
            if hasattr(module, name):
                monkeypatch.setattr(module, name, fake)

    async def grant_access(bot_data, user_id):
        turbine_tech_assist.application.bot_data.setdefault(
            "turbine_tech_assist_approved", set()
        ).add(user_id)

    async def register(user):
        return None

    monkeypatch.setattr(web_login, "grant_access", grant_access)
    monkeypatch.setattr(web_login, "register", register)
    monkeypatch.setattr(web_login, "send_email", send_email)
    monkeypatch.setattr(web_login, "SENT", {})
    return SimpleNamespace(
        store=store,
        mail=mail,
        muted=tables["email_muted"],
        wanted=tables["email_wanted"],
    )


@pytest.fixture
async def client(site):
    app = web.Application()
    add_web_routes(app)
    async with TestClient(TestServer(app)) as c:
        yield c
