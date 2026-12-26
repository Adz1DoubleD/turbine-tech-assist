import re
from unittest.mock import AsyncMock

import pytest

from site_setup import APPROVED
from turbine_tech_assist.actions.accounts import (
    check_password,
    hash_password,
    link_ok,
    link_token,
)
from turbine_tech_assist.settings import SETTINGS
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


async def test_sign_up_confirm_and_log_in(client, accounts):
    r = await sign_up(client)

    assert "We've sent a link to <b>sam@example.com</b>" in await r.text()
    (account,) = accounts.store.values()
    assert account["name"] == "Sam Smith"
    assert account["user_id"] == 1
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


async def test_email_links_use_the_website_address_not_the_host(
    client, accounts, monkeypatch
):
    monkeypatch.setattr(SETTINGS, "website_url", "https://turbine.example/tta/")

    await client.post(
        f"{HOME}signup",
        data={
            "name": "Sam Smith",
            "email": "sam@example.com",
            "password": "correct horse 1",
            "password2": "correct horse 1",
        },
        headers={"Host": "evil.example"},
    )

    assert "https://turbine.example/tta/verify?t=" in accounts.mail[-1][2]
    assert "evil.example" not in accounts.mail[-1][2]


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
    settings = await (await client.get(f"{HOME}profile")).text()
    assert "<span class='grow'>Sam<span class='sub'>" in settings


@pytest.fixture
def work_domain(monkeypatch):
    import turbine_tech_assist.login as web_login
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
    import turbine_tech_assist.login as web_login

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
    from site_setup import form_token, signed_in
    from turbine_tech_assist.settings import SETTINGS

    monkeypatch.setattr(SETTINGS, "allowed_email_domains", "rwe.com")
    monkeypatch.setitem(DATA.names, 9999, "Adam Owner")
    owner = await signed_in(client, 9999)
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

    assert "Enter a valid email address." in await bad.text()
    assert "Invite sent to pat@contractor.com." in await sent.text()
    ((to, subject, text),) = accounts.mail
    assert to == "pat@contractor.com" and "Adam Owner has invited you" in subject
    assert "Adam Owner has invited you to" in text
    link = re.search(r"http://\S+", text).group(0)
    accounts.mail.clear()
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
    assert account["invited_by"] == 9999
    assert account["user_id"] in DATA.approved
    assert accounts.mail == []


async def test_anyone_can_invite_but_only_to_the_work_domain(
    client, accounts, monkeypatch
):
    from site_setup import APPROVED, form_token, signed_in
    from turbine_tech_assist.settings import SETTINGS

    monkeypatch.setattr(SETTINGS, "allowed_email_domains", "rwe.com")
    monkeypatch.setitem(DATA.names, APPROVED, "Sam Smith")
    user = await signed_in(client)
    page = await (await client.get(f"{HOME}invite", headers=user)).text()
    outside = await client.post(
        f"{HOME}invite",
        data={"csrf": await form_token(client, user), "email": "pat@contractor.com"},
        headers=user,
    )
    as_admin = await client.post(
        f"{HOME}invite",
        data={
            "csrf": await form_token(client, user),
            "email": "pat@rwe.com",
            "admin": "1",
        },
        headers=user,
    )

    assert "Invite as admin" not in page and "Use their work email (@rwe.com)" in page
    assert "Use their work email (@rwe.com)." in await outside.text()
    assert "Invite sent to pat@rwe.com." in await as_admin.text()
    ((to, subject, text),) = accounts.mail
    assert to == "pat@rwe.com" and "Sam Smith has invited you to" in text
    assert "as an admin" not in text
    token = re.search(r"invite=([^&\s]+)", text).group(1)
    assert link_ok("invite", token, "pat@rwe.com")
    assert not link_ok("invite", token, "pat@rwe.com admin")
    assert token.startswith(f"{APPROVED}.")


async def test_a_waiting_address_cant_be_invited_again_and_invites_are_limited(
    client, accounts, monkeypatch
):
    import turbine_tech_assist.login as web_login
    from site_setup import form_token, signed_in

    monkeypatch.setattr(web_login, "MAX_INVITES", 2)
    user, owner = await signed_in(client), await signed_in(client, 9999)

    async def invite(headers, email):
        client.session.cookie_jar.clear()
        return await (
            await client.post(
                f"{HOME}invite",
                data={"csrf": await form_token(client, headers), "email": email},
                headers=headers,
            )
        ).text()

    first = await invite(user, "a@example.com")
    again = await invite(owner, "a@example.com")
    second = await invite(user, "b@example.com")
    third = await invite(user, "c@example.com")
    by_owner = await invite(owner, "c@example.com")

    assert "Invite sent to a@example.com." in first
    assert "a@example.com already has an invite waiting." in again
    assert "Invite sent to b@example.com." in second
    assert "sent 2 invites today. Try again tomorrow." in third
    assert "Invite sent to c@example.com." in by_owner
    assert [m[0] for m in accounts.mail] == [
        "a@example.com",
        "b@example.com",
        "c@example.com",
    ]


async def test_a_changed_invite_link_does_not_work(client, accounts):
    token = link_token("invite", 9999, "pat@contractor.com")

    r = await client.get(
        f"{HOME}signup", params={"invite": token, "email": "someone@else.com"}
    )

    assert r.status == 400 and "That invite didn" in await r.text()


async def test_an_admin_invite_makes_them_an_admin(client, accounts, monkeypatch):
    import turbine_tech_assist.login as web_login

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
        data={"invite": link_token("invite", 9999, sent["email"]), **sent},
    )
    grant_admin.assert_not_awaited()
    accounts.store.clear()
    r = await client.post(
        f"{HOME}signup",
        data={"invite": link_token("invite", 9999, f"{sent['email']} admin"), **sent},
    )

    assert "You're in" in await r.text()
    assert grant_admin.await_args.args[1] == "Pat Jones"
    (account,) = accounts.store.values()
    assert account["invited_by"] == 9999


async def test_the_invite_page_has_an_admin_tick_box_left_unticked(client, accounts):
    from site_setup import signed_in

    text = await (
        await client.get(f"{HOME}invite", headers=await signed_in(client, 9999))
    ).text()

    assert "<input type='checkbox' name='admin' value='1'> Invite as admin" in text


async def test_a_login_for_an_account_that_is_gone_goes_back_to_log_in(client):
    from site_setup import signed_in

    headers = await signed_in(client, 777)
    DATA.names.pop(777)

    text = await (await client.get(HOME, headers=headers)).text()

    assert f"<form method='post' action='{HOME}login'>" in text
    assert "No access" not in text


async def test_the_invite_page_lists_waiting_and_accepted_invites(
    client, accounts, monkeypatch
):
    import time

    import turbine_tech_assist.login as web_login
    from site_setup import APPROVED, form_token, signed_in

    monkeypatch.setitem(DATA.names, 77, "Pat Jones")
    monkeypatch.setattr(
        web_login,
        "users_get",
        AsyncMock(return_value=[{"user_id": 77, "invited_by": APPROVED}]),
    )
    DATA.invites = {
        "old@example.com": {"by": APPROVED, "at": time.time() - 8 * 86400},
        "theirs@example.com": {"by": 9999, "at": time.time()},
    }
    user = await signed_in(client)
    await client.post(
        f"{HOME}invite",
        data={"csrf": await form_token(client, user), "email": "jo@example.com"},
        headers=user,
    )
    page = await (await client.get(f"{HOME}invite", headers=user)).text()

    assert "<h2>Waiting (1)</h2>" in page and "jo@example.com" in page
    assert "the link works until" in page
    assert "old@example.com" not in page and "theirs@example.com" not in page
    assert "<h2>Accepted (1)</h2>" in page and "Pat Jones" in page
    assert set(DATA.invites) == {"theirs@example.com", "jo@example.com"}
    web_login.setting_save.assert_awaited()

    token = link_token("invite", APPROVED, "jo@example.com")
    await client.post(
        f"{HOME}signup",
        data={
            "invite": token,
            "name": "Jo Bloggs",
            "email": "jo@example.com",
            "password": "correct horse 1",
            "password2": "correct horse 1",
        },
    )

    assert "jo@example.com" not in DATA.invites

    DATA.invites["sam.new@example.com"] = {"by": APPROVED, "at": time.time()}
    accounts.store[APPROVED] = {
        "user_id": APPROVED,
        "email": "sam@example.com",
        "name": "Sam Smith",
        "password_hash": "x",
        "verified": 1,
        "failed_logins": 0,
    }
    await sign_up(client, email="sam.new@example.com")

    assert "sam.new@example.com" not in DATA.invites
    assert [
        a["invited_by"]
        for a in accounts.store.values()
        if a["email"] == "sam.new@example.com"
    ] == [APPROVED]
