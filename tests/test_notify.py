from types import SimpleNamespace

import pytest

import turbine_tech_assist.notify as notify

ANN = SimpleNamespace(id=5, username="ann", full_name="Ann")


@pytest.fixture
def emails(monkeypatch):
    sent = []

    async def email_alert(text, **kwargs):
        sent.append((text, kwargs))
        return 1

    monkeypatch.setattr(notify, "email_alert", email_alert)
    return sent


@pytest.mark.asyncio
async def test_a_change_is_emailed_with_its_kind_and_the_owners_undo(emails):
    await notify.send_notification_turbine_tech_assist(
        ANN,
        "code_edited",
        "E100",
        "Reset the pump",
        undo="turbine:undo:code:7:0",
        was="Old advice",
    )

    ((text, kwargs),) = emails
    assert text.startswith("Fault code edited: E100\n")
    assert "Advice:\nReset the pump" in text and "By: Ann" in text
    assert text.endswith("Was:\nOld advice")
    assert kwargs == {
        "path": "codes?q=E100",
        "owner_only": False,
        "skip": 5,
        "undo": "code:7:0",
        "verb": "edited",
    }


@pytest.mark.asyncio
async def test_new_users_go_to_the_owner_only(emails):
    await notify.send_notification_turbine_tech_assist(ANN)

    assert emails[0][1]["owner_only"] is True
    assert emails[0][0] == "New user: Ann"
    assert emails[0][1]["path"] == "admin"


@pytest.mark.asyncio
async def test_losing_access_is_emailed_to_that_person(emails):
    await notify.send_notification_turbine_tech_assist(
        action="access_revoked", target_id=1000000000000003
    )

    assert emails == [
        (emails[0][0], {"user_id": 1000000000000003}),
    ]
    assert "access has been removed" in emails[0][0]


@pytest.mark.asyncio
async def test_unknown_alerts_are_refused(emails):
    with pytest.raises(ValueError):
        await notify.send_notification_turbine_tech_assist(ANN, "broadcast")
