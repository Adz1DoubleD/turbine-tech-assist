from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from web_setup import APPROVED, TOKEN

import turbine_tech_assist
import turbine_tech_assist.web.auth as web_auth
import turbine_tech_assist.web.browse as web_browse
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
    monkeypatch.setattr(SETTINGS, "token", TOKEN)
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


@pytest.fixture
async def client(site):
    app = web.Application()
    add_web_routes(app)
    async with TestClient(TestServer(app)) as c:
        yield c
