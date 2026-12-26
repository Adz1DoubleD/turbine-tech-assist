import json
import re
import shutil
import subprocess

import pytest

from site_setup import signed_in

HOME = "/turbine-tech-assist/"


async def test_the_manifest_makes_it_installable_without_logging_in(client):
    r = await client.get(f"{HOME}manifest.webmanifest")

    assert r.status == 200
    assert r.headers["Content-Type"].startswith("application/manifest+json")
    manifest = json.loads(await r.text())
    assert manifest["short_name"] == "Turbine"
    assert manifest["start_url"] == HOME and manifest["scope"] == HOME
    assert manifest["display"] == "standalone"
    sizes = {(i["sizes"], i.get("purpose", "any")) for i in manifest["icons"]}
    assert sizes == {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")}


async def test_the_icons_are_real_pngs_and_open_to_everyone(client):
    for name in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
        r = await client.get(f"{HOME}{name}")
        assert r.status == 200
        assert r.headers["Content-Type"] == "image/png"
        assert (await r.read()).startswith(b"\x89PNG\r\n\x1a\n")


async def test_the_service_worker_keeps_opened_pages_for_when_there_is_no_signal(
    client,
):
    r = await client.get(f"{HOME}sw.js")

    assert r.headers["Content-Type"].startswith("text/javascript")
    text = await r.text()
    assert "r.mode==='navigate'" in text and "/files/" in text
    assert "caches.match(r)" in text and "setTimeout(ok,4000)" in text
    assert "<body data-saved>" in text
    assert "caches.delete(C)" in text and "get('X-Offline')!=='no'" in text
    assert "no-store" not in text
    assert "<h1>You're offline</h1>" in text and "Saved on this device" in text
    assert "Try again" in text and "caches.open('pages')" in text


async def test_pages_have_a_no_signal_bar_and_hold_forms_without_signal(client):
    text = await (await client.get(f"{HOME}login")).text()

    assert "<div id='offline' class='offline' hidden></div>" in text
    assert "No signal. Showing a saved copy." in text
    assert "addEventListener('submit'" in text and "wasn’t sent" in text


async def test_every_page_links_the_manifest_and_iphone_icon(client):
    text = await (await client.get(f"{HOME}login")).text()

    assert f"<link rel='manifest' href='{HOME}manifest.webmanifest'>" in text
    assert f"<link rel='apple-touch-icon' href='{HOME}apple-touch-icon.png'>" in text
    assert f"<link rel='icon' type='image/png' href='{HOME}icon-192.png'>" in text
    assert "🛠" not in text
    assert "<meta name='apple-mobile-web-app-capable' content='yes'>" in text
    assert f"register('{HOME}sw.js')" in text


async def test_every_page_has_an_install_button_hidden_until_it_can_be_used(client):
    text = await (await client.get(f"{HOME}login")).text()

    assert "<button id='install' class='pill' type='button' hidden>" in text
    assert "beforeinstallprompt" in text and "display-mode: standalone" in text
    assert "Add to Home Screen" in text


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
async def test_every_script_on_the_page_and_the_service_worker_is_valid(
    client, tmp_path
):
    text = await (
        await client.get(f"{HOME}search", headers=await signed_in(client))
    ).text()
    scripts = re.findall(r"<script>(.*?)</script>", text, re.S)
    scripts.append(await (await client.get(f"{HOME}sw.js")).text())

    for number, script in enumerate(scripts):
        path = tmp_path / f"{number}.js"
        path.write_text(script, encoding="utf-8")
        check = subprocess.run(["node", "--check", str(path)], capture_output=True)
        assert check.returncode == 0, check.stderr.decode()


async def test_a_domain_serves_the_site_at_its_root(site):
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from turbine_tech_assist import add_web_routes

    app = web.Application()
    add_web_routes(app, domain="example.test")

    async def host_home(request):
        return web.Response(text="host")

    app.router.add_get("/", host_home)
    async with TestClient(TestServer(app)) as client:
        headers = await signed_in(client)
        page = await client.get("/", headers={**headers, "Host": "example.test"})
        other = await client.get("/", headers={"Host": "other.test"})
        login = await client.get("/login", headers={"Host": "example.test"})
        text = await page.text()
        other_text = await other.text()

    assert page.status == 200 and "What are you working on?" in text
    assert "href='/search'" in text and "/turbine-tech-assist" not in text
    assert other_text == "host"
    assert login.status == 200


@pytest.mark.parametrize("path", ["//other.example/", "/%5Cother.example/"])
async def test_a_stray_slash_never_sends_you_to_another_site(site, path):
    from aiohttp import web
    from aiohttp.test_utils import TestClient, TestServer

    from turbine_tech_assist import add_web_routes

    app = web.Application()
    add_web_routes(app, domain="example.test")
    async with TestClient(TestServer(app)) as client:
        r = await client.session.get(
            f"http://{client.host}:{client.port}{path}",
            headers={"Host": "example.test"},
            allow_redirects=False,
        )

    assert r.status == 301 and r.headers["Location"] == "/other.example"


async def test_pages_describe_the_site_for_link_previews(client):
    text = await (await client.get("/turbine-tech-assist/login")).text()

    assert "<meta name='description' content='Fault codes, spare parts" in text
    assert "<meta property='og:title' content='Turbine Tech Assist'>" in text
    assert "<meta property='og:description' content='Fault codes" in text


async def test_a_missing_page_shows_the_site_not_found_page(client):
    headers = await signed_in(client)

    signed = await client.get("/turbine-tech-assist/no-such-page", headers=headers)
    stranger = await client.get("/turbine-tech-assist/codes/999999")
    text = await signed.text()

    assert signed.status == 404 and "<h1 data-gone>Page not found</h1>" in text
    assert "href='/turbine-tech-assist/'>Go to Home</a>" in text
    assert (
        "href='/turbine-tech-assist/feedback?new'>Report a Problem or Idea</a>" in text
    )
    assert stranger.status in (200, 404)


async def test_the_owner_doesnt_get_report_a_problem_on_the_not_found_page(
    client, site
):
    headers = await signed_in(client, 9999)

    text = await (
        await client.get("/turbine-tech-assist/codes/no-such-code", headers=headers)
    ).text()

    assert "<h1 data-gone>Page not found</h1>" in text
    assert "Report a Problem" not in text


@pytest.mark.parametrize(
    ("path", "goes_to"),
    [
        ("codes/", "/turbine-tech-assist/codes"),
        ("codes/E100/", "/turbine-tech-assist/codes/E100"),
        ("codes/?q=E1", "/turbine-tech-assist/codes?q=E1"),
    ],
)
async def test_a_stray_slash_at_the_end_is_dropped(client, path, goes_to):
    headers = await signed_in(client)

    r = await client.get(
        f"/turbine-tech-assist/{path}", headers=headers, allow_redirects=False
    )

    assert r.status == 301 and r.headers["Location"] == goes_to
