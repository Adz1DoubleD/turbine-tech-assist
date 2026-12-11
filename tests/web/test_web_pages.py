import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from weather_assist import Forecast, Lightning, Sea, SeaReading, Tide, Weather, WindHour
from web_setup import APPROVED, STRANGER, form_token, signed_in

import turbine_tech_assist.weather as weather_module
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA
from turbine_tech_assist.web.pages import markdown


async def test_without_a_login_the_login_form_is_shown(client):
    r = await client.get("/turbine-tech-assist/codes", params={"q": "E100"})

    text = await r.text()
    assert "<form method='post' action='/turbine-tech-assist/login'>" in text
    assert "telegram" not in text.lower()
    assert "Reset" not in text


@pytest.mark.parametrize("tamper", ["signature", "expired", "user"])
async def test_a_forged_or_old_session_is_refused(client, tamper):
    headers = await signed_in(client)
    value = headers["Cookie"].split("=", 1)[1]
    uid, expires, who, sig = value.split(".")
    if tamper == "signature":
        value = f"{uid}.{expires}.{who}.{'0' * len(sig)}"
    elif tamper == "expired":
        value = f"{uid}.{int(time.time()) - 10}.{who}.{sig}"
    else:
        value = f"{STRANGER}.{expires}.{who}.{sig}"

    r = await client.get(
        "/turbine-tech-assist/codes",
        params={"q": "E100"},
        headers={"Cookie": f"turbine_tech_assist_session={value}"},
    )

    assert "action='/turbine-tech-assist/login'" in await r.text()


async def test_someone_the_bot_has_not_approved_is_kept_out(client):
    headers = await signed_in(client, STRANGER)

    r = await client.get("/turbine-tech-assist/", headers=headers)

    assert r.status == 403
    text = await r.text()
    assert "No access" in text
    assert "action='/turbine-tech-assist/request-access'" in text


@pytest.mark.parametrize("user_id", [9999, 4444], ids=["owner", "admin"])
async def test_the_owner_and_admins_get_in(client, site, user_id):
    site.admins[4444] = "admin"
    headers = await signed_in(client, user_id)

    r = await client.get("/turbine-tech-assist/", headers=headers)

    assert r.status == 200


async def test_losing_approval_in_the_bot_locks_the_site_too(client, site):
    headers = await signed_in(client)
    site.approved.discard(APPROVED)

    r = await client.get("/turbine-tech-assist/", headers=headers)

    assert r.status == 403


async def test_home_has_the_code_search_tiles_and_the_top_content(client):
    headers = await signed_in(client)

    text = await (await client.get("/turbine-tech-assist/", headers=headers)).text()

    assert "action='/turbine-tech-assist/search' role='search'" in text
    assert "placeholder='Codes, parts, Task Lists, Library…'" in text
    assert "<b>Fault Codes</b><br><span>2 codes</span>" in text
    assert "<b>Spare Parts</b><br><span>1 parts</span>" in text
    assert "<nav class='bar'" in text
    bar = text[text.index("<nav class='bar'") :]
    assert [
        label
        for label in ("Home", "Search", "Settings", "Task Lists")
        if f"{label}</a>" in bar
    ] == ["Home", "Search"]
    assert "/turbine-tech-assist/library/1'>Gearbox" in text
    assert "Oil change" not in text
    assert text.index(">Gearbox<") < text.index(">Lost<")
    assert (
        "<a class='round' href='/turbine-tech-assist/profile' aria-label='Profile'>"
        in text
    )
    assert "onclick='toggleTheme()'" not in text and "Log out" not in text


async def test_settings_has_the_light_and_dark_choice_and_log_out(client):
    text = await (
        await client.get(
            "/turbine-tech-assist/profile", headers=await signed_in(client)
        )
    ).text()
    login = await (await client.get("/turbine-tech-assist/login")).text()

    for pick in ("light", "dark", "auto"):
        assert f"data-pick='{pick}'" in text
    assert (
        ">Auto</button>" in text
        and "Requests always" not in text
        and "function setTheme(" in text
    )
    assert "action='/turbine-tech-assist/logout'" in text
    assert "<button type='submit'>Log out</button>" in text
    assert "onclick='toggleTheme()'" in login
    assert "aria-label='Profile'" not in login


async def test_an_exact_code_opens_its_page(client):
    headers = await signed_in(client)

    r = await client.get(
        "/turbine-tech-assist/codes", params={"q": " E100 "}, headers=headers
    )

    assert r.url.path == "/turbine-tech-assist/codes/5"
    text = await r.text()
    assert "Reset &lt;the&gt; pump" in text
    assert "Seal kit" in text


async def test_a_near_code_suggests_matches(client):
    headers = await signed_in(client)

    r = await client.get(
        "/turbine-tech-assist/codes", params={"q": "E10"}, headers=headers
    )

    text = await r.text()
    assert "Did you mean" in text
    assert "/turbine-tech-assist/codes/5" in text
    assert "/turbine-tech-assist/codes/6" in text


async def test_an_unknown_code_page_is_not_found(client):
    headers = await signed_in(client)

    r = await client.get("/turbine-tech-assist/codes/404", headers=headers)

    assert r.status == 404


async def test_parts_show_both_numbers_and_the_location(client, monkeypatch):
    monkeypatch.setattr(SETTINGS, "stock_no_label", "Store No")
    headers = await signed_in(client)

    r = await client.get(
        "/turbine-tech-assist/parts", params={"q": "yaw"}, headers=headers
    )

    text = await r.text()
    assert "<b>YAW MOTOR</b>" in text
    assert "<code>PN123</code>" in text
    assert "Store No: <code>998877</code>" in text
    assert "B016" in text


async def test_a_folder_lists_its_pages(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/library/1", headers=headers)
    ).text()

    assert "/turbine-tech-assist/library/2'>Oil change" in text


async def test_a_page_shows_its_text_and_picture(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/library/2", headers=headers)
    ).text()

    assert "<a class='back' href='/turbine-tech-assist/library/1'>" in text
    assert "</svg>Gearbox</a>" in text
    assert "Use <b>new</b> oil" in text
    assert 'href="https://example.com/m"' in text
    assert "<img src='/turbine-tech-assist/files/10'" in text


async def test_a_missing_file_says_so(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/library/3", headers=headers)
    ).text()

    assert text.count("isn't on the website yet") == 2


async def test_files_are_served_to_approved_people(client):
    headers = await signed_in(client)

    r = await client.get("/turbine-tech-assist/files/10", headers=headers)

    assert r.status == 200
    assert await r.read() == b"jpeg-bytes"
    assert r.headers["Cache-Control"] == "private, max-age=3600"


async def test_files_need_a_login(client):
    r = await client.get("/turbine-tech-assist/files/10")

    assert await r.read() != b"jpeg-bytes"
    assert "action='/turbine-tech-assist/login'" in await r.text()


async def test_a_file_outside_the_files_folder_is_never_served(client):
    headers = await signed_in(client)

    r = await client.get("/turbine-tech-assist/files/12", headers=headers)

    assert r.status == 404


async def test_logging_out_clears_the_cookie(client):
    headers = await signed_in(client)
    token = await form_token(client, headers)

    r = await client.post(
        "/turbine-tech-assist/logout",
        data={"csrf": token},
        headers=headers,
        allow_redirects=False,
    )

    assert r.status == 302
    assert r.cookies["turbine_tech_assist_session"].value == ""


async def test_a_form_without_its_token_is_refused(client):
    headers = await signed_in(client)

    r = await client.post("/turbine-tech-assist/logout", data={}, headers=headers)
    forged = await client.post(
        "/turbine-tech-assist/logout", data={"csrf": "0" * 64}, headers=headers
    )

    assert r.status == forged.status == 403


async def test_admins_get_the_admin_tab_and_everyone_else_does_not(client):
    user = await (
        await client.get("/turbine-tech-assist/", headers=await signed_in(client))
    ).text()
    owner = await (
        await client.get("/turbine-tech-assist/", headers=await signed_in(client, 9999))
    ).text()

    assert "/turbine-tech-assist/admin'" not in user
    assert owner.count("href='/turbine-tech-assist/admin'") == 2
    assert "Admin Panel" not in owner and "/turbine-tech-assist/add'" not in owner


async def test_the_admin_page_has_the_admin_links_for_admins_only(client):
    owner = await client.get(
        "/turbine-tech-assist/admin", headers=await signed_in(client, 9999)
    )
    user = await client.get(
        "/turbine-tech-assist/admin", headers=await signed_in(client)
    )

    text = await owner.text()
    assert owner.status == 200 and user.status == 403
    links = [
        "<h2>Entries</h2>",
        "href='/turbine-tech-assist/add'>Add Entry</a>",
        "href='/turbine-tech-assist/vessels'>Vessels (0)</a>",
        "<h2>People</h2>",
        "href='/turbine-tech-assist/invite'>Invite Someone</a>",
        "href='/turbine-tech-assist/users'>Users (1)</a>",
        "href='/turbine-tech-assist/admin/feedback'>Feedback (0)</a>",
        "<h2>Data</h2>",
        "href='/turbine-tech-assist/admin/stats'>Stats</a>",
        "href='/turbine-tech-assist/import'>Import</a>",
        "href='/turbine-tech-assist/export'>Export</a>",
    ]
    assert all(link in text for link in links)
    assert [text.index(link) for link in links] == sorted(
        text.index(link) for link in links
    )
    assert "Notifications" not in text
    assert text.count(" class=on>") == 2


async def test_computers_get_the_links_in_the_header_instead_of_the_bottom_bar(client):
    text = await (
        await client.get("/turbine-tech-assist/", headers=await signed_in(client))
    ).text()

    assert "<nav class='top' aria-label='Main'>" in text
    assert "nav.top {{" not in text and "@media (min-width: 760px)" in text
    assert "nav.bar { display: none; }" in text


async def test_add_entry_lets_admins_choose_what_to_add(client):
    owner = await client.get(
        "/turbine-tech-assist/add", headers=await signed_in(client, 9999)
    )
    user = await client.get("/turbine-tech-assist/add", headers=await signed_in(client))

    text = await owner.text()
    assert owner.status == 200 and user.status == 403
    for href, title in (
        ("codes/new", "Fault Code"),
        ("parts/new", "Spare Part"),
        ("task-lists/new", "Task List"),
        ("library/new?parent=0", "Library"),
    ):
        assert f"href='/turbine-tech-assist/{href}'>" in text
        assert f"<b>{title}</b>" in text


async def test_feedback_is_sent_from_profile_not_home(client):
    headers = await signed_in(client)
    home = await (await client.get("/turbine-tech-assist/", headers=headers)).text()
    profile = await (
        await client.get("/turbine-tech-assist/profile", headers=headers)
    ).text()
    form = await (
        await client.get("/turbine-tech-assist/feedback?new", headers=headers)
    ).text()

    assert "/turbine-tech-assist/feedback'" not in home
    assert "href='/turbine-tech-assist/feedback?new'>Send Feedback</a>" in profile
    assert "href='/turbine-tech-assist/feedback'>Your feedback</a>" in profile
    assert "name='title'" in form and "name='message'" in form


@pytest.mark.parametrize(
    "path,params,link",
    [
        ("/turbine-tech-assist/codes/5", None, "/turbine-tech-assist/codes/5/edit"),
        (
            "/turbine-tech-assist/parts",
            {"q": "yaw"},
            "/turbine-tech-assist/parts/1/edit",
        ),
        (
            "/turbine-tech-assist/codes",
            {"q": "E999"},
            "/turbine-tech-assist/codes/new?code=E999",
        ),
    ],
    ids=["code", "part", "missing-code"],
)
@pytest.mark.parametrize("admin", [True, False], ids=["admin", "user"])
async def test_only_admins_get_edit_links(client, path, params, link, admin):
    headers = await signed_in(client, 9999 if admin else APPROVED)

    text = await (await client.get(path, params=params, headers=headers)).text()

    assert (f"href='{link}'" in text) is admin


async def test_the_bare_address_goes_to_the_home_page(client):
    r = await client.get("/turbine-tech-assist", allow_redirects=False)

    assert r.headers["Location"] == "/turbine-tech-assist/"


async def test_pages_are_not_cached_or_framed(client):
    headers = await signed_in(client)

    r = await client.get("/turbine-tech-assist/", headers=headers)

    assert r.headers["Cache-Control"] == "private, no-store"
    assert r.headers["X-Frame-Options"] == "DENY"


@pytest.fixture
def weather_on(monkeypatch):
    calls = []

    async def get_weather(tomorrow=False):
        calls.append((tomorrow, None))
        when = datetime(2026, 12, 10, 14, tzinfo=ZoneInfo("Europe/London"))
        return Weather(
            tomorrow,
            Sea(
                True,
                None if tomorrow else SeaReading(when, 1.15, "W", "yellow"),
                [SeaReading(when.replace(hour=15), 1.4, None, "red")],
                b"png",
            ),
            Forecast(
                True,
                "SS1",
                [WindHour(when, 11.2, 16.5, "W", "green")],
                [Lightning(when, when.replace(hour=19), "amber")],
                [
                    Tide(when.replace(hour=18), "Low", 1.0, "Ramsgate", 0.6),
                    Tide(when.replace(hour=23), "High", 4.8, "Ramsgate", 0.1),
                ],
            ),
        )

    monkeypatch.setattr(SETTINGS, "cefas_buoy", "123")
    monkeypatch.setattr(weather_module, "get_weather", get_weather)
    return calls


async def test_the_weather_shows_today_with_its_chart(client, weather_on):
    headers = await signed_in(client)

    home = await (await client.get("/turbine-tech-assist/", headers=headers)).text()
    text = await (
        await client.get("/turbine-tech-assist/weather", headers=headers)
    ).text()

    assert "<b>Weather</b>" in home
    assert "href='/turbine-tech-assist/weather'>" in home
    assert weather_on == [(False, None)]
    assert "<h2>Sea state</h2>" in text
    assert "<b>Now</b> <span class='level yellow'>1.15 m</span> W · " in text
    assert "buoy at 14:00" in text
    assert "<td>15:00</td><td><span class='level red'>1.40 m</span></td>" in text
    assert "<h2>Wind · SS1</h2>" in text
    assert "<span class='level green'>11.2 m/s</span></td><td>16.5 m/s" in text
    assert "<b>Lightning risk</b><br>Amber: 14:00–19:00" in text
    assert text.index("Lightning risk") < text.index("<h2>Sea state</h2>")
    assert "<h2>Tides · Ramsgate</h2>" in text
    assert (
        "<b>Low water</b> 18:00 · 1.0 m <span class='muted'>· surge +0.6 m</span>"
        in text
    )
    assert "<b>High water</b> 23:00 · 4.8 m</li>" in text
    assert "Over the limit" in text
    assert "data:image/png;base64,cG5n" in text
    assert "*" not in text.split("<body", 1)[1].split("<nav", 1)[0]
    assert "weather?day=tomorrow'>Tomorrow" in text
    assert "https://wavenet.cefas.co.uk/details/123/INT" in text


async def test_the_weather_can_show_tomorrow(client, weather_on):
    headers = await signed_in(client)

    r = await client.get(
        "/turbine-tech-assist/weather", params={"day": "tomorrow"}, headers=headers
    )

    assert weather_on == [(True, None)]
    assert "Weather tomorrow" in await r.text()


async def test_no_weather_page_without_weather_settings(client):
    headers = await signed_in(client)

    home = await (await client.get("/turbine-tech-assist/", headers=headers)).text()
    r = await client.get("/turbine-tech-assist/weather", headers=headers)

    assert "🌦 View Weather" not in home
    assert r.status == 404


async def test_home_links_the_wtg_search_and_io_boards(client):
    headers = await signed_in(client)

    text = await (await client.get("/turbine-tech-assist/", headers=headers)).text()

    assert "<b>Turbine Map</b><br><span>3 WTGs</span>" in text
    assert "/turbine-tech-assist/io'>" in text


@pytest.mark.parametrize("query", ["A1", "WTA01", "a 01"])
async def test_a_wtg_shows_its_serial_and_ip(client, monkeypatch, query):
    monkeypatch.setattr(SETTINGS, "wtg_prefix", "WT")
    headers = await signed_in(client)

    r = await client.get(
        "/turbine-tech-assist/wtg", params={"q": query}, headers=headers
    )

    text = await r.text()
    assert "<b>WTA01</b>" in text and "WTG WTA01" not in text
    assert "<code>1000001</code>" in text
    assert "<code>192.0.2.11</code>" in text


async def test_an_unknown_wtg_says_so(client):
    headers = await signed_in(client)

    r = await client.get(
        "/turbine-tech-assist/wtg", params={"q": "Z99"}, headers=headers
    )

    assert "No WTG matches" in await r.text()


async def test_the_io_boards_are_listed(client):
    headers = await signed_in(client)

    text = await (await client.get("/turbine-tech-assist/io", headers=headers)).text()

    assert "/turbine-tech-assist/io/io1'>IO Board 1" in text
    assert "/turbine-tech-assist/io/io2'>IO Board 2" in text


async def test_an_io_board_shows_its_pins_by_section(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/io/io1", headers=headers)
    ).text()

    assert "<h1>IO Board 1</h1>" in text
    assert "Node 1" in text
    assert text.index("<h2>Power</h2>") < text.index("<h2>Signals</h2>")
    assert "<code>X1.1</code></td><td>24V &lt;supply&gt;</td>" in text
    assert "<code>X2.1</code></td><td></td>" in text


async def test_an_unknown_io_board_is_not_found(client):
    headers = await signed_in(client)

    r = await client.get("/turbine-tech-assist/io/io9", headers=headers)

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
def test_markdown_becomes_safe_html(text, expected):
    assert markdown(text) == expected


async def test_a_code_links_to_the_codes_either_side(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/codes/5", headers=headers)
    ).text()

    assert (
        "href='/turbine-tech-assist/codes/4'><svg" in text
        and "M15 18l-6-6 6-6'/></svg>Prev</a>" in text
    )
    assert "href='/turbine-tech-assist/codes/6'>Next<svg" in text
    assert "M9 18l6-6-6-6" in text


async def test_every_page_uses_the_app_icon_in_the_browser_tab(client):
    text = await (await client.get("/turbine-tech-assist/")).text()

    assert (
        "<link rel='icon' type='image/png' href='/turbine-tech-assist/icon-192.png'>"
        in text
    )


async def test_home_has_the_task_search(client):
    headers = await signed_in(client)

    text = await (await client.get("/turbine-tech-assist/", headers=headers)).text()

    assert "<b>Task Lists</b><br><span>3 lists</span>" in text
    assert text.count("href='/turbine-tech-assist/task-lists'") == 1
    assert "Search 3 Task Lists" not in text


async def test_the_task_list_and_a_search(client):
    headers = await signed_in(client)

    async def page(**params):
        r = await client.get(
            "/turbine-tech-assist/task-lists", params=params, headers=headers
        )
        return await r.text()

    every = await page()
    found = await page(q="pmup seels")
    nothing = await page(q="turbine")

    assert (
        "<span><code>3</code> Pump Retrofit</span></div>"
        "<div class='row'><span><code>7</code> Pump Seals</span>"
    ) in every
    assert (
        "<span><code>7</code> Pump Seals</span></div>"
        "<div class='row'><span><code>3</code> Pump Retrofit</span>"
    ) in found
    assert "class='remove'" not in every and ">Edit</button>" not in every
    assert "Gearbox" not in found
    assert "No task lists match <b>turbine</b>" in nothing


async def test_every_page_has_the_light_dark_switch(client):
    text = await (await client.get("/turbine-tech-assist/")).text()

    assert "onclick='toggleTheme()'" in text
    assert "localStorage.getItem('theme')" in text
    assert ":root[data-theme=dark]" in text
    assert "@media (prefers-color-scheme: dark)" in text
    assert "<nav class='bar'" not in text


@pytest.mark.parametrize(("path", "on"), [("", "Home"), ("search", "Search")])
async def test_the_bottom_bar_marks_the_page_you_are_on(client, path, on):
    headers = await signed_in(client)

    text = await (
        await client.get(f"/turbine-tech-assist/{path}", headers=headers)
    ).text()

    assert f"href='/turbine-tech-assist/{path}' class=on>" in text
    assert text.count(" class=on>") == 2
    assert text.split(" class=on>", 1)[1].split("</a>", 1)[0].endswith(on)


@pytest.mark.parametrize(
    ("path", "heading"),
    [("codes", "Fault Codes"), ("parts", "Spare Parts"), ("wtg", "Turbine Map")],
)
async def test_an_empty_search_shows_just_the_search_box(client, path, heading):
    headers = await signed_in(client)

    text = await (
        await client.get(f"/turbine-tech-assist/{path}", headers=headers)
    ).text()

    assert f"<h1>{heading}</h1>" in text
    assert "autofocus" in text
    assert "No " not in text.split("<main>", 1)[1]


async def test_with_r2_files_come_from_r2_and_fall_back_to_the_folder(
    client, monkeypatch
):
    import turbine_tech_assist.web.browse as web_browse

    monkeypatch.setattr(SETTINGS, "r2_bucket", "files")
    for a in DATA.attachments:
        a["status"] = "saved"
    asked = []

    async def r2(method, key, data=b"", kind=""):
        asked.append((method, key))
        return b"%PDF-from-r2" if key == "pdf/gone.pdf" else None

    monkeypatch.setattr(web_browse, "r2", r2)
    headers = await signed_in(client)

    from_r2 = await client.get("/turbine-tech-assist/files/11", headers=headers)
    from_folder = await client.get("/turbine-tech-assist/files/10", headers=headers)
    page = await (
        await client.get("/turbine-tech-assist/library/3", headers=headers)
    ).text()

    assert await from_r2.read() == b"%PDF-from-r2"
    assert from_r2.headers["Content-Type"] == "application/pdf"
    assert from_r2.headers["Cache-Control"] == "private, max-age=3600"
    assert await from_folder.read() == b"jpeg-bytes"
    assert asked == [("GET", "pdf/gone.pdf"), ("GET", "images/pump.jpg")]
    assert "isn't on the website yet" not in page
    assert (
        await client.get("/turbine-tech-assist/files/12", headers=headers)
    ).status == 404


async def test_the_owner_undoes_a_change_from_the_email_link(client, monkeypatch):
    import turbine_tech_assist.web.people as web_people

    done = []

    async def undo_change(user, ref):
        done.append((user.id, ref))
        return "↩️ Undone."

    monkeypatch.setattr(web_people, "undo_change", undo_change)
    owner = await signed_in(client, 9999)

    page = await (
        await client.get("/turbine-tech-assist/undo/code:5:0", headers=owner)
    ).text()
    assert "<h1>Undo this change?</h1>" in page
    assert done == []

    token = await form_token(client, owner)
    r = await client.post(
        "/turbine-tech-assist/undo/code:5:0", data={"csrf": token}, headers=owner
    )
    assert "↩️ Undone." in await r.text()
    assert done == [(9999, "code:5:0")]

    admin = await signed_in(client)
    refused = await client.get("/turbine-tech-assist/undo/code:5:0", headers=admin)
    assert refused.status == 403


async def test_the_fault_codes_page_offers_add_to_admins_only(client):
    owner = await (
        await client.get(
            "/turbine-tech-assist/codes", headers=await signed_in(client, 9999)
        )
    ).text()
    user = await (
        await client.get("/turbine-tech-assist/codes", headers=await signed_in(client))
    ).text()

    assert "href='/turbine-tech-assist/codes/new'>Add Fault Code</a>" in owner
    assert "codes/new" not in user


async def test_a_wtg_with_a_position_shows_it_and_opens_in_maps(client, monkeypatch):
    monkeypatch.setattr(SETTINGS, "wtg_prefix", "WT")
    monkeypatch.setitem(
        DATA.turbines,
        "WTA01",
        {"serial": 1, "ip": "192.0.2.11", "latitude": 51.5786, "longitude": -1.4576},
    )

    text = await (
        await client.get(
            "/turbine-tech-assist/wtg?q=A1", headers=await signed_in(client)
        )
    ).text()
    plain = await (
        await client.get(
            "/turbine-tech-assist/wtg?q=A2", headers=await signed_in(client)
        )
    ).text()

    assert "Position: <code>51° 34.716′N 01° 27.456′W</code>" in text
    assert "query=51.5786,-1.4576' target='_blank'" in text and "Open in Maps" in text
    assert "Position" not in plain and "Open in Maps" not in plain


async def test_a_substation_has_its_own_heading_and_is_not_counted_as_a_wtg(
    client, monkeypatch
):
    monkeypatch.setattr(SETTINGS, "wtg_prefix", "WT")
    monkeypatch.setitem(
        DATA.turbines,
        "WTOSS1",
        {"serial": None, "ip": None, "latitude": 51.6, "longitude": 1.4},
    )
    headers = await signed_in(client)

    page = await (
        await client.get("/turbine-tech-assist/wtg?q=SS1", headers=headers)
    ).text()
    home = await (await client.get("/turbine-tech-assist/", headers=headers)).text()

    assert "<b>OSS1</b>" in page and "<title>OSS1" in page and "Open in Maps" in page
    assert "Serial:" not in page and "IP:" not in page
    assert "<span>3 WTGs</span>" in home


async def test_last_seen_is_saved_while_someone_uses_the_site_once_an_hour(
    client, monkeypatch
):
    import turbine_tech_assist.web.auth as web_auth

    headers = await signed_in(client)
    await client.get("/turbine-tech-assist/", headers=headers)
    await client.get("/turbine-tech-assist/search", headers=headers)
    monkeypatch.setitem(web_auth.SEEN, APPROVED, time.time() - 3601)
    await client.get("/turbine-tech-assist/", headers=headers)
    await client.get("/turbine-tech-assist/", headers=await signed_in(client, STRANGER))

    assert [c.args for c in web_auth.user_seen.await_args_list] == [
        (APPROVED,),
        (APPROVED,),
    ]


async def test_table_headings_stay_on_one_line(client):
    text = await (await client.get("/turbine-tech-assist/login")).text()

    assert "th {" in text and "font-weight: 600; white-space: nowrap; }" in text


async def test_parts_and_content_pages_show_who_added_and_edited_them(
    client, site, monkeypatch
):
    edit = {"by": "Ann Lee", "at": "2026-12-01 09:00", "changes": {}}
    monkeypatch.setitem(site.parts[0], "added_by", "Sam Smith")
    monkeypatch.setitem(site.parts[0], "edits", [edit])
    node = DATA.content[0]
    monkeypatch.setitem(node, "edits", [edit])
    headers = await signed_in(client)

    part = await (
        await client.get("/turbine-tech-assist/parts?q=PN123", headers=headers)
    ).text()
    page = await (
        await client.get(f"/turbine-tech-assist/library/{node['id']}", headers=headers)
    ).text()

    assert "Added by Sam Smith<br>Edited by Ann Lee (2026-12-01 09:00)" in part
    assert "Edited by Ann Lee (2026-12-01 09:00)" in page


async def test_admins_remove_task_lists_after_tapping_edit(client):
    text = await (
        await client.get(
            "/turbine-tech-assist/task-lists", headers=await signed_in(client, 9999)
        )
    ).text()

    assert "<div class='card task-lists' id='task-lists'>" in text
    assert "<a class='remove' href='/turbine-tech-assist/task-lists/3/remove'>" in text
    assert ">Edit</button>" in text and "toggle('editing')" in text
