import json
from types import SimpleNamespace

import aiohttp
import pytest
from pywebpush import WebPushException

import turbine_tech_assist.push as push
from turbine_tech_assist.settings import SETTINGS

PHONE = {
    "endpoint": "https://push.example.com/abc",
    "keys": {"p256dh": "k", "auth": "a"},
}


@pytest.fixture
def sent(monkeypatch):
    monkeypatch.setattr(SETTINGS, "push_key", push.new_key())
    out = SimpleNamespace(pushes=[], dropped=[], gone=set())

    async def webpush_async(phone, data, **kwargs):
        if phone["endpoint"] in out.gone:
            raise WebPushException("gone", response=SimpleNamespace(status=410))
        out.pushes.append((phone["endpoint"], json.loads(data), kwargs))

    async def push_drop(endpoint):
        out.dropped.append(endpoint)

    monkeypatch.setattr(push, "webpush_async", webpush_async)
    monkeypatch.setattr(push, "push_drop", push_drop)
    return out


def test_the_public_key_is_the_one_phones_need():
    key = push.new_key()

    public = push.public_key(key)

    assert push.public_key(None) == ""
    assert len(public) == 87 and public.startswith("B")


@pytest.mark.asyncio
async def test_a_notification_goes_to_every_phone_of_everyone_who_sees_it(
    sent, monkeypatch
):
    other = {**PHONE, "endpoint": "https://push.example.com/def"}

    async def push_targets(note_id):
        return [
            {
                "user_id": 1,
                "push": json.dumps([PHONE, other]),
                "text": "Fault code edited: E1\n\nChange: new advice\n\nBy: Kim"
                "\n\nWas:\nold advice",
                "path": "codes/E1",
            },
            {"user_id": 2, "push": json.dumps([PHONE]), "text": "", "path": ""},
        ]

    monkeypatch.setattr(push, "push_targets", push_targets)

    await push.push_note(7)

    assert len(sent.pushes) == 3
    (_, data, kwargs) = sent.pushes[0]
    assert data == {
        "title": "Fault code edited: E1",
        "body": "Change: new advice By: Kim",
        "url": "open/7",
        "tag": "n7",
    }
    assert kwargs["vapid_private_key"] == SETTINGS.push_key
    assert kwargs["vapid_claims"]["sub"].startswith("mailto:")


@pytest.mark.asyncio
async def test_a_phone_that_has_gone_is_forgotten(sent, monkeypatch):
    sent.gone.add(PHONE["endpoint"])

    async def push_people(user_ids):
        return [{"user_id": 3, "push": json.dumps([PHONE])}]

    monkeypatch.setattr(push, "push_people", push_people)

    await push.push_to("replies", [3], "Reply to your feedback: Pump\nSorted", "x")

    assert sent.pushes == [] and sent.dropped == [PHONE["endpoint"]]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error,reported",
    [
        (TimeoutError(), False),
        (aiohttp.ClientConnectionError("refused"), False),
        (WebPushException("busy", response=SimpleNamespace(status=503)), False),
        (WebPushException("slow down", response=SimpleNamespace(status=429)), False),
        (WebPushException("bad key", response=SimpleNamespace(status=403)), True),
        (KeyError("keys"), True),
    ],
)
async def test_a_push_service_hiccup_is_a_warning_and_our_mistakes_reach_sentry(
    monkeypatch, caplog, error, reported
):
    monkeypatch.setattr(SETTINGS, "push_key", push.new_key())
    captured, dropped = [], []

    async def webpush_async(phone, data, **kwargs):
        raise error

    async def push_drop(endpoint):
        dropped.append(endpoint)

    monkeypatch.setattr(push, "webpush_async", webpush_async)
    monkeypatch.setattr(push, "push_drop", push_drop)
    monkeypatch.setattr(push.sentry_sdk, "capture_exception", captured.append)

    await push.send([{"push": json.dumps([PHONE])}], "Hi", "x", "t")

    warned = [r for r in caplog.records if r.levelname == "WARNING"]
    assert captured == ([error] if reported else [])
    assert len(warned) == (0 if reported else 1) and dropped == []


@pytest.mark.asyncio
async def test_nothing_is_pushed_without_the_key(sent, monkeypatch):
    monkeypatch.setattr(SETTINGS, "push_key", None)

    async def push_targets(note_id):
        raise AssertionError("shouldn't look anyone up")

    monkeypatch.setattr(push, "push_targets", push_targets)

    await push.push_note(7)
    await push.push_to(None, [1], "Access request", "admin")

    assert sent.pushes == []


@pytest.mark.asyncio
async def test_account_news_is_pushed_once_it_is_saved(monkeypatch):
    import turbine_tech_assist.actions.users as user_actions

    pushed = []

    async def notes_add(kind, text, path="", user_id=None):
        return 41

    async def push_note(note_id):
        pushed.append(note_id)

    monkeypatch.setattr(user_actions, "notes_add", notes_add)
    monkeypatch.setattr(user_actions, "push_note", push_note)

    await user_actions.tell_user(4, "Your access request was approved.")

    assert pushed == [41]
