import hashlib
import hmac
import time
from types import SimpleNamespace

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

import turbine_troubleshooter
from turbine_troubleshooter import add_web_routes
from turbine_troubleshooter.settings import SETTINGS
from turbine_troubleshooter.web.pages import markdown

TOKEN = "123456:test-token"
APPROVED = 1111
STRANGER = 2222


def login_query(user_id=APPROVED, auth_date=None, token=TOKEN, **extra):
    params = {
        "id": str(user_id),
        "first_name": "Sam",
        "auth_date": str(int(auth_date or time.time())),
        **extra,
    }
    check = "\n".join(f"{k}={params[k]}" for k in sorted(params))
    params["hash"] = hmac.new(
        hashlib.sha256(token.encode()).digest(), check.encode(), hashlib.sha256
    ).hexdigest()
    return params


@pytest.fixture
def site(monkeypatch, tmp_path):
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
        "troubleshooter_admins": {},
        "troubleshooter_approved": {APPROVED},
        "io_boards": {
            "io1": [
                {"pin": "X1.1", "description": "24V <supply>", "section": "Power"},
                {"pin": "X2.1", "description": "nan", "section": "Signals"},
            ]
        },
    }
    monkeypatch.setattr(
        turbine_troubleshooter,
        "application",
        SimpleNamespace(bot_data=data, bot=SimpleNamespace(username="ts_bot")),
    )
    monkeypatch.setattr(SETTINGS, "token", TOKEN)
    monkeypatch.setattr(SETTINGS, "owner_id", "9999")
    monkeypatch.setattr(SETTINGS, "name", "Troubleshooter")
    monkeypatch.setattr(SETTINGS, "files_dir", tmp_path)
    monkeypatch.setattr(
        SETTINGS,
        "menu",
        {
            "nodes": [
                {
                    "id": 1,
                    "parent_id": None,
                    "type": "submenu",
                    "title": "Gearbox",
                    "body": None,
                    "sort_order": 0,
                },
                {
                    "id": 2,
                    "parent_id": 1,
                    "type": "content",
                    "title": "Oil change",
                    "body": "Use *new* oil, see [manual](https://example.com/m)",
                    "sort_order": 0,
                },
                {
                    "id": 3,
                    "parent_id": None,
                    "type": "content",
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


async def signed_in(client, user_id=APPROVED):
    r = await client.get(
        "/troubleshooter/login",
        params=login_query(user_id),
        allow_redirects=False,
    )
    assert r.status == 302
    cookie = r.cookies["troubleshooter_session"]
    client.session.cookie_jar.clear()
    return {"Cookie": f"troubleshooter_session={cookie.value}"}


async def test_without_a_login_the_telegram_button_is_shown(client):
    r = await client.get("/troubleshooter/codes", params={"q": "E100"})

    text = await r.text()
    assert "telegram-widget.js" in text
    assert "data-telegram-login='ts_bot'" in text
    assert "/troubleshooter/login" in text
    assert "Reset" not in text


async def test_a_good_login_sets_a_session_cookie(client):
    r = await client.get(
        "/troubleshooter/login", params=login_query(), allow_redirects=False
    )

    assert r.status == 302
    assert r.headers["Location"] == "/troubleshooter/"
    cookie = r.cookies["troubleshooter_session"]
    assert cookie["httponly"]
    assert cookie["path"] == "/troubleshooter/"
    assert cookie.value.startswith(f"{APPROVED}.")


@pytest.mark.parametrize(
    "query",
    [
        login_query(token="999:other-bot"),
        login_query(auth_date=time.time() - 2 * 86400),
        {**login_query(), "id": str(STRANGER)},
    ],
    ids=["wrong-bot", "too-old", "edited"],
)
async def test_a_bad_login_is_refused(client, query):
    r = await client.get("/troubleshooter/login", params=query, allow_redirects=False)

    assert r.status == 200
    assert "troubleshooter_session" not in r.cookies
    assert "didn't work" in await r.text()


async def test_a_forged_cookie_is_ignored(client):
    headers = await signed_in(client)
    forged = headers["Cookie"].replace(f"={APPROVED}.", f"={STRANGER}.")

    r = await client.get("/troubleshooter/", headers={"Cookie": forged})

    assert "telegram-widget.js" in await r.text()


async def test_someone_the_bot_has_not_approved_is_kept_out(client):
    headers = await signed_in(client, STRANGER)

    r = await client.get("/troubleshooter/", headers=headers)

    assert r.status == 403
    text = await r.text()
    assert "Not approved yet" in text
    assert "https://t.me/ts_bot" in text


@pytest.mark.parametrize("user_id", [9999, 4444], ids=["owner", "admin"])
async def test_the_owner_and_admins_get_in(client, site, user_id):
    site["troubleshooter_admins"][4444] = "admin"
    headers = await signed_in(client, user_id)

    r = await client.get("/troubleshooter/", headers=headers)

    assert r.status == 200


async def test_losing_approval_in_the_bot_locks_the_site_too(client, site):
    headers = await signed_in(client)
    site["troubleshooter_approved"].discard(APPROVED)

    r = await client.get("/troubleshooter/", headers=headers)

    assert r.status == 403


async def test_home_has_both_searches_and_the_top_menus(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/", headers=headers)).text()

    assert "Search 2 fault codes" in text
    assert "Search 1 spare parts" in text
    assert "/troubleshooter/menu/1'>Gearbox" in text
    assert "Oil change" not in text
    assert text.index(">Gearbox<") < text.index(">Lost<")
    assert "Log out" in text


async def test_an_exact_code_opens_its_page(client):
    headers = await signed_in(client)

    r = await client.get(
        "/troubleshooter/codes", params={"q": " E100 "}, headers=headers
    )

    assert r.url.path == "/troubleshooter/codes/5"
    text = await r.text()
    assert "Reset &lt;the&gt; pump" in text
    assert "Seal kit" in text


async def test_a_near_code_suggests_matches(client):
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/codes", params={"q": "E10"}, headers=headers)

    text = await r.text()
    assert "Did you mean" in text
    assert "/troubleshooter/codes/5" in text
    assert "/troubleshooter/codes/6" in text


async def test_an_unknown_code_page_is_not_found(client):
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/codes/404", headers=headers)

    assert r.status == 404


async def test_parts_show_both_numbers_and_the_location(client, monkeypatch):
    monkeypatch.setattr(SETTINGS, "stock_no_label", "Store No")
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/parts", params={"q": "yaw"}, headers=headers)

    text = await r.text()
    assert "<b>YAW MOTOR</b>" in text
    assert "<code>PN123</code>" in text
    assert "Store No: <code>998877</code>" in text
    assert "B016" in text


async def test_a_submenu_lists_its_pages(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/menu/1", headers=headers)).text()

    assert "/troubleshooter/menu/2'>Oil change" in text


async def test_a_page_shows_its_text_and_picture(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/menu/2", headers=headers)).text()

    assert "/troubleshooter/menu/1'>Gearbox" in text
    assert "Use <b>new</b> oil" in text
    assert 'href="https://example.com/m"' in text
    assert "<img src='/troubleshooter/files/10'" in text


async def test_a_missing_file_says_so(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/menu/3", headers=headers)).text()

    assert text.count("isn't on the website yet") == 2


async def test_files_are_served_to_approved_people(client):
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/files/10", headers=headers)

    assert r.status == 200
    assert await r.read() == b"jpeg-bytes"
    assert r.headers["Cache-Control"] == "private, max-age=3600"


async def test_files_need_a_login(client):
    r = await client.get("/troubleshooter/files/10")

    assert await r.read() != b"jpeg-bytes"
    assert "telegram-widget.js" in await r.text()


async def test_a_file_outside_the_files_folder_is_never_served(client):
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/files/12", headers=headers)

    assert r.status == 404


async def test_logging_out_clears_the_cookie(client):
    headers = await signed_in(client)

    r = await client.post(
        "/troubleshooter/logout", headers=headers, allow_redirects=False
    )

    assert r.status == 302
    assert r.cookies["troubleshooter_session"].value == ""


async def test_the_bare_address_goes_to_the_home_page(client):
    r = await client.get("/troubleshooter", allow_redirects=False)

    assert r.headers["Location"] == "/troubleshooter/"


async def test_pages_are_not_cached_or_framed(client):
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/", headers=headers)

    assert r.headers["Cache-Control"] == "private, no-store"
    assert r.headers["X-Frame-Options"] == "DENY"


async def test_users_are_told_the_site_is_read_only_and_how_to_report(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/", headers=headers)).text()

    assert "Tap 💬 Feedback in <a href='https://t.me/ts_bot'>@ts_bot</a>" in text
    assert "Admin Panel" not in text


@pytest.mark.parametrize("user_id", [9999, 4444], ids=["owner", "admin"])
async def test_admins_are_told_to_edit_in_the_bot(client, site, user_id):
    site["troubleshooter_admins"][4444] = "admin"
    headers = await signed_in(client, user_id)

    text = await (await client.get("/troubleshooter/", headers=headers)).text()

    assert "⚙️ Admin Panel in <a href='https://t.me/ts_bot'>@ts_bot</a>" in text
    assert "Feedback" not in text


async def test_every_page_has_the_read_only_footer(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/io", headers=headers)).text()

    assert "<footer>This website is read-only." in text


async def test_the_login_page_has_no_footer(client):
    text = await (await client.get("/troubleshooter/")).text()

    assert "<footer>" not in text


async def test_home_links_the_wtg_search_and_io_boards(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/", headers=headers)).text()

    assert "Search 3 WTG serials" in text
    assert "/troubleshooter/io'>" in text


@pytest.mark.parametrize("query", ["A1", "WTA01", "a 01"])
async def test_a_wtg_shows_its_serial_and_ip(client, monkeypatch, query):
    monkeypatch.setattr(SETTINGS, "wtg_prefix", "WT")
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/wtg", params={"q": query}, headers=headers)

    text = await r.text()
    assert "WTG WTA01" in text
    assert "<code>1000001</code>" in text
    assert "<code>192.0.2.11</code>" in text


async def test_an_unknown_wtg_says_so(client):
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/wtg", params={"q": "Z99"}, headers=headers)

    assert "No WTG matches" in await r.text()


async def test_the_io_boards_are_listed(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/io", headers=headers)).text()

    assert "/troubleshooter/io/io1'>IO Board 1" in text
    assert "/troubleshooter/io/io2'>IO Board 2" in text


async def test_an_io_board_shows_its_pins_by_section(client):
    headers = await signed_in(client)

    text = await (await client.get("/troubleshooter/io/io1", headers=headers)).text()

    assert "<h1>IO Board 1</h1>" in text
    assert "Node 1" in text
    assert text.index("<h2>Power</h2>") < text.index("<h2>Signals</h2>")
    assert "<code>X1.1</code></td><td>24V &lt;supply&gt;</td>" in text
    assert "<code>X2.1</code></td><td></td>" in text


async def test_an_unknown_io_board_is_not_found(client):
    headers = await signed_in(client)

    r = await client.get("/troubleshooter/io/io9", headers=headers)

    assert r.status == 404


@pytest.mark.parametrize(
    "text,expected",
    [
        ("<b>hi</b>", "&lt;b&gt;hi&lt;/b&gt;"),
        ("*bold* and _soft_", "<b>bold</b> and <i>soft</i>"),
        ("run `reset`", "run <code>reset</code>"),
        ("```\nline 1\nline 2```", "<pre>line 1\nline 2</pre>"),
        (
            "[site](https://a.b/c)",
            '<a href="https://a.b/c" rel="noopener noreferrer">site</a>',
        ),
        ("[bad](javascript:alert(1))", "[bad](javascript:alert(1))"),
        (r"snake\_case", "snake_case"),
        ("*<i>*", "<b>&lt;i&gt;</b>"),
        (None, ""),
    ],
    ids=[
        "html",
        "bold-italic",
        "code",
        "pre",
        "link",
        "script-link",
        "escaped",
        "html-in-bold",
        "empty",
    ],
)
def test_telegram_markdown_becomes_safe_html(text, expected):
    assert markdown(text) == expected
