"""Installing the website as an app: its manifest, icons and service worker."""

import json
from pathlib import Path

from aiohttp import web

from ..settings import SETTINGS
from .core import HOME

STATIC = Path(__file__).parent / "static"
ICONS = ("icon-192.png", "icon-512.png", "apple-touch-icon.png")
MAP_FILES = {"leaflet.js": "text/javascript", "leaflet.css": "text/css"}
OFFLINE = (
    "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
    "<meta name='viewport' content='width=device-width, initial-scale=1'>"
    "<title>Offline</title></head><body style='font-family: system-ui, sans-serif; "
    "padding: 32px; text-align: center'><h1>You're offline</h1><p>This page isn't saved "
    "on your phone yet. Pages you've opened before still work without signal.</p>"
    "<p><a href='javascript:history.back()'>Go back</a></p></body></html>"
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
    if name not in (*ICONS, *MAP_FILES):
        raise web.HTTPNotFound()
    return web.Response(
        body=(STATIC / name).read_bytes(),
        content_type=MAP_FILES.get(name, "image/png"),
        headers={"Cache-Control": "public, max-age=604800"},
    )


async def service_worker(request: web.Request) -> web.Response:
    return web.Response(
        text="const C='pages',H={headers:{'Content-Type':'text/html; charset=utf-8'}};"
        "self.addEventListener('install',()=>self.skipWaiting());"
        "self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));"
        "self.addEventListener('fetch',e=>{const r=e.request,u=new URL(r.url);"
        r"if(r.method==='POST'&&/(login|logout)$/.test(u.pathname)){"
        "e.waitUntil(caches.delete(C));return}"
        "if(r.method!=='GET'||u.origin!==location.origin)return;"
        "const page=r.mode==='navigate';"
        "if(!(page||u.pathname.includes('/files/')"
        "||/(leaflet\\.(js|css)|windfarms\\.json)$/.test(u.pathname))"
        "||u.pathname.endsWith('/weather'))"
        "return;const net=fetch(r).then(res=>{if(res.ok&&!res.redirected&&"
        "!/no-store/.test(res.headers.get('Cache-Control')||'')&&"
        "+(res.headers.get('Content-Length')||0)<1e7){const c=res.clone();"
        "e.waitUntil(caches.open(C).then(x=>x.put(r,c)))}return res});"
        "const mark=c=>page?c.text().then(t=>new Response(t.replace('<body>',"
        "'<body data-saved>'),H)):c;"
        "const live=net.catch(()=>caches.match(r).then(c=>c?mark(c):page?"
        "new Response(" + json.dumps(OFFLINE) + ",H):Response.error()));"
        "e.respondWith(Promise.race([live,new Promise(ok=>setTimeout(ok,4000))"
        ".then(()=>caches.match(r)).then(c=>c?mark(c):live)]))});",
        content_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )
