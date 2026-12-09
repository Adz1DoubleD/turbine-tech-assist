import re
from unittest.mock import AsyncMock

import pytest
from web_setup import APPROVED

from turbine_tech_assist.actions.accounts import (
    check_password,
    hash_password,
    link_ok,
    link_token,
)

HOME = "/turbine-tech-assist/"


async def sign_up(client, email="sam@example.com", password="correct horse 1"):
    return await client.post(
        f"{HOME}signup",
        data={
            "name": "  Sam   Smith ",
            "email": email,
            "password": password,
            "password2": password,
        },
    )


def link_in(mail, path):
    return re.search(rf"http://[^/]+{HOME}{path}\?t=(\S+)", mail[-1][2]).group(1)


async def log_in(client, email="sam@example.com", password="correct horse 1"):
    return await client.post(
        f"{HOME}login",
        data={"email": email, "password": password},
        allow_redirects=False,
    )


def test_passwords_are_scrambled_and_checked():
    stored = hash_password("correct horse 1")

    assert stored.startswith("scrypt$16384$8$1$")
    assert "correct horse" not in stored
    assert check_password("correct horse 1", stored)
    assert not check_password("correct horse 2", stored)
    assert not check_password("anything", None)
    assert hash_password("correct horse 1") != stored


def test_links_only_work_for_their_purpose_and_stamp():
    token = link_token("reset", 42, "old-hash")

    assert link_ok("reset", token, "old-hash")
    assert not link_ok("reset", token, "new-hash")
    assert not link_ok("verify", token, "old-hash")
    assert not link_ok(
        "reset", token[:-1] + ("1" if token[-1] == "0" else "0"), "old-hash"
    )
    assert not link_ok("reset", "42.1.abc", "old-hash")


async def test_the_login_page_has_email_and_password_only(client):
    text = await (await client.get(f"{HOME}login")).text()

    assert f"<form method='post' action='{HOME}login'>" in text
    assert "autocomplete='current-password'" in text
    assert f"href='{HOME}signup'>Create an account" in text
    assert f"href='{HOME}forgot'>Forgot your password?" in text
    assert "telegram" not in text.lower()


async def test_sign_up_confirm_and_log_in(client, accounts):
    r = await sign_up(client)

    assert "We've sent a link to <b>sam@example.com</b>" in await r.text()
    (account,) = accounts.store.values()
    assert account["name"] == "Sam Smith"
    assert account["user_id"] > 10**15
    assert not account["verified"]
    assert accounts.mail[-1][0] == "sam@example.com"
    assert "Confirm your email" in accounts.mail[-1][1]

    early = await log_in(client)
    assert "Confirm your email first" in await early.text()

    confirmed = await client.get(
        f"{HOME}verify", params={"t": link_in(accounts.mail, "verify")}
    )
    assert "Email confirmed" in await confirmed.text()
    assert account["verified"] == 1

    r = await log_in(client)
    assert r.status == 302
    assert "turbine_tech_assist_session" in r.cookies
    page = await (await client.get(HOME)).text()
    assert "Not approved yet" not in page
    assert "What are you working on?" in page


async def test_sign_up_checks_what_was_typed(client, accounts):
    async def problem(**data):
        sent = {
            "name": "Sam",
            "email": "sam@example.com",
            "password": "correct horse 1",
            "password2": "correct horse 1",
            **data,
        }
        return await (await client.post(f"{HOME}signup", data=sent)).text()

    assert "Enter your name." in await problem(name="  ")
    assert "Enter a valid email address." in await problem(email="sam")
    assert "at least 10 characters" in await problem(
        password="short", password2="short"
    )
    assert "don&#x27;t match" in await problem(password2="correct horse 2")
    assert accounts.store == {}


async def test_signing_up_twice_does_not_reveal_or_replace_the_account(
    client, accounts
):
    await sign_up(client)
    first = dict(next(iter(accounts.store.values())))

    again = await sign_up(client, password="another password")

    assert "We've sent a link" in await again.text()
    assert len(accounts.store) == 1
    assert (
        next(iter(accounts.store.values()))["password_hash"] == first["password_hash"]
    )


async def test_a_wrong_password_fails_and_five_lock_the_account(client, accounts):
    await sign_up(client)
    next(iter(accounts.store.values()))["verified"] = 1

    unknown = await log_in(client, email="nobody@example.com")
    assert "That email and password don't match." in await unknown.text()

    for _ in range(5):
        await log_in(client, password="wrong password!")
    locked = await log_in(client)

    assert "Too many wrong passwords" in await locked.text()
    assert "turbine_tech_assist_session" not in locked.cookies


async def test_forgot_password_sends_a_link_that_works_once(client, accounts):
    await sign_up(client)

    r = await client.post(f"{HOME}forgot", data={"email": "sam@example.com"})
    assert "If there's an account for that email" in await r.text()
    token = link_in(accounts.mail, "reset")

    page = await (await client.get(f"{HOME}reset", params={"t": token})).text()
    assert "Choose a new password" in page

    saved = await client.post(
        f"{HOME}reset",
        data={"t": token, "password": "brand new pass", "password2": "brand new pass"},
    )
    assert "Password changed" in await saved.text()
    assert (await log_in(client, password="brand new pass")).status == 302

    reused = await client.get(f"{HOME}reset", params={"t": token})
    assert reused.status == 400


async def test_forgot_password_says_the_same_for_unknown_emails(client, accounts):
    r = await client.post(f"{HOME}forgot", data={"email": "nobody@example.com"})

    assert "If there's an account for that email" in await r.text()
    assert accounts.mail == []


async def test_a_bad_link_is_refused(client):
    for path in ("verify", "reset"):
        r = await client.get(f"{HOME}{path}", params={"t": "1.2.3"})
        assert r.status == 400


async def test_forms_from_another_site_are_refused(client, accounts):
    r = await client.post(
        f"{HOME}signup",
        data={"name": "x", "email": "x@example.com", "password": "p", "password2": "p"},
        headers={"Origin": "https://evil.example"},
    )

    assert r.status == 403
    assert accounts.store == {}


async def test_an_existing_user_linked_by_email_keeps_their_access(client, accounts):
    accounts.store[APPROVED] = {
        "user_id": APPROVED,
        "email": "sam@example.com",
        "name": "Sam",
        "password_hash": "unset$0000",
        "verified": 1,
        "failed_logins": 0,
    }
    assert (await log_in(client, password="anything at all")).status == 200

    await client.post(f"{HOME}forgot", data={"email": "sam@example.com"})
    token = link_in(accounts.mail, "reset")
    await client.post(
        f"{HOME}reset",
        data={
            "t": token,
            "password": "correct horse 1",
            "password2": "correct horse 1",
        },
    )
    r = await log_in(client)

    assert r.status == 302
    home = await (await client.get(HOME)).text()
    assert "Not approved yet" not in home
    assert "What are you working on?" in home
    settings = await (await client.get(f"{HOME}settings")).text()
    assert "<b>Email login:</b> sam@example.com" in settings


@pytest.fixture
def work_domain(monkeypatch):
    import turbine_tech_assist.web.login as web_login
    from turbine_tech_assist.settings import SETTINGS

    granted = []

    async def grant_access(bot_data, user_id):
        granted.append(user_id)

    monkeypatch.setattr(SETTINGS, "allowed_email_domains", "rwe.com, @Example.org")
    monkeypatch.setattr(web_login, "grant_access", grant_access)
    monkeypatch.setattr(web_login, "register", AsyncMock())
    return granted


def test_allowed_domains_include_their_subdomains_only(work_domain):
    from turbine_tech_assist.actions.accounts import allowed_domains, domain_allowed

    assert allowed_domains() == ["rwe.com", "example.org"]
    assert domain_allowed("sam@rwe.com")
    assert domain_allowed("sam@uk.RWE.com")
    assert domain_allowed("sam@example.org")
    assert not domain_allowed("sam@notrwe.com")
    assert not domain_allowed("sam@rwe.com.evil.test")
    assert not domain_allowed("sam@gmail.com")


async def test_only_work_emails_can_sign_up(client, accounts, work_domain):
    page = await (await client.get(f"{HOME}signup")).text()
    r = await sign_up(client, email="sam@gmail.com")

    assert "Use your work email (@rwe.com, @example.org)" in page
    assert "Use your work email (@rwe.com, @example.org)." in await r.text()
    assert accounts.store == {}


async def test_confirming_a_work_email_gives_access_once(client, accounts, work_domain):
    await sign_up(client, email="sam@uk.rwe.com")
    token = link_in(accounts.mail, "verify")

    await client.get(f"{HOME}verify", params={"t": token})
    again = await client.get(f"{HOME}verify", params={"t": token})

    (account,) = accounts.store.values()
    assert work_domain == [account["user_id"]]
    assert "Email confirmed" in await again.text()


async def test_without_allowed_domains_any_confirmed_email_gets_access(
    client, accounts, monkeypatch
):
    import turbine_tech_assist.web.login as web_login

    granted = []

    async def grant_access(bot_data, user_id):
        granted.append(user_id)

    monkeypatch.setattr(web_login, "grant_access", grant_access)
    monkeypatch.setattr(web_login, "register", AsyncMock())
    page = await (await client.get(f"{HOME}signup")).text()
    await sign_up(client, email="sam@gmail.com")

    await client.get(f"{HOME}verify", params={"t": link_in(accounts.mail, "verify")})

    assert "Use your work email" not in page
    assert "you can log in straight away" in page
    assert granted == [next(iter(accounts.store))]
