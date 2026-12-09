import json

from web_setup import signed_in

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


async def test_the_service_worker_shows_an_offline_page(client):
    r = await client.get(f"{HOME}sw.js")

    assert r.headers["Content-Type"].startswith("text/javascript")
    text = await r.text()
    assert "e.request.mode==='navigate'" in text
    assert "You're offline" in text


async def test_every_page_links_the_manifest_and_iphone_icon(client):
    text = await (await client.get(f"{HOME}login")).text()

    assert f"<link rel='manifest' href='{HOME}manifest.webmanifest'>" in text
    assert f"<link rel='apple-touch-icon' href='{HOME}apple-touch-icon.png'>" in text
    assert "<meta name='apple-mobile-web-app-capable' content='yes'>" in text
    assert f"register('{HOME}sw.js')" in text


async def test_settings_explain_how_to_add_it_to_the_home_screen(client):
    text = await (
        await client.get(f"{HOME}settings", headers=await signed_in(client))
    ).text()

    assert "Add to your home screen" in text
    assert "Add to Home Screen" in text and "Install app" in text
