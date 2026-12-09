from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from turbine_tech_assist.actions import deletes
from turbine_tech_assist.actions import task_lists as task_list_actions
from turbine_tech_assist.blocks import handle_block, task_lists
from turbine_tech_assist.helpers import find_task_lists
from turbine_tech_assist.settings import SETTINGS

OWNER = 1
ADMIN = 5


@pytest.fixture
def db(monkeypatch):
    m = SimpleNamespace(adds=[], deleted=[], notes=[], requests=[])

    async def task_list_add(number, name):
        m.adds.append((number, name))
        return True

    async def delete_entry(table, column, value):
        m.deleted.append((table, column, value))
        return True

    async def notify(*args, **kwargs):
        m.notes.append(args)

    async def request_delete(bot_data, user, kind, target, label):
        m.requests.append((kind, target, label, user.id))
        return "🗑 Sent to the owner to approve. It stays until they do."

    monkeypatch.setattr(SETTINGS, "owner_id", str(OWNER))
    monkeypatch.setattr(task_list_actions, "task_list_add", task_list_add)
    monkeypatch.setattr(task_list_actions, "delete_entry", delete_entry)
    monkeypatch.setattr(
        task_list_actions, "send_notification_turbine_tech_assist", notify
    )
    monkeypatch.setattr(task_list_actions, "request_delete", request_delete)
    return m


def make(user_id=OWNER, admin=True):
    context = SimpleNamespace(
        bot=SimpleNamespace(edit_message_text=AsyncMock()),
        user_data={"is_admin": admin, "last_msg_id": 9},
        bot_data={"is_turbine_tech_assist": True},
    )
    user = SimpleNamespace(id=user_id, username="sam", full_name="Sam")
    return user, context


async def press(data, user, context):
    query = SimpleNamespace(
        data=data,
        from_user=user,
        message=SimpleNamespace(message_id=9),
        edit_message_text=AsyncMock(),
    )
    update = SimpleNamespace(
        callback_query=query, effective_user=user, effective_chat=SimpleNamespace(id=1)
    )
    handler = {
        "turbine:task_list_menu": task_lists.button_menu,
        "turbine:task_list_search": task_lists.button_search,
        "turbine:task_list_all": task_lists.button_all,
        "turbine:task_list_add": task_lists.button_add,
        "turbine:task_list_add_yes": task_lists.button_add_yes,
        "turbine:task_list_del": task_lists.button_delete,
    }.get(data, task_lists.button_delete_yes)
    await handler(update, context)
    args = query.edit_message_text.await_args
    return args.args[0], args.kwargs["reply_markup"]


async def type_text(text, user, context):
    update = SimpleNamespace(
        callback_query=None, effective_user=user, effective_chat=SimpleNamespace(id=1)
    )
    handler = {
        "turbine:task_list_search": task_lists.handle_search,
        "turbine:task_list_add": task_lists.handle_add,
        "turbine:task_list_delete": task_lists.handle_delete,
    }[context.user_data["state"]]
    await handler(update, context, text)
    sent = context.bot.edit_message_text.await_args.kwargs
    assert sent["message_id"] == 9
    return sent["text"], sent["reply_markup"]


def callbacks(markup):
    return [b.callback_data for row in markup.inline_keyboard for b in row]


@pytest.mark.parametrize(
    "text,found",
    [
        ("3", [3]),
        ("99", []),
        ("pump", [3, 7]),
        ("SEALS", [7]),
        ("pump seals", [7, 3]),
        ("pmup seels", [7, 3]),
        ("gear box oil", [12]),
        ("oil chnage", [12]),
        ("turbine", []),
        ("", []),
    ],
)
def test_find_tasks_gives_the_closest_first(text, found):
    assert find_task_lists(text) == found


@pytest.mark.asyncio
async def test_search_lists_matching_tasks_best_first(db):
    user, context = make()
    shown, markup = await press("turbine:task_list_search", user, context)
    assert shown == "🔍 *Search Task Lists*\n\nEnter a task list number or name:"
    assert callbacks(markup) == ["turbine:task_list_menu"]

    text, markup = await type_text("pump", user, context)

    assert text == "🧰 *Task Lists:* pump\n\n`3` Pump Retrofit\n`7` Pump Seals"
    assert callbacks(markup) == ["turbine:task_list_search", "turbine:task_list_menu"]
    assert context.user_data["state"] is None


@pytest.mark.asyncio
async def test_no_match_says_so(db):
    user, context = make()
    await press("turbine:task_list_search", user, context)

    text, _ = await type_text("turbine", user, context)

    assert "No Task Lists Found" in text


@pytest.mark.asyncio
@pytest.mark.parametrize("admin", [True, False])
async def test_the_task_lists_menu_has_search_all_and_for_admins_add_and_delete(
    db, admin
):
    user, context = make(admin=admin)
    context.user_data["state"] = "turbine:task_list_search"

    text, markup = await press("turbine:task_list_menu", user, context)

    assert text == "🧰 *Task Lists*\n\nSelect an option:"
    assert callbacks(markup) == (
        ["turbine:task_list_search", "turbine:task_list_all"]
        + (["turbine:task_list_add", "turbine:task_list_del"] if admin else [])
        + ["turbine:home"]
    )
    assert context.user_data["state"] is None


@pytest.mark.asyncio
async def test_all_task_lists_shows_the_whole_list(db):
    user, context = make()

    text, markup = await press("turbine:task_list_all", user, context)

    assert text == (
        "📋 *All Task Lists*\n\n`3` Pump Retrofit\n`7` Pump Seals\n`12` Gearbox Oil Change"
    )
    assert callbacks(markup) == ["turbine:task_list_menu"]


@pytest.mark.asyncio
async def test_adding_a_task_asks_are_you_sure_first(db):
    user, context = make(ADMIN)
    await press("turbine:task_list_add", user, context)

    text, markup = await type_text("81 - Lifting  Gear", user, context)

    assert text == "⚠️ *Are you sure?*\n\nAdd `81` Lifting Gear"
    assert callbacks(markup) == ["turbine:task_list_menu", "turbine:task_list_add_yes"]
    assert db.adds == []

    text, markup = await press("turbine:task_list_add_yes", user, context)

    assert text.startswith("✅ Task list added: 81 Lifting Gear\n\n🧰 *Task Lists*")
    assert "turbine:task_list_search" in callbacks(markup)
    assert db.adds == [(81, "Lifting Gear")]
    assert SETTINGS.content.TASK_LISTS[81] == "Lifting Gear"
    assert list(SETTINGS.content.TASK_LISTS)[-1] == 81
    assert db.notes[0][1:] == ("task_list_added", "81", "Lifting Gear")


@pytest.mark.asyncio
async def test_a_number_taken_while_asking_is_not_overwritten(db):
    user, context = make()
    await press("turbine:task_list_add", user, context)
    await type_text("81 Lifting Gear", user, context)
    SETTINGS.content.TASK_LISTS[81] = "Something Else"

    text, _ = await press("turbine:task_list_add_yes", user, context)

    assert "81 is already used: Something Else" in text
    assert db.adds == []
    assert SETTINGS.content.TASK_LISTS[81] == "Something Else"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "typed,problem",
    [
        ("7 Lifting Gear", "7 is already used: Pump Seals"),
        ("Lifting Gear", "must be a number"),
        ("81", "can't be blank"),
        ("0 Lifting Gear", "must be a number"),
    ],
)
async def test_a_task_that_cant_be_added_says_why_and_asks_again(db, typed, problem):
    user, context = make()
    await press("turbine:task_list_add", user, context)

    text, _ = await type_text(typed, user, context)

    assert problem in text.replace("\\", "")
    assert context.user_data["state"] == "turbine:task_list_add"
    assert "task_list_draft" not in context.user_data
    assert SETTINGS.content.TASK_LISTS[7] == "Pump Seals"


@pytest.mark.asyncio
async def test_the_owner_deletes_a_task_after_are_you_sure(db):
    user, context = make()
    await press("turbine:task_list_del", user, context)

    text, markup = await type_text("7", user, context)

    assert text == "⚠️ *Are you sure?*\n\nDelete `7` Pump Seals"
    assert callbacks(markup) == [
        "turbine:task_list_menu",
        "turbine:task_list_del_yes:7",
    ]
    assert db.deleted == []

    text, _ = await press("turbine:task_list_del_yes:7", user, context)

    assert text.startswith("✅ Task list 7 removed.\n\n🧰 *Task Lists*")
    assert db.deleted == [("task_lists", "number", 7)]
    assert 7 not in SETTINGS.content.TASK_LISTS
    assert db.notes[0][1:] == ("task_list_deleted", "7", "Pump Seals")


@pytest.mark.asyncio
async def test_an_admin_asks_the_owner_to_delete_a_task(db):
    user, context = make(ADMIN)
    await press("turbine:task_list_del", user, context)

    text, markup = await type_text("7", user, context)
    assert text.endswith("The owner has to approve it before it's removed.")
    assert markup.inline_keyboard[0][1].text == "✅ Yes, Ask the Owner"

    text, _ = await press("turbine:task_list_del_yes:7", user, context)

    assert "Sent to the owner" in text
    assert db.requests == [("task_list", 7, "7 Pump Seals", ADMIN)]
    assert 7 in SETTINGS.content.TASK_LISTS


@pytest.mark.asyncio
async def test_deleting_an_unknown_number_asks_again(db):
    user, context = make()
    await press("turbine:task_list_del", user, context)

    text, _ = await type_text("62", user, context)

    assert "There's no task list `62`" in text
    assert context.user_data["state"] == "turbine:task_list_delete"


@pytest.mark.asyncio
async def test_the_owner_approves_an_admins_task_delete(db, monkeypatch):
    monkeypatch.setattr(deletes, "delete_entry", AsyncMock(return_value=True))
    monkeypatch.setattr(deletes, "delete_request_remove", AsyncMock())
    monkeypatch.setattr(deletes, "tell_user", AsyncMock())
    monkeypatch.setattr(deletes, "send_notification_turbine_tech_assist", AsyncMock())
    bot_data = {
        "pending_delete_requests": {
            4: {
                "id": 4,
                "kind": "task_list",
                "target": "7",
                "label": "7 Pump Seals",
                "user_id": ADMIN,
                "name": "Ann",
            }
        }
    }

    said = await deletes.decide_delete(bot_data, 4, approve=True)

    assert said == "✅ Deleted the task list: 7 Pump Seals"
    assert 7 not in SETTINGS.content.TASK_LISTS
    deletes.delete_entry.assert_awaited_once_with("task_lists", "number", 7)


@pytest.mark.asyncio
async def test_the_main_menu_has_task_lists_only_when_there_are_some(monkeypatch):
    async def labels():
        context = SimpleNamespace(bot_data={"codes": {}}, user_data={"is_admin": False})
        menu = (await handle_block(context))["reply_markup"]
        return [b.text for row in menu.inline_keyboard for b in row]

    assert "🧰 View Task Lists" in await labels()
    assert not any("Search" in label and "Task" in label for label in await labels())
    monkeypatch.setattr(SETTINGS.content, "TASK_LISTS", {})
    assert not any("Task Lists" in label for label in await labels())
