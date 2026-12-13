"""Installing the website as an app: its manifest, icons and service worker."""

import json
from pathlib import Path

from aiohttp import web

from ..settings import SETTINGS
from .core import HOME
from .pages import PATHS, STYLE, SVG

STATIC = Path(__file__).parent / "static"
ICONS = ("icon-192.png", "icon-512.png", "apple-touch-icon.png")
MAP_FILES = {"leaflet.js": "text/javascript", "leaflet.css": "text/css"}
BROKEN = (
    "<svg class='broken' viewBox='0 0 120 120' aria-hidden='true'><defs>"
    "<clipPath id='crack-l'><polygon points='0,0 62,0 54,38 66,58 50,80 60,120 0,120'/>"
    "</clipPath><clipPath id='crack-r'>"
    "<polygon points='62,0 120,0 120,120 60,120 50,80 66,58 54,38'/></clipPath>"
    "<g id='tile'><rect x='20' y='20' width='80' height='80' rx='20' "
    "fill='var(--accent)'/><g transform='translate(36 36) scale(2)' fill='none' "
    "stroke='#fff' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>"
    f"<path d='{PATHS['turbine']}'/></g></g></defs>"
    "<g class='left'><use href='#tile' clip-path='url(#crack-l)'/></g>"
    "<g class='right'><use href='#tile' clip-path='url(#crack-r)'/></g>"
    + "".join(
        f"<polygon class='chip' points='{p}' fill='var(--accent)' "
        f"style='animation-delay: {d}s'/>"
        for p, d in (
            ("56,96 62,101 55,104", 0),
            ("64,104 68,108 62,110", -1.5),
            ("52,108 55,112 50,113", -2.5),
        )
    )
    + "</svg>"
)
OFFLINE = (
    "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
    "<meta name='viewport' content='width=device-width, initial-scale=1'>"
    "<title>Turbine Offline</title><script>try{var t=localStorage.getItem('theme');"
    "if(t)document.documentElement.dataset.theme=t}catch(e){}</script>"
    f"<style>{STYLE}</style></head><body><header><span class='brand'>"
    "<span class='logo'>"
    + SVG.format(size=22, width=1.8, extra=" style=color:#fff", d=PATHS["turbine"])
    + "</span>Turbine Tech Assist</span></header><main><div class='hero'>"
    + BROKEN
    + r"""<h1>Turbine Offline</h1><p id='why'></p>
<div class='actions'><button type='button' onclick='location.reload()'>Try again</button>
<button class='quiet' type='button' onclick='history.back()'>Go back</button></div></div>
<section id='saved' hidden><h2>Saved on this phone</h2><ul class='list'></ul></section></main>
<script>
var online=navigator.onLine;
document.getElementById('why').textContent=online
?"Turbine Tech Assist isn't answering right now. Try again in a moment, or open a page saved on your phone."
:"No signal, and this page isn't saved on your phone yet. The pages below are, so they still open without signal.";
caches.open('pages').then(function(c){return c.keys().then(function(keys){
return Promise.all(keys.filter(function(r){var p=new URL(r.url).pathname;
return !/\/files\/|leaflet|windfarms|\/(edit|move|remove|new|login|logout)$/.test(p)&&r.url!==location.href})
.reverse().slice(0,40).map(function(r){return c.match(r).then(function(res){return res.text()})
.then(function(t){var d=new DOMParser().parseFromString(t,'text/html'),b=d.querySelector('a.back');
return{u:r.url,t:d.title,s:b?b.textContent.trim():''}})}))})}).then(function(pages){
var ul=document.querySelector('#saved ul');pages.forEach(function(x){
var li=document.createElement('li'),a=document.createElement('a'),s=document.createElement('span'),sub=document.createElement('span');
a.href=x.u;s.textContent=x.t==='Turbine Tech Assist'?'Home':x.t;sub.className='sub';sub.textContent=x.s;
if(x.s)s.appendChild(sub);a.appendChild(s);li.appendChild(a);ul.appendChild(li)});
if(pages.length)document.getElementById('saved').hidden=false}).catch(function(){});
</script></body></html>"""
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
        "res.headers.get('X-Offline')!=='no'&&"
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
