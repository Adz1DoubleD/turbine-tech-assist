from web_setup import signed_in


async def test_search_finds_codes_parts_and_task_lists_together(client):
    headers = await signed_in(client)

    text = await (
        await client.get("/turbine-tech-assist/search?q=pump", headers=headers)
    ).text()

    assert "<h2>Fault codes</h2>" in text
    assert "href='/turbine-tech-assist/codes/5'><b>E100</b>" in text
    assert "Reset &lt;the&gt; <mark>pump</mark>" in text
    assert "<h2>Task Lists</h2>" in text
    assert "href='/turbine-tech-assist/task-lists?q=3'><b>3</b>" in text
    assert "<mark>Pump</mark> Retrofit" in text
    assert "<h2>Spare parts</h2>" not in text
    assert (
        "class='chip on' href='/turbine-tech-assist/search?q=pump&amp;only='>All"
        in text
    )
    assert "Fault codes · 1</a>" in text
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
    assert "<h2>Fault codes</h2>" not in text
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
