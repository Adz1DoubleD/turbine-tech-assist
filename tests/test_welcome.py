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
