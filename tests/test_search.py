from site_setup import signed_in
from turbine_tech_assist.store import DATA


async def test_search_finds_library_pages_with_where_they_are(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/search?q=oil", headers=headers)
    ).text()

    assert "<h2>Library</h2>" in text
    assert (
        "<a class='hit' href='/turbine-tech-assist/library/gearbox/oil-change'><b><mark>Oil</mark> "
        "change</b><span class='muted'>Library › Gearbox</span>"
        "<span>Use new <mark>oil</mark>, see manual</span></a>"
    ) in text
    assert "Library · 1</a>" in text


async def test_search_shows_the_lines_of_a_page_that_match(client):
    DATA.content.append(
        {
            "id": 9,
            "parent_id": 1,
            "type": "page",
            "title": "IO Board 2",
            "body": "*Gear* notes\n\n*Digital Output*\n"
            "- *X54 – DO1* Gear oil cooling fan, low speed\n"
            "- *X54 – DO2* Gear oil cooling fan, high speed\n"
            "- *X54 – DO3* Gear oil pump, low speed",
            "sort_order": 1,
        }
    )
    headers = await signed_in(client)

    text = await (
        await client.get(
            "/turbine-tech-assist/search?q=gear+oil+low+speed&partial=1",
            headers=headers,
        )
    ).text()

    assert (
        "<span>X54 – DO1 <mark>Gear</mark> <mark>oil</mark> cooling fan, "
        "<mark>low</mark> <mark>speed</mark><br>X54 – DO3 <mark>Gear</mark> "
        "<mark>oil</mark> pump, <mark>low</mark> <mark>speed</mark></span>"
    ) in text
    assert "high" not in text
    pump = await (
        await client.get(
            "/turbine-tech-assist/search?q=pump&partial=1", headers=headers
        )
    ).text()
    assert pump.index("<h2>Library</h2>") < pump.index("<h2>Fault Codes</h2>")
    assert pump.index(">Library · 1") < pump.index(">Fault Codes · 1")


async def test_words_only_match_where_a_word_starts(client):
    DATA.codes["E102"] = {
        "id": 7,
        "code": "E102",
        "advice": "Wind is below the cut-in",
        "parts": "",
    }
    DATA.codes["E103"] = {
        "id": 8,
        "code": "E103",
        "advice": "Fan on low, then lower",
        "parts": "",
    }
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/search?q=low&partial=1", headers=headers)
    ).text()

    assert "<b>E103</b>" in text
    assert "Fan on <mark>low</mark>, then <mark>low</mark>er" in text
    assert "<b>E102</b>" not in text


async def test_more_than_ten_shows_ten_and_a_show_all_button(client):
    for i in range(12):
        DATA.codes[f"F{i}"] = {
            "id": 100 + i,
            "code": f"F{i}",
            "advice": "Check the valve",
            "parts": "",
        }
    headers = await signed_in(client)

    async def text(path):
        return await (await client.get(path, headers=headers)).text()

    every = await text("/turbine-tech-assist/search?q=valve&partial=1")
    codes = await text("/turbine-tech-assist/search?q=valve&only=codes&partial=1")

    assert every.count("<a class='hit'") == 10
    assert "Fault Codes · 12</a>" in every
    assert (
        "href='/turbine-tech-assist/search?q=valve&amp;only=codes'>"
        "Show all 12 Fault Codes</a>"
    ) in every
    assert codes.count("<a class='hit'") == 12
    assert "Show all" not in codes


async def test_plurals_and_io2_find_the_io_board_pages(client):
    DATA.content += [
        {
            "id": 9,
            "parent_id": 1,
            "type": "page",
            "title": "IO Board 2",
            "body": "*Digital Input*\n- *X31 – DI1* Smoke detector",
            "sort_order": 1,
        },
        {
            "id": 10,
            "parent_id": 1,
            "type": "page",
            "title": "IO Board 12",
            "body": "Spare board",
            "sort_order": 2,
        },
    ]
    headers = await signed_in(client)

    async def text(q):
        return await (
            await client.get(
                f"/turbine-tech-assist/search?q={q}&partial=1", headers=headers
            )
        ).text()

    plural, board, spaced = (
        await text("digital+inputs"),
        await text("io2"),
        await text("io+2"),
    )

    assert "<span><mark>Digital</mark> <mark>Input</mark></span>" in plural
    assert "<b>IO Board 2</b>" in board and "<b>IO Board 2</b>" in spaced
    assert "IO Board 12" not in board
    assert "Oil change" not in board


async def test_searching_a_pin_shows_only_that_pin(client):
    DATA.content.append(
        {
            "id": 9,
            "parent_id": 1,
            "type": "page",
            "title": "IO Board 1",
            "body": "- *X31 – DI1* Brake oil pump\n- *X40 – DI10* Coolant fan",
            "sort_order": 1,
        }
    )
    headers = await signed_in(client)

    for q in ("DI1", "di+1"):
        text = await (
            await client.get(
                f"/turbine-tech-assist/search?q={q}&partial=1", headers=headers
            )
        ).text()

        assert "<span>X31 – <mark>DI1</mark> Brake oil pump</span>" in text
        assert "Coolant" not in text


async def test_search_finds_codes_parts_and_task_lists_together(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/search?q=pump", headers=headers)
    ).text()

    assert "<h2>Fault Codes</h2>" in text
    assert "href='/turbine-tech-assist/codes/E100'><b>E100</b>" in text
    assert "Reset &lt;the&gt; <mark>pump</mark>" in text
    assert "<h2>Task Lists</h2>" in text
    assert "href='/turbine-tech-assist/task-lists?q=3'><b>3</b>" in text
    assert "<mark>Pump</mark> Retrofit" in text
    assert "<h2>Spare Parts</h2>" not in text
    assert (
        "class='chip on' href='/turbine-tech-assist/search?q=pump&amp;only='>All"
        in text
    )
    assert "Fault Codes · 1</a>" in text
    assert "id='results' aria-live='polite'" in text


async def test_search_finds_a_code_by_number_and_a_part_by_word(client):
    headers = await signed_in(client)

    async def results(q):
        return await (
            await client.get(
                f"/turbine-tech-assist/search?q={q}&partial=1", headers=headers
            )
        ).text()

    by_number = await results("E101")
    by_word = await results("yaw")

    assert "<b>E101</b>" in by_number
    assert "<b>E100</b>" in by_number
    assert by_number.index("<b>E101</b>") < by_number.index("<b>E100</b>")
    assert "<b><mark>YAW</mark> MOTOR</b>" in by_word
    assert "href='/turbine-tech-assist/parts?q=PN123'" in by_word
    assert "<html" not in by_word


async def test_search_can_show_just_one_kind(client):
    headers = await signed_in(client)

    text = await (
        await client.get(
            "/turbine-tech-assist/search?q=pump&only=task-lists&partial=1",
            headers=headers,
        )
    ).text()

    assert "<h2>Task Lists</h2>" in text
    assert "<h2>Fault Codes</h2>" not in text
    assert (
        "class='chip on' href='/turbine-tech-assist/search?q=pump&amp;only=task-lists'"
        in text
    )


async def test_search_says_when_nothing_matches_and_starts_empty(client):
    headers = await signed_in(client)

    nothing = await (
        await client.get("/turbine-tech-assist/search?q=zzzzqqq", headers=headers)
    ).text()
    empty = await (
        await client.get("/turbine-tech-assist/search", headers=headers)
    ).text()

    assert "Nothing matches <b>zzzzqqq</b>." in nothing
    assert "Results appear as you type." in empty
    assert "class='chips'" not in empty


async def test_search_needs_signing_in(client):
    r = await client.get("/turbine-tech-assist/search?q=pump&partial=1")

    assert "E100" not in await r.text()


async def test_search_shows_the_part_of_a_code_that_matched(client):
    headers = await signed_in(client)

    text = await (
        await client.get(
            "/turbine-tech-assist/search?q=seal&partial=1", headers=headers
        )
    ).text()

    assert (
        "<b>E100</b><span>Reset &lt;the&gt; pump Parts: <mark>Seal</mark> kit" in text
    )


async def test_admins_get_an_add_entry_button_when_no_code_matches(client):
    async def text(path, user=None):
        headers = await signed_in(client, user) if user else await signed_in(client)
        return await (await client.get(path, headers=headers)).text()

    owner_new = await text("/turbine-tech-assist/search?q=E999", 9999)
    owner_partial = await text("/turbine-tech-assist/search?q=E999&partial=1", 9999)
    owner_known = await text("/turbine-tech-assist/search?q=E100", 9999)
    user_new = await text("/turbine-tech-assist/search?q=E999")

    link = "href='/turbine-tech-assist/add'>Add Entry</a>"
    assert link in owner_new and link in owner_partial
    assert "Add Entry" not in owner_known
    assert "Add Entry" not in user_new
    assert "as a new code" not in owner_new
    assert "Let us know" not in owner_new


async def test_others_can_say_something_is_missing(client):
    headers = await signed_in(client)

    async def text(q):
        return await (
            await client.get(
                f"/turbine-tech-assist/search?q={q}&partial=1", headers=headers
            )
        ).text()

    found, nothing, code = await text("pump"), await text("zzzzqqq"), await text("E100")

    assert "Something missing? <a href=" in found and ">Let us know</a>" in found
    assert "Can't find it? <a href=" in nothing
    assert "Let us know" not in code
