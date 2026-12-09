"""Installing the website as an app: its manifest, icons and service worker."""

import json
from pathlib import Path

from aiohttp import web

from ..settings import SETTINGS
from .core import HOME

STATIC = Path(__file__).parent / "static"
ICONS = ("icon-192.png", "icon-512.png", "apple-touch-icon.png")
OFFLINE = (
    "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
    "<meta name='viewport' content='width=device-width, initial-scale=1'>"
    "<title>Offline</title></head><body style='font-family: system-ui, sans-serif; "
    "padding: 32px; text-align: center'><h1>You're offline</h1><p>There's no signal "
    "right now. Try again when you're back online.</p></body></html>"
)


async def manifest(request: web.Request) -> web.Response:
    home = request.app[HOME]
    return web.Response(
        text=json.dumps(
            {
                "name": SETTINGS.name,
                "short_name": "Turbine",
                "start_url": home,
                "scope": home,
                "display": "standalone",
                "background_color": "#0e7c86",
                "theme_color": "#0e7c86",
                "icons": [
                    {
                        "src": f"{home}icon-192.png",
                        "sizes": "192x192",
                        "type": "image/png",
                    },
                    {
                        "src": f"{home}icon-512.png",
                        "sizes": "512x512",
                        "type": "image/png",
                    },
                    {
                        "src": f"{home}icon-512.png",
                        "sizes": "512x512",
                        "type": "image/png",
                        "purpose": "maskable",
                    },
                ],
            }
        ),
        content_type="application/manifest+json",
        headers={"Cache-Control": "public, max-age=86400"},
    )


async def icon(request: web.Request) -> web.Response:
    name = request.path.rsplit("/", 1)[-1]
    if name not in ICONS:
        raise web.HTTPNotFound()
    return web.Response(
        body=(STATIC / name).read_bytes(),
        content_type="image/png",
        headers={"Cache-Control": "public, max-age=604800"},
    )


async def service_worker(request: web.Request) -> web.Response:
    return web.Response(
        text="self.addEventListener('install',()=>self.skipWaiting());"
        "self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));"
        "self.addEventListener('fetch',e=>{if(e.request.mode==='navigate'){"
        "e.respondWith(fetch(e.request).catch(()=>new Response("
        + json.dumps(OFFLINE)
        + ",{headers:{'Content-Type':'text/html'}})))}});",
        content_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )
