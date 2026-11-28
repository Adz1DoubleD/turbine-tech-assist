from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from telegram.error import BadRequest

import turbine_tech_assist
from turbine_tech_assist.blocks import (
    admin,
    codes,
    io_boards,
    parts,
    user,
    wtg,
)
from turbine_tech_assist.blocks.admin import broadcast as admin_broadcast
from turbine_tech_assist.blocks.admin import changes as admin_changes
from turbine_tech_assist.blocks.admin import codes as admin_codes
from turbine_tech_assist.blocks.admin import parts as admin_parts
from turbine_tech_assist.blocks.admin import users as admin_users


@pytest.fixture(autouse=True)
def no_content(monkeypatch):
    monkeypatch.setattr(
        turbine_tech_assist.buttons, "get_turbine_tech_assist_content", lambda: {}
    )


def make_update(data, user_id=123):
    edits = []

    async def edit_message_text(text, **kwargs):
        edits.append({"text": text, **kwargs})

    query = SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=user_id),
        edit_message_text=edit_message_text,
        answer=AsyncMock(),
    )
    return SimpleNamespace(callback_query=query), edits


def make_text_update(text):
    async def delete():
        pass

    return SimpleNamespace(
        message=SimpleNamespace(text=text, delete=delete),
        effective_chat=SimpleNamespace(id=1),
    )


def make_context(is_admin, user_data=None):
    return SimpleNamespace(
        user_data={"is_admin": is_admin, **(user_data or {})},
        bot_data={"is_turbine_tech_assist": True},
    )


def record(monkeypatch, module, name):
    called = []

    async def fake(*args, **kwargs):
        called.append(args)

    monkeypatch.setattr(module, name, fake)
    return called


def callbacks(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


SAMPLE_CONTENT = {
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
async def test_folder_lists_items_and_backs_to_main(monkeypatch):
    monkeypatch.setattr(
        turbine_tech_assist.buttons,
        "get_turbine_tech_assist_content",
        lambda: SAMPLE_CONTENT,
    )
    update, edits = make_update("turbine:torque")
    update.callback_query.message = SimpleNamespace(text="screen")

    await turbine_tech_assist.handle_button(
        update, SimpleNamespace(bot_data={}, user_data={})
    )

    assert "*Torque*" in edits[0]["text"]
    assert callbacks(edits[0]["reply_markup"]) == [
        "turbine:torque:hub",
        "turbine:home",
    ]


@pytest.mark.asyncio
async def test_folder_item_backs_to_parent(monkeypatch):
    monkeypatch.setattr(
        turbine_tech_assist.buttons,
        "get_turbine_tech_assist_content",
        lambda: SAMPLE_CONTENT,
    )
    update, edits = make_update("turbine:torque:hub")

    await turbine_tech_assist.handle_button(
        update, SimpleNamespace(bot_data={}, user_data={})
    )

    assert "hub text" in edits[0]["text"]
    assert callbacks(edits[0]["reply_markup"]) == ["turbine:torque"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data,module,name",
    [
        ("turbine:user_panel", user, "button_panel"),
        ("turbine:notifications:toggle", user, "button_panel"),
        ("turbine:notifications:alert", user, "button_alert_toggle"),
        ("turbine:admin:request", user, "button_request_admin"),
        ("turbine:admin:approve:9", admin_users, "button_admin_approve"),
        ("turbine:admin:deny:9", admin_users, "button_admin_deny"),
        ("turbine:access_request", user, "button_request_access"),
        ("turbine:access:approve:9", admin_users, "button_access_approve"),
        ("turbine:access:deny:9", admin_users, "button_access_deny"),
        ("turbine:parts_search", parts, "button_search"),
        ("turbine:wtg_search", wtg, "button_search"),
        ("turbine:code_search", codes, "button_search"),
        ("turbine:code_search:5", codes, "button_page"),
        ("turbine:ioboard:io1", io_boards, "button_board"),
    ],
)
async def test_buttons_for_everyone(monkeypatch, data, module, name):
    called = record(monkeypatch, module, name)
    update, _ = make_update(data)

    await turbine_tech_assist.handle_button(update, make_context(is_admin=False))

    assert len(called) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "data,module,name",
    [
        ("turbine:admin_panel", admin, "handle_block"),
        ("turbine:part_add", admin_parts, "button_part_add"),
        ("turbine:part_edit:7", admin_parts, "button_part_edit"),
        (
            "turbine:part_edit_field:description:7",
            admin_parts,
            "button_part_edit_field",
        ),
        (
            "turbine:part_confirm_del:7",
            admin_parts,
            "button_part_delete_confirm",
        ),
        ("turbine:part_delete:7", admin_parts, "button_part_delete"),
        ("turbine:code_add", admin_codes, "button_code_add"),
        ("turbine:code_edit:E1", admin_codes, "button_code_edit"),
        (
            "turbine:code_edit_field:advice",
            admin_codes,
            "button_code_edit_field",
        ),
        ("turbine:code_edit_save", admin_codes, "button_code_edit_save"),
        (
            "turbine:code_confirm_del:E1",
            admin_codes,
            "button_code_delete_confirm",
        ),
        ("turbine:code_delete:E1", admin_codes, "button_code_delete"),
        ("turbine:user_list", admin_users, "button_users_list"),
        ("turbine:user_list:login:2", admin_users, "button_users_list"),
        ("turbine:user:7", admin_users, "button_user_card"),
        (
            "turbine:user_act:admin_add:7",
            admin_users,
            "button_user_action",
        ),
        ("turbine:user_do:admin_add:7", admin_users, "button_user_do"),
        ("turbine:pending", admin_changes, "button_pending"),
        ("turbine:pending:2", admin_changes, "button_pending"),
        ("turbine:user_search", admin_users, "button_user_search"),
        ("turbine:broadcast", admin_broadcast, "button_broadcast"),
        ("turbine:export_panel", admin, "button_export_panel"),
        ("turbine:export:codes", admin, "button_export"),
    ],
)
@pytest.mark.parametrize("is_admin", [True, False])
async def test_admin_buttons_only_for_admins(monkeypatch, data, module, name, is_admin):
    called = record(monkeypatch, module, name)
    update, _ = make_update(data)

    await turbine_tech_assist.handle_button(update, make_context(is_admin))

    assert len(called) == (1 if is_admin else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "state,module,name,admin_only",
    [
        ("turbine:code_search", codes, "handle_search", False),
        ("turbine:parts_search", parts, "handle_search", False),
        ("turbine:wtg_search", wtg, "handle_search", False),
        ("turbine:broadcast", admin_broadcast, "handle_broadcast", False),
        ("turbine:code_add:code", admin_codes, "handle_code_add", True),
        ("turbine:part_add:part_no", admin_parts, "handle_part_add", True),
        ("turbine:user_search", admin_users, "handle_user_search", True),
        (
            "turbine:part_await_edit:description:7",
            admin_parts,
            "handle_part_edit",
            True,
        ),
    ],
)
@pytest.mark.parametrize("is_admin", [True, False])
async def test_text_routing(monkeypatch, state, module, name, admin_only, is_admin):
    called = record(monkeypatch, module, name)
    update = make_text_update(" New text ")

    await turbine_tech_assist.handle_text_input(
        update, make_context(is_admin, {"state": state})
    )

    if is_admin or not admin_only:
        assert len(called) == 1
        assert called[0][2] == "New text"
    else:
        assert called == []


@pytest.mark.asyncio
async def test_code_edit_text_updates_buffer(monkeypatch):
    called = record(monkeypatch, admin_codes, "handle_code_edit")
    context = make_context(
        True,
        {
            "state": "turbine:code_await_edit:advice",
            "code_edit_buffer": {"code": "E1", "advice": "old"},
            "last_msg_id": 55,
        },
    )

    await turbine_tech_assist.handle_text_input(make_text_update("new advice"), context)

    assert context.user_data["code_edit_buffer"]["advice"] == "new advice"
    assert context.user_data["state"] is None
    assert called == [(context, 1, 55)]


def page(body):
    return {
        "turbine:viewer": {
            "type": "text",
            "title": "Viewer",
            "content": body,
            "file": None,
            "parent": None,
        }
    }


@pytest.mark.asyncio
async def test_links_on_a_page_become_buttons(monkeypatch):
    monkeypatch.setattr(
        turbine_tech_assist.buttons,
        "get_turbine_tech_assist_content",
        lambda: page(
            "Two viewers:\n"
            "[WTG viewer](https://example.com/wtg)\n"
            "See [the manual](https://example.com/manual) first."
        ),
    )
    update, edits = make_update("turbine:viewer")

    await turbine_tech_assist.handle_button(
        update, SimpleNamespace(bot_data={}, user_data={})
    )

    assert edits[0]["text"] == "*Viewer*\n\nTwo viewers:\nSee the manual first."
    rows = edits[0]["reply_markup"].inline_keyboard
    assert [(r[0].text, r[0].url) for r in rows[:2]] == [
        ("🔗 WTG viewer", "https://example.com/wtg"),
        ("🔗 the manual", "https://example.com/manual"),
    ]
    assert rows[2][0].callback_data == "turbine:home"


@pytest.mark.asyncio
async def test_links_with_a_login_stay_in_the_text(monkeypatch):
    monkeypatch.setattr(
        turbine_tech_assist.buttons,
        "get_turbine_tech_assist_content",
        lambda: page("[WTG viewer](https://user:pass@example.com/wtg/)"),
    )
    update, edits = make_update("turbine:viewer")

    await turbine_tech_assist.handle_button(
        update, SimpleNamespace(bot_data={}, user_data={})
    )

    assert edits[0]["text"] == (
        "*Viewer*\n\nWTG viewer: https://user:pass@example.com/wtg/"
    )
    assert callbacks(edits[0]["reply_markup"]) == ["turbine:home"]


@pytest.mark.asyncio
async def test_a_button_telegram_refuses_falls_back_to_text(monkeypatch):
    monkeypatch.setattr(
        turbine_tech_assist.buttons,
        "get_turbine_tech_assist_content",
        lambda: page("[Odd link](https://example.com/odd)"),
    )
    update, edits = make_update("turbine:viewer")
    sent = update.callback_query.edit_message_text

    async def edit(text, **kwargs):
        if len(kwargs["reply_markup"].inline_keyboard) > 1:
            raise BadRequest("Button_url_invalid")
        await sent(text, **kwargs)

    update.callback_query.edit_message_text = edit

    await turbine_tech_assist.handle_button(
        update, SimpleNamespace(bot_data={}, user_data={})
    )

    assert edits[0]["text"] == "*Viewer*\n\nOdd link: https://example.com/odd"
    assert callbacks(edits[0]["reply_markup"]) == ["turbine:home"]
