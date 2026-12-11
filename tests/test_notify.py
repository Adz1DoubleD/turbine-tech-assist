from types import SimpleNamespace

import pytest

import turbine_tech_assist.notify as notify
from turbine_tech_assist.store import DATA

ANN = SimpleNamespace(id=5, username="ann", full_name="Ann")


@pytest.fixture
def notes(monkeypatch):
    added = []

    async def notes_add(kind, text, path="", undo_ref=None, user_id=None, by_id=None):
        added.append((kind, text, path, undo_ref, user_id, by_id))

    monkeypatch.setattr(notify, "notes_add", notes_add)
    return added


@pytest.mark.asyncio
async def test_a_change_is_one_notification_with_who_and_the_owners_undo(notes):
    await notify.send_notification_turbine_tech_assist(
        ANN,
        "code_edited",
        "E100",
        "Reset the pump",
        undo="turbine:undo:code:7:0",
        was="Old advice",
    )

    ((kind, text, path, undo_ref, user_id, by_id),) = notes
    assert text.startswith("Fault code edited: E100\n")
    assert "Advice:\nReset the pump" in text and "By: Ann" in text
    assert text.endswith("Was:\nOld advice")
    assert (kind, path, undo_ref, user_id, by_id) == (
        "edited",
        "codes?q=E100",
        "code:7:0",
        None,
        5,
    )


@pytest.mark.asyncio
async def test_whats_new_is_given_to_everyone_once(notes, monkeypatch):
    saved = {}

    async def setting_save(name, value):
        saved[name] = value

    monkeypatch.setattr(notify, "setting_save", setting_save)
    monkeypatch.setattr(DATA, "news_sent", "")

    await notify.send_news()
    await notify.send_news()

    ((kind, text, *_),) = notes
    assert kind == "news" and text.startswith(f"What's new in {notify.LATEST}\n\n")
    assert all(f"• {line}" in text for line in notify.NEWS[notify.LATEST])
    assert saved == {"news_sent": notify.LATEST}


@pytest.mark.asyncio
async def test_unknown_alerts_are_refused(notes):
    with pytest.raises(ValueError):
        await notify.send_notification_turbine_tech_assist(ANN, "broadcast")
