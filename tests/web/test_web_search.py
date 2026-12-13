from web_setup import signed_in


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


async def test_admins_can_add_a_searched_code_that_is_not_there_yet(client):
    async def text(path, user=None):
        headers = await signed_in(client, user) if user else await signed_in(client)
        return await (await client.get(path, headers=headers)).text()

    owner_new = await text("/turbine-tech-assist/search?q=E999", 9999)
    owner_partial = await text("/turbine-tech-assist/search?q=E999&partial=1", 9999)
    owner_known = await text("/turbine-tech-assist/search?q=E100", 9999)
    user_new = await text("/turbine-tech-assist/search?q=E999")

    link = "href='/turbine-tech-assist/codes/new?code=E999'>Add E999 as a new code</a>"
    assert link in owner_new and link in owner_partial
    assert "as a new code" not in owner_known
    assert "as a new code" not in user_new
