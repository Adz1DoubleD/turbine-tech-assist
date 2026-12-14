from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from turbine_tech_assist.actions import users


@pytest.fixture
def sent(monkeypatch):
    for name in ("user_approve", "request_remove", "notes_add"):
        monkeypatch.setattr(users, name, AsyncMock())
    emails = AsyncMock(return_value=True)
    monkeypatch.setattr(users, "email_alert", emails)
    return emails


@pytest.mark.asyncio
async def test_confirming_an_email_lets_someone_in_without_a_welcome_email(sent):
    await users.grant_access(7)

    sent.assert_not_awaited()
    assert 7 in users.DATA.approved


@pytest.mark.asyncio
async def test_the_owner_letting_someone_in_emails_them(sent):
    users.DATA.requests["access"][7] = "Jo"

    await users.decide_request("access", True, 7)

    assert sent.await_args.args[0].startswith("You're in!")
    assert sent.await_args.kwargs == {"user_id": 7}


@pytest.mark.asyncio
async def test_the_owner_hears_about_each_new_person_once(monkeypatch):
    first = {7: True, 8: False, 1: True}
    notes, pushed = [], []

    async def user_add(user_id, name=None):
        return first[user_id]

    async def notes_add(kind, text, path="", user_id=None):
        notes.append((kind, text, path, user_id))
        return len(notes)

    async def push_note(note_id):
        pushed.append(note_id)

    monkeypatch.setattr(users, "user_add", user_add)
    monkeypatch.setattr(users, "notes_add", notes_add)
    monkeypatch.setattr(users, "push_note", push_note)
    monkeypatch.setattr(users.SETTINGS, "owner_id", "1")

    for user_id in (7, 8, 1):
        await users.register(
            SimpleNamespace(id=user_id, username=None, full_name="Jo Bloggs")
        )

    assert notes == [("joined", "Jo Bloggs joined", "users/7", 1)]
    assert pushed == [1]
