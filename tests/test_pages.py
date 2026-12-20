import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from weather_assist import Forecast, Lightning, Sea, SeaReading, Tide, Weather, WindHour

import turbine_tech_assist.weather as weather_module
from site_setup import APPROVED, STRANGER, form_token, signed_in
from turbine_tech_assist.pages import markdown
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA


async def test_without_a_login_the_login_form_is_shown(client):
    r = await client.get("/turbine-tech-assist/codes", params={"q": "E100"})

    text = await r.text()
    assert "<form method='post' action='/turbine-tech-assist/login'>" in text
    assert "telegram" not in text.lower()
    assert "Reset" not in text


async def test_every_page_shows_loading_and_pull_to_refresh(client):
    headers = await signed_in(client)
    signed = await (await client.get("/turbine-tech-assist/", headers=headers)).text()
    login = await (await client.get("/turbine-tech-assist/codes")).text()
    for text in (signed, login):
        assert "bar.className = 'loading-bar'" in text
        assert "body.loading .loading-bar { opacity: 1; }" in text
        assert "if (!navigator.onLine) return;" in text
        assert "location.reload();" in text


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
    assert "placeholder='Codes, parts, task lists, library…'" in text
    assert "<b>Fault Codes</b><br><span>2 codes</span>" in text
    assert "<b>Spare Parts</b><br><span>1 parts</span>" in text
    assert "<nav class='bar'" in text
    bar = text[text.index("<nav class='bar'") :]
    assert [
        label
        for label in ("Home", "Search", "Settings", "Task Lists")
        if f"{label}</a>" in bar
    ] == ["Home", "Search"]
    assert "/turbine-tech-assist/library/gearbox'>Gearbox" in text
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
    assert "<button type='submit' class='quiet small'>Log Out</button>" in text
    assert "onclick='toggleTheme()'" in login
    assert "aria-label='Profile'" not in login


async def test_an_exact_code_opens_its_page(client):
    headers = await signed_in(client)

    r = await client.get(
        "/turbine-tech-assist/codes", params={"q": " E100 "}, headers=headers
    )

    assert r.url.path == "/turbine-tech-assist/codes/E100"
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
    assert "/turbine-tech-assist/codes/E100" in text
    assert "/turbine-tech-assist/codes/E101" in text


async def test_a_code_page_leaves_out_empty_sections(client):
    from turbine_tech_assist.store import DATA

    headers = await signed_in(client)
    DATA.codes["E100"]["parts"] = "  "
    full = await (
        await client.get("/turbine-tech-assist/codes/E100", headers=headers)
    ).text()
    empty = await (
        await client.get("/turbine-tech-assist/codes/E101", headers=headers)
    ).text()

    assert (
        "<div class='card'><div class='text'><b>Advice</b>\nReset &lt;the&gt; pump"
        "</div></div>"
    ) in full
    assert "<b>Parts</b>" not in full
    assert "<b>Advice</b>" not in empty and "<b>Parts</b>" not in empty
    assert "<div class='card'></div>" not in empty

    DATA.codes["E100"]["parts"] = "Seal kit"
    both = await (
        await client.get("/turbine-tech-assist/codes/E100", headers=headers)
    ).text()

    assert both.index("<b>Advice</b>") < both.index("<b>Parts</b>")
    assert "pump</div><div class='text'><b>Parts</b>\nSeal kit" in both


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
    assert "1 spare part matches <b>yaw</b>" in text


async def test_more_than_twenty_parts_get_a_show_all_button(client):
    DATA.parts = [
        {"id": i, "part_no": f"PN{i}", "description": f"FILTER {i}"} for i in range(25)
    ]
    headers = await signed_in(client)

    async def text(params):
        return await (
            await client.get(
                "/turbine-tech-assist/parts", params=params, headers=headers
            )
        ).text()

    first, every = await text({"q": "filter"}), await text({"q": "filter", "all": ""})

    assert first.count("<div class='card'><b>FILTER") == 20
    assert (
        "<p class='muted'>25 spare parts match <b>filter</b> · showing the first 20</p>"
    ) in first
    assert "<p class='muted'>25 spare parts match <b>filter</b></p>" in every
    assert (
        "href='/turbine-tech-assist/parts?q=filter&amp;all'>Show all 25 Spare Parts</a>"
    ) in first
    assert every.count("<div class='card'><b>FILTER") == 25
    assert "Show all" not in every
    assert "narrow it down" not in every


async def test_over_a_hundred_parts_shows_a_hundred_and_says_narrow_it(client):
    DATA.parts = [
        {"id": i, "part_no": f"PN{i}", "description": f"BOLT {i}"} for i in range(130)
    ]
    headers = await signed_in(client)

    async def text(params):
        return await (
            await client.get(
                "/turbine-tech-assist/parts", params=params, headers=headers
            )
        ).text()

    first, every = await text({"q": "bolt"}), await text({"q": "bolt", "all": ""})

    assert "100+ spare parts match <b>bolt</b> · showing the first 20" in first
    assert "100+ spare parts match <b>bolt</b> · showing the first 100" in every
    assert ">Show the first 100 Spare Parts</a>" in first
    assert every.count("<div class='card'><b>BOLT") == 100
    assert "Add another word to narrow it down." in every
    assert "Show the first" not in every


async def test_a_folder_lists_its_pages(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/library/gearbox", headers=headers)
    ).text()

    assert "/turbine-tech-assist/library/gearbox/oil-change'>Oil change" in text


async def test_a_page_shows_its_text_and_picture(client):
    headers = await signed_in(client)

    text = await (
        await client.get(
            "/turbine-tech-assist/library/gearbox/oil-change", headers=headers
        )
    ).text()

    assert "<a class='back' href='/turbine-tech-assist/library/gearbox'>" in text
    assert "</svg>Gearbox</a>" in text
    assert "Use <b>new</b> oil" in text
    assert 'href="https://example.com/m"' in text
    assert "<img src='/turbine-tech-assist/files/10'" in text


async def test_a_missing_file_says_so(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/library/lost", headers=headers)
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
        ("library/new", "Library"),
    ):
        assert f"href='/turbine-tech-assist/{href}'>" in text
        assert f"<b>{title}</b>" in text


async def test_people_tell_the_owner_where_admins_would_add(client):
    headers = await signed_in(client)

    async def page(path):
        return await (
            await client.get(f"/turbine-tech-assist/{path}", headers=headers)
        ).text()

    home = await page("")
    codes = await page("codes")
    parts = await page("parts")
    profile = await page("profile")
    yours = await page("feedback")
    from_codes = await page("feedback?new&title=Missing+from+fault+codes&from=codes")
    plain = await page("feedback?new")
    sneaky = await page("feedback?new&from=//example.com")
    admin_home = await (
        await client.get("/turbine-tech-assist/", headers=await signed_in(client, 9999))
    ).text()

    tell = "'>Let us know</a></p>"
    assert "Something missing? <a href='/turbine-tech-assist/feedback?new&amp;" in home
    assert "title=Missing+from+the+library&amp;from=" in home and tell in home
    assert "title=Missing+from+fault+codes&amp;from=codes" + tell in codes
    assert "title=Missing+from+spare+parts&amp;from=parts" + tell in parts
    assert "Let us know" not in admin_home
    assert "href='/turbine-tech-assist/library/new?parent=0'>Add Here</a>" in admin_home
    assert "Send Feedback" not in home and "Send Feedback" not in profile
    assert "href='/turbine-tech-assist/feedback?new'>Send Feedback</a>" in yours
    assert "value='Missing from fault codes'" in from_codes
    assert "href='/turbine-tech-assist/codes'" in from_codes.split("<h1>")[0]
    assert "Fault Codes" in from_codes.split("<h1>")[0]
    assert "href='/turbine-tech-assist/feedback'" in plain.split("<h1>")[0]
    assert "href='/turbine-tech-assist/feedback'" in sneaky.split("<h1>")[0]
    assert "example.com" not in sneaky.split("<h1>")[0]
    assert "name='title'" in plain and "name='message'" in plain


@pytest.mark.parametrize(
    "path,params,link",
    [
        ("/turbine-tech-assist/codes/E100", None, "/turbine-tech-assist/codes/5/edit"),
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
    client.session.cookie_jar.update_cookies({"turbine_tech_assist_done": "Saved"})
    once = await client.get("/turbine-tech-assist/", headers=headers)

    assert r.headers["Cache-Control"] == "private, no-store"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "X-Offline" not in r.headers
    assert once.headers["X-Offline"] == "no"


@pytest.fixture
def weather_on(monkeypatch):
    calls = []

    async def get_weather(day=0):
        calls.append(day)
        when = datetime(2026, 12, 10, 14, tzinfo=ZoneInfo("Europe/London"))
        return Weather(
            day == 1,
            Sea(
                True,
                None if day else SeaReading(when, 1.15, "W", "yellow"),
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
            day,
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
    assert weather_on == [0]
    assert "<h2>Sea state</h2>" in text
    assert "<b>Now</b> <span class='level yellow'>1.15 m</span> W · " in text
    assert "buoy at 14:00" in text
    assert "<td>15:00</td><td><span class='level red'>1.40 m</span></td>" in text
    assert "<h2>Wind</h2>" in text and "SS1" not in text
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

    assert weather_on == [1]
    assert "Weather tomorrow" in await r.text()


async def test_each_day_this_week_has_a_button(client, weather_on):
    headers = await signed_in(client)
    today = datetime.now(ZoneInfo("Europe/London"))
    names = [f"{today + timedelta(days=d):%a}" for d in range(7)]

    texts = [
        await (
            await client.get(
                "/turbine-tech-assist/weather", params={"day": day}, headers=headers
            )
        ).text()
        for day in ("3", "7", "soon")
    ]

    assert weather_on == [3, 0, 0]
    assert f"<h1>Weather on {today + timedelta(days=3):%A}</h1>" in texts[0]
    assert f"weather?day=3' aria-current=page>{names[3]}</a>" in texts[0]
    assert f"weather?day=2'>{names[2]}</a>" in texts[0]
    assert f"weather?day=6'>{names[6]}</a></nav>" in texts[0]
    assert "<h1>Weather today</h1>" in texts[1] and "<h1>Weather today</h1>" in texts[2]


async def test_no_weather_page_without_weather_settings(client):
    headers = await signed_in(client)

    home = await (await client.get("/turbine-tech-assist/", headers=headers)).text()
    r = await client.get("/turbine-tech-assist/weather", headers=headers)

    assert "🌦 View Weather" not in home
    assert r.status == 404


async def test_home_links_the_wtg_search_and_io_boards_are_in_the_library(client):
    headers = await signed_in(client)

    text = await (await client.get("/turbine-tech-assist/", headers=headers)).text()
    old = await client.get("/turbine-tech-assist/io/io1", headers=headers)

    assert "<b>Turbine Map</b><br><span>3 WTGs</span>" in text
    assert "/turbine-tech-assist/io'>" not in text and "IO Boards" not in text
    assert old.status == 404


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
    from turbine_tech_assist.store import DATA

    headers = await signed_in(client)
    DATA.codes["D099"] = {"id": 4, "code": "D099", "advice": "", "parts": ""}

    text = await (
        await client.get("/turbine-tech-assist/codes/E100", headers=headers)
    ).text()

    assert (
        "href='/turbine-tech-assist/codes/D099'><svg" in text
        and "M15 18l-6-6 6-6'/></svg>Prev</a>" in text
    )
    assert "href='/turbine-tech-assist/codes/E101'>Next<svg" in text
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
    import turbine_tech_assist.browse as web_browse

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
        await client.get("/turbine-tech-assist/library/lost", headers=headers)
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
    import turbine_tech_assist.people as web_people

    done = []

    async def undo_change(user, ref):
        done.append((user.id, ref))
        return "↩️ Undone."

    monkeypatch.setattr(web_people, "undo_change", undo_change)
    owner = await signed_in(client, 9999)

    page = await client.get("/turbine-tech-assist/undo/code:5:0", headers=owner)
    assert page.status == 404 and done == []

    token = await form_token(client, owner)
    r = await client.post(
        "/turbine-tech-assist/undo/code:5:0", data={"csrf": token}, headers=owner
    )
    assert "↩️ Undone." in await r.text()
    assert done == [(9999, "code:5:0")]

    admin = await signed_in(client)
    token = await form_token(client, admin)
    refused = await client.post(
        "/turbine-tech-assist/undo/code:5:0", data={"csrf": token}, headers=admin
    )
    assert refused.status == 403 and done == [(9999, "code:5:0")]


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
    import turbine_tech_assist.auth as web_auth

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
        await client.get("/turbine-tech-assist/library/gearbox", headers=headers)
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
    assert "action='/turbine-tech-assist/task-lists/3/remove'" in text
    assert "<button type='submit' class='remove'>Remove</button>" in text
    assert ">Edit</button>" in text and "toggle('editing')" in text


async def test_readable_addresses_open_the_right_page_and_old_ones_dont(client):
    from yarl import URL

    from turbine_tech_assist.helpers import page_path
    from turbine_tech_assist.store import DATA

    headers = await signed_in(client)
    DATA.codes["13201/2"] = {"id": 9, "code": "13201/2", "advice": "Hi", "parts": ""}

    old_code = await client.get("/turbine-tech-assist/codes/6", headers=headers)
    folder = await client.get("/turbine-tech-assist/library/gearbox", headers=headers)
    inside = await client.get(
        "/turbine-tech-assist/library/gearbox/oil-change", headers=headers
    )
    old_number = await client.get("/turbine-tech-assist/library/1", headers=headers)
    slash = await client.get(
        URL("/turbine-tech-assist/codes/13201%2F2", encoded=True), headers=headers
    )

    assert page_path("codes", DATA.codes["13201/2"]) == "codes/13201%2F2"
    assert page_path("library", {"id": 7, "title": "Oil & Grease!"}) == (
        "library/oil-grease"
    )
    assert page_path("library", {"title": "Seals", "parent_id": 1}) == (
        "library/gearbox/seals"
    )
    assert old_code.status == 404
    assert folder.status == 200 and inside.status == 200
    assert old_number.status == 404
    assert slash.status == 200 and "<code>13201/2</code>" in await slash.text()


async def test_refusals_get_the_same_page_as_not_found(client, site):
    page = await client.get(
        "/turbine-tech-assist/vessels",
        headers={**await signed_in(client, APPROVED), "Accept": "text/html"},
    )
    text = await page.text()

    assert page.status == 403
    assert "<div class='hero'><svg" in text and "<h1>Can't do that</h1>" in text
    assert "Go to Home</a>" in text and "Go Back</button>" in text
