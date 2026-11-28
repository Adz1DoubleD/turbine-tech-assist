from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import turbine_tech_assist
from turbine_tech_assist.actions import users as user_actions


def bots(monkeypatch, is_turbine_tech_assist):
    own = SimpleNamespace(send_message=AsyncMock())
    host = SimpleNamespace(send_message=AsyncMock())
    monkeypatch.setattr(turbine_tech_assist, "application", SimpleNamespace(bot=own))
    context = SimpleNamespace(
        bot=own if is_turbine_tech_assist else host,
        bot_data={"is_turbine_tech_assist": is_turbine_tech_assist},
    )
    return context, own, host


@pytest.mark.asyncio
@pytest.mark.parametrize("is_turbine_tech_assist", [True, False])
async def test_user_is_told_through_the_turbine_tech_assist_bot(
    monkeypatch, is_turbine_tech_assist
):
    context, own, host = bots(monkeypatch, is_turbine_tech_assist)

    await user_actions.tell_user(7, "✅ Access approved")

    assert own.send_message.await_args.args[:2] == (7, "✅ Access approved")
    host.send_message.assert_not_awaited()
