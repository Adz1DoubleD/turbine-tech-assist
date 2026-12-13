from datetime import datetime

from web_setup import signed_in

from turbine_tech_assist.web import browse, search, stats

OWNER = 9999


async def test_a_search_counts_once_the_box_has_settled(client):
    headers = await signed_in(client)

    typing = await client.get(
        "/turbine-tech-assist/search?q=pum&partial=1", headers=headers
    )
    settled = await client.get(
        "/turbine-tech-assist/search?log=1&q=%20Yaw%20%20MOTOR", headers=headers
    )
    nothing = await client.get(
        "/turbine-tech-assist/search?log=1&q=gizmo", headers=headers
    )
    page = await (
        await client.get("/turbine-tech-assist/search", headers=headers)
    ).text()

    assert typing.status == 200 and settled.status == 204 and nothing.status == 204
    assert [c.args for c in search.stat_add.await_args_list] == [
        ("search", "yaw motor", 1),
        ("search", "gizmo", 0),
    ]
    assert "search?log=1&q=" in page and "1500)}log();" in page


async def test_codes_parts_and_library_pages_are_counted(client):
    headers = await signed_in(client)

    await client.get("/turbine-tech-assist/codes?q=E100", headers=headers)
    await client.get("/turbine-tech-assist/parts?q=nothing", headers=headers)
    await client.get("/turbine-tech-assist/library/gearbox/oil-change", headers=headers)

    assert [c.args for c in browse.stat_add.await_args_list] == [
        ("search", "e100", 1),
        ("code", "5"),
        ("search", "nothing", 0),
        ("library", "2"),
    ]


async def test_admins_see_the_stats(client, monkeypatch):
    when = datetime(2026, 12, 11, 8, 0)

    async def stats_get(kind, found=None, limit=15):
        return {
            ("search", False): [
                {"name": "pitch manual", "hits": 4, "found": 0, "last_at": when}
            ],
            ("search", True): [{"name": "yaw", "hits": 9, "found": 6, "last_at": when}],
            ("code", None): [
                {"name": "99", "hits": 8, "found": 0, "last_at": when},
                {"name": "5", "hits": 3, "found": 0, "last_at": when},
            ],
            ("library", None): [],
        }[kind, found]

    monkeypatch.setattr(stats, "stats_get", stats_get)

    owner = await client.get(
        "/turbine-tech-assist/admin/stats", headers=await signed_in(client, OWNER)
    )
    user = await client.get(
        "/turbine-tech-assist/admin/stats", headers=await signed_in(client)
    )
    text = await owner.text()

    assert owner.status == 200 and user.status == 403
    assert (
        "<td><a href='/turbine-tech-assist/search?q=pitch%20manual'>pitch manual</a>"
        "</td><td>4</td><td>11 Dec</td>"
    ) in text
    assert "search?q=yaw'>yaw</a></td><td>9</td><td>6</td>" in text
    assert "codes/E100'>E100</a></td><td>3</td>" in text and "codes/99" not in text
    assert (
        "<h2>Most opened library pages</h2><div class='card muted'>Nothing yet." in text
    )
