from datetime import datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from site_setup import APPROVED, form_token, signed_in
from turbine_tech_assist import account, asking, people
from turbine_tech_assist.actions import users as user_actions
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA

OWNER = 9999
OTHER = 3333
HOME = "/turbine-tech-assist/"


@pytest.fixture
def chat(monkeypatch, site, accounts):
    """Feedback kept in memory the way the database keeps it."""
    rows: list[dict] = []
    names = {APPROVED: ("Sam", "sam@example.test"), OTHER: ("Kim", "kim@example.test")}
    start = datetime(2026, 12, 11, 9, 0)

    async def counts():
        DATA.feedback_unread = len(
            {r["thread"] for r in rows if not r["from_owner"] and not r["read_at"]}
        )
        unseen: dict[int, set] = {}
        for r in rows:
            if r["from_owner"] and not r["read_at"]:
                unseen.setdefault(r["user_id"], set()).add(r["thread"])
        DATA.unseen_replies = {k: len(v) for k, v in unseen.items()}

    async def feedback_add(
        user_id, message, thread_id=None, from_owner=False, title=None
    ):
        number = len(rows) + 1
        thread = thread_id or number
        for r in rows:
            if r["thread"] == thread and r["from_owner"] != from_owner:
                r["read_at"] = r["read_at"] or start
        rows.append(
            {
                "id": number,
                "thread": thread,
                "title": title
                or next((r["title"] for r in rows if r["thread"] == thread), None),
                "user_id": user_id,
                "from_owner": int(from_owner),
                "message": message,
                "sent_at": start + timedelta(minutes=number),
                "read_at": None,
                "name": names[user_id][0],
                "email": names[user_id][1],
            }
        )
        await counts()
        return thread

    async def feedback_get(user_id=None, thread_id=None):
        return [
            dict(r)
            for r in rows
            if user_id in (None, r["user_id"]) and thread_id in (None, r["thread"])
        ]

    async def feedback_read(thread_id, by_owner, user_id=0):
        for r in rows:
            if (
                r["thread"] == thread_id
                and r["from_owner"] != by_owner
                and (by_owner or r["user_id"] == user_id)
            ):
                r["read_at"] = r["read_at"] or start
        await counts()

    for module in (user_actions, account, asking, people):
        for name, fake in (
            ("feedback_add", feedback_add),
            ("feedback_get", feedback_get),
            ("feedback_read", feedback_read),
        ):
            if hasattr(module, name):
                monkeypatch.setattr(module, name, fake)
    emails = AsyncMock()
    monkeypatch.setattr(user_actions, "push_to", emails)
    pushes = AsyncMock()
    monkeypatch.setattr(asking, "push_to", pushes)
    DATA.approved |= {OTHER}
    DATA.feedback_unread, DATA.unseen_replies = 0, {}
    return type(
        "Chat",
        (),
        {"rows": rows, "emails": emails, "add": feedback_add, "pushes": pushes},
    )


async def post(client, path, data, user_id=APPROVED):
    headers = await signed_in(client, user_id)
    token = await form_token(client, headers)
    return await client.post(
        f"{HOME}{path}", data={"csrf": token, **data}, headers=headers
    )


async def page(client, path, user_id=APPROVED):
    return await (
        await client.get(f"{HOME}{path}", headers=await signed_in(client, user_id))
    ).text()


async def test_a_conversation_goes_back_and_forth(client, chat):
    r = await post(
        client,
        "feedback",
        {"title": " Pitch manual ", "message": "  Manual is missing  "},
    )

    assert r.url.path == f"{HOME}feedback"
    assert "Thanks, we&#x27;ve got it." in await r.text()
    assert chat.emails.await_args.args == (
        None,
        [OWNER],
        "Feedback from Sam: Pitch manual\n\nManual is missing",
        "admin/feedback#t1",
    )

    admin = await page(client, "admin", OWNER)
    assert "<span class='badge' aria-label='1 waiting'>1</span>" in admin
    assert "<summary>New Feedback (1)</summary>" in admin
    assert f"<a href='{HOME}admin/feedback#t1'>Pitch manual</a>" in admin
    assert "admin/feedback'>Feedback (1)</a>" in admin

    owner_view = await page(client, "admin/feedback", OWNER)
    assert (
        "<div class='card thread' id='t1'><p><b>Pitch manual</b></p>"
        "<p class='muted'>Sam · sam@example.test" in owner_view
    )
    assert "<b>Sam</b> <span class='muted'>11 Dec 2026 09:01</span> · <b>New</b>" in (
        owner_view
    )

    r = await post(
        client, "admin/feedback", {"thread": "1", "message": "Added it"}, OWNER
    )
    assert "Reply sent. Sam will see it on their Profile page." in await r.text()
    assert DATA.feedback_unread == 0 and DATA.unseen_replies == {APPROVED: 1}
    assert chat.pushes.await_args.args == (
        "replies",
        [APPROVED],
        "Reply to your feedback: Pitch manual\nAdded it",
        "feedback#t1",
    )

    settings = await page(client, "profile")
    assert "<span class='badge' aria-label='1 new'>1</span>" in settings
    assert "<summary>Feedback Replies (1)</summary>" in settings
    assert f"<a href='{HOME}feedback#t1'>Pitch manual</a>" in settings
    mine = await page(client, "feedback")
    assert "<summary>Pitch manual · <span class='new'>New reply</span>" in mine
    assert "<b>You</b> <span class='muted'>11 Dec 2026 09:01</span><br>Manual" in mine
    assert (
        f"<div class='msg owner'><b>{SETTINGS.name}</b>" in mine
        and "· <b>New</b>" in mine
    )
    assert ">Mark as Read</button>" in mine

    r = await post(client, "feedback", {"thread": "1", "message": "Thanks!"})
    assert DATA.unseen_replies == {} and DATA.feedback_unread == 1
    assert [(m["thread"], m["from_owner"]) for m in chat.rows] == [
        (1, 0),
        (1, 1),
        (1, 0),
    ]
    owner_view = await page(client, "admin/feedback", OWNER)
    assert owner_view.count("<div class='msg") == 3


async def test_marking_read_on_each_side(client, chat):
    await chat.add(APPROVED, "One")
    await chat.add(APPROVED, "Two", 1, from_owner=True)
    await chat.add(APPROVED, "Three", 1)

    r = await post(
        client, "admin/feedback", {"thread": "1", "do": "read", "from": "admin"}, OWNER
    )
    assert r.url.path == f"{HOME}admin" and r.url.query_string == ""
    assert DATA.feedback_unread == 0

    await chat.add(APPROVED, "Four", 1, from_owner=True)
    r = await post(client, "feedback", {"thread": "1", "do": "read"})
    assert "Marked as read." in await r.text() and "class='badge'" not in await r.text()
    assert DATA.unseen_replies == {}

    await chat.add(APPROVED, "Five", 1, from_owner=True)
    r = await post(client, "profile", {"do": "seen", "group": "replies", "id": "0"})
    assert "cleared" not in await r.text()
    assert (
        DATA.unseen_replies == {} and "<summary>Feedback Replies" not in await r.text()
    )


async def test_new_feedback_needs_a_title(client, chat):
    r = await post(client, "feedback", {"title": " ", "message": "Hello"})

    assert "Give it a title" in await r.text() and chat.rows == []


async def test_people_cant_join_someone_elses_conversation(client, chat):
    await chat.add(APPROVED, "Mine")

    r = await post(client, "feedback", {"thread": "1", "message": "Hi"}, OTHER)
    other = await page(client, "feedback", OTHER)

    assert "That conversation wasn" in await r.text()
    assert len(chat.rows) == 1 and "Mine" not in other


async def test_finished_conversations_are_in_a_table_20_at_a_time(client, chat):
    for n in range(25):
        thread = await chat.add(APPROVED, f"Note {n}.")
        await chat.add(APPROVED, "Ok", thread, from_owner=True)
    url = "admin/feedback"

    first = await page(client, url, OWNER)
    more = await page(client, f"{url}?show=40", OWNER)
    opened = await page(client, f"{url}?open=49", OWNER)

    assert "No new feedback." in first and "Send Reply" not in first
    assert "<details class='card' id='read'><summary>Read (25)</summary>" in first
    assert first.count("<tr><td>") == 20 and "Note 24." in first
    assert f"<a href='{HOME}{url}?show=40#read'>Show 20 more</a>" in first
    assert more.count("<tr><td>") == 25 and "id='read' open>" in more
    assert f"<a href='{HOME}{url}?open=49#t49'>2 · Open</a>" in first
    assert "<div class='card thread' id='t49'>" in opened and "Read (24)" in opened
