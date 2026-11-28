from types import SimpleNamespace

import pytest

import turbine_tech_assist.blocks as blocks
from turbine_tech_assist.settings import SETTINGS


def button_labels(markup):
    return [b.text for row in markup.inline_keyboard for b in row]


SAMPLE_CONTENT = {
    "turbine:ioboard": {"type": "folder", "title": "IO Boards"},
    "turbine:torque": {
        "type": "folder",
        "title": "Torque",
        "items": ["turbine:torque:hub"],
        "parent": None,
    },
    "turbine:torque:hub": {
        "type": "text",
        "title": "Hub",
        "content": "hub text",
        "file": None,
        "parent": "turbine:torque",
    },
}


@pytest.mark.asyncio
@pytest.mark.parametrize("is_turbine_tech_assist,shown", [(True, True), (False, False)])
async def test_main_menu_user_buttons_only_in_the_turbine_tech_assist_bot(
    is_turbine_tech_assist, shown
):
    context = SimpleNamespace(
        bot_data={"is_turbine_tech_assist": is_turbine_tech_assist, "codes": {}},
        user_data={"is_admin": False},
    )

    block = await blocks.handle_block(context)
    labels = button_labels(block["reply_markup"])

    assert ("👤 Settings" in labels) is shown
    assert not any("Suggest" in label for label in labels)
    assert "💬 Send Feedback" not in labels


@pytest.mark.asyncio
async def test_main_menu_hides_folder_items(monkeypatch):
    monkeypatch.setattr(
        blocks, "get_turbine_tech_assist_content", lambda: SAMPLE_CONTENT
    )
    context = SimpleNamespace(bot_data={"codes": {}, "parts": []}, user_data={})

    labels = button_labels((await blocks.handle_block(context))["reply_markup"])

    assert "Torque" in labels
    assert "Hub" not in labels


@pytest.mark.asyncio
async def test_main_menu_shows_part_count():
    context = SimpleNamespace(
        bot_data={"codes": {}, "parts": [{}, {}, {}]}, user_data={}
    )

    labels = button_labels((await blocks.handle_block(context))["reply_markup"])

    assert "🔍 Search 3 Spare Parts" in labels


@pytest.mark.asyncio
@pytest.mark.parametrize("have", [True, False])
async def test_io_boards_and_wtg_info_only_show_when_there_are_some(monkeypatch, have):
    from turbine_tech_assist.settings import SETTINGS

    monkeypatch.setattr(
        SETTINGS,
        "content",
        SimpleNamespace(
            MODULES_MAP={},
            WTG_MAP={"WTA01": {"serial": 1, "ip": "192.0.2.1"}} if have else {},
            IO_BOARDS={"io1": {"name": "IO Board 1", "can": ""}} if have else {},
        ),
    )
    context = SimpleNamespace(bot_data={"codes": {}}, user_data={"is_admin": False})

    block = await blocks.handle_block(context)
    labels = button_labels(block["reply_markup"])

    assert ("🔌 View IO Boards" in labels) is have
    assert ("🔍 Search 1 WTG Serials" in labels) is have
    assert "IO Boards" not in labels


def rows(markup):
    return [[b.text for b in row] for row in markup.inline_keyboard]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "own,admin,bottom",
    [
        (True, False, [["💬 Feedback", "👤 Settings"], ["❌ Close"]]),
        (
            True,
            True,
            [["💬 Feedback", "👤 Settings"], ["⚙️ Admin Panel"], ["❌ Close"]],
        ),
        (False, True, [["⚙️ Admin Panel"], ["❌ Close"]]),
    ],
    ids=["user", "admin", "host-bot"],
)
async def test_home_menu_layout(monkeypatch, own, admin, bottom):
    from turbine_tech_assist.settings import SETTINGS

    monkeypatch.setattr(blocks.weather, "is_enabled", lambda: False)
    monkeypatch.setattr(
        SETTINGS,
        "content",
        SimpleNamespace(
            MODULES_MAP={},
            WTG_MAP={"WTA01": {}, "WTA02": {}},
            IO_BOARDS={"io1": {"name": "IO Board 1", "can": ""}},
        ),
    )
    monkeypatch.setattr(
        SETTINGS,
        "content_items",
        {
            "nodes": [
                {
                    "id": i,
                    "parent_id": None,
                    "type": "page",
                    "title": title,
                    "body": "x",
                    "sort_order": i,
                }
                for i, title in enumerate(["Alpha", "Bravo", "Charlie"], 1)
            ],
            "attachments": [],
        },
    )
    context = SimpleNamespace(
        bot_data={"is_turbine_tech_assist": own, "codes": {"E1": {}}, "parts": [{}]},
        user_data={"is_admin": admin},
    )

    layout = rows((await blocks.handle_block(context))["reply_markup"])

    assert layout[:6] == [
        ["🔍 Search 1 Fault Codes"],
        ["🔍 Search 1 Spare Parts"],
        ["🔍 Search 2 WTG Serials"],
        ["🔌 View IO Boards"],
        ["Alpha", "Bravo"],
        ["Charlie"],
    ]
    assert layout[6:] == bottom


@pytest.mark.asyncio
@pytest.mark.parametrize("own_bot", [True, False], ids=["own-bot", "host-bot"])
async def test_the_website_button_logs_people_in_from_the_own_bot(monkeypatch, own_bot):
    monkeypatch.setattr(SETTINGS, "website_url", "https://example.com/tta/")
    context = SimpleNamespace(
        bot_data={"is_turbine_tech_assist": own_bot}, user_data={"is_admin": False}
    )

    markup = (await blocks.handle_block(context))["reply_markup"]

    button = next(
        b for row in markup.inline_keyboard for b in row if b.text == "🌐 Open Website"
    )
    if own_bot:
        assert button.login_url.url == "https://example.com/tta/login"
    else:
        assert button.url == "https://example.com/tta"


@pytest.mark.asyncio
async def test_no_website_button_without_a_website(monkeypatch):
    monkeypatch.setattr(SETTINGS, "website_url", None)
    context = SimpleNamespace(
        bot_data={"is_turbine_tech_assist": True}, user_data={"is_admin": False}
    )

    markup = (await blocks.handle_block(context))["reply_markup"]

    assert "🌐 Open Website" not in [b.text for r in markup.inline_keyboard for b in r]
