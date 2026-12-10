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
from turbine_tech_assist.store import DATA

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
    assert "No access" not in page
    assert "What are you working on?" in page


async def test_sign_up_checks_what_was_typed(client, accounts):
    async def problem(**data):
        sent = {
            "name": "Sam Smith",
            "email": "sam@example.com",
            "password": "correct horse 1",
            "password2": "correct horse 1",
            **data,
        }
        return await (await client.post(f"{HOME}signup", data=sent)).text()

    assert "Enter your full name: first and last." in await problem(name="  ")
    assert "Enter your full name: first and last." in await problem(name="Sam")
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
    assert "No access" not in home
    assert "What are you working on?" in home
    settings = await (await client.get(f"{HOME}settings")).text()
    assert "<b>Email login:</b> sam@example.com" in settings


@pytest.fixture
def work_domain(monkeypatch):
    import turbine_tech_assist.web.login as web_login
    from turbine_tech_assist.settings import SETTINGS

    granted = []

    async def grant_access(user_id):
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

    async def grant_access(user_id):
        granted.append(user_id)

    monkeypatch.setattr(web_login, "grant_access", grant_access)
    monkeypatch.setattr(web_login, "register", AsyncMock())
    page = await (await client.get(f"{HOME}signup")).text()
    await sign_up(client, email="sam@gmail.com")

    await client.get(f"{HOME}verify", params={"t": link_in(accounts.mail, "verify")})

    assert "Use your work email" not in page
    assert "you can log in straight away" in page
    assert granted == [next(iter(accounts.store))]


async def test_the_owner_invites_someone_who_signs_up_with_any_email(
    client, accounts, monkeypatch
):
    from web_setup import form_token, signed_in

    import turbine_tech_assist.web.people as people
    from turbine_tech_assist.settings import SETTINGS

    invites = []

    async def send_email(to, subject, text):
        invites.append((to, subject, text))
        return True

    async def account_get(email=None, user_id=None):
        return next((a for a in accounts.store.values() if a["email"] == email), None)

    monkeypatch.setattr(people, "send_email", send_email)
    monkeypatch.setattr(people, "account_get", account_get)
    monkeypatch.setattr(SETTINGS, "allowed_email_domains", "rwe.com")
    owner = await signed_in(client, 9999)
    admin_page = await client.get(f"{HOME}invite", headers=await signed_in(client))
    bad = await client.post(
        f"{HOME}invite",
        data={"csrf": await form_token(client, owner), "email": "nope"},
        headers=owner,
    )
    sent = await client.post(
        f"{HOME}invite",
        data={"csrf": await form_token(client, owner), "email": "Pat@Contractor.com"},
        headers=owner,
    )

    assert admin_page.status == 403
    assert "Enter a valid email address." in await bad.text()
    assert "Invite sent to pat@contractor.com." in await sent.text()
    ((to, subject, text),) = invites
    assert to == "pat@contractor.com" and "invited" in subject
    assert "You've been invited to" in text and "has invited you" not in text
    link = re.search(r"http://\S+", text).group(0)
    client.session.cookie_jar.clear()

    form = await (await client.get(link[link.index(HOME) :])).text()
    token = re.search(r"name='invite' value='([^']+)'", form).group(1)
    r = await client.post(
        f"{HOME}signup",
        data={
            "invite": token,
            "name": "Pat Jones",
            "email": "pat@contractor.com",
            "password": "correct horse 1",
            "password2": "correct horse 1",
        },
    )

    assert "readonly" in form and "pat@contractor.com" in form
    assert "You're in" in await r.text()
    (account,) = [
        a for a in accounts.store.values() if a["email"] == "pat@contractor.com"
    ]
    assert account["verified"] == 1 and account["name"] == "Pat Jones"
    assert account["user_id"] in DATA.approved
    assert accounts.mail == []


async def test_a_changed_invite_link_does_not_work(client, accounts):
    from turbine_tech_assist.actions.accounts import link_token

    token = link_token("invite", 0, "pat@contractor.com")

    r = await client.get(
        f"{HOME}signup", params={"invite": token, "email": "someone@else.com"}
    )

    assert r.status == 400 and "That invite didn" in await r.text()


async def test_an_admin_invite_makes_them_an_admin(client, accounts, monkeypatch):
    import turbine_tech_assist.web.login as web_login
    from turbine_tech_assist.actions.accounts import link_token

    grant_admin = AsyncMock()
    monkeypatch.setattr(web_login, "grant_admin", grant_admin)
    sent = {
        "name": "Pat Jones",
        "email": "pat@contractor.com",
        "password": "correct horse 1",
        "password2": "correct horse 1",
    }

    await client.post(
        f"{HOME}signup",
        data={"invite": link_token("invite", 0, sent["email"]), **sent},
    )
    grant_admin.assert_not_awaited()
    accounts.store.clear()
    r = await client.post(
        f"{HOME}signup",
        data={"invite": link_token("invite", 1, sent["email"]), **sent},
    )

    assert "You're in" in await r.text()
    assert grant_admin.await_args.args[1] == "Pat Jones"


async def test_the_invite_page_has_an_admin_tick_box_left_unticked(client, accounts):
    from web_setup import signed_in

    text = await (
        await client.get(f"{HOME}invite", headers=await signed_in(client, 9999))
    ).text()

    assert "<input type='checkbox' name='admin' value='1'> Invite as admin" in text
