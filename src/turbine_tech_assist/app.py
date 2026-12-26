"""Installing the website as an app: its manifest, icons and service worker."""

import json
from pathlib import Path

from aiohttp import web

from .core import DEVICE, HOME, USER
from .db import notes_hide, push_drop, push_save, push_targets
from .icons import PATHS, SVG
from .settings import SETTINGS
from .style import STYLE

STATIC = Path(__file__).parent / "static"
ICONS = ("icon-192.png", "icon-512.png", "apple-touch-icon.png", "badge-96.png")
MAP_FILES = {"leaflet.js": "text/javascript", "leaflet.css": "text/css"}
STATIC_FILES = {name: (STATIC / name).read_bytes() for name in (*ICONS, *MAP_FILES)}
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
    "<title>Turbine Tech Assist offline</title><script>try{var t=localStorage.getItem('theme');"
    "if(t)document.documentElement.dataset.theme=t}catch(e){}</script>"
    f"<style>{STYLE}</style></head><body><header><span class='brand'>"
    "<span class='logo'>"
    + SVG.format(size=22, width=1.8, extra=" style=color:#fff", d=PATHS["turbine"])
    + "</span>Turbine Tech Assist</span></header><main><div class='hero'>"
    + BROKEN
    + r"""<h1>You're offline</h1><p id='why'></p>
<div class='actions'><button type='button' onclick='location.reload()'>Try Again</button>
<button class='quiet' type='button' onclick='history.back()'>Go Back</button></div></div>
<section id='saved' hidden><h2>Saved on this device</h2><ul class='list'></ul></section></main>
<script>
var online=navigator.onLine;
document.getElementById('why').textContent=online
?"Turbine Tech Assist isn't answering right now. Try again in a moment, or open a page saved on your device."
:"No signal, and this page isn't saved on your device yet. The pages below are, so they still open without signal.";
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
        body=STATIC_FILES[name],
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
        ".then(()=>caches.match(r)).then(c=>c?mark(c):live)]))});"
        "self.addEventListener('push',e=>{const d=e.data?e.data.json():{};"
        "e.waitUntil(self.registration.showNotification(d.title||'Turbine Tech Assist',"
        "{body:d.body||'',tag:d.tag,icon:'icon-192.png',badge:'badge-96.png',"
        "data:{url:d.url||''}}))});"
        "self.addEventListener('notificationclick',e=>{e.notification.close();"
        "const u=new URL(e.notification.data.url||'',self.registration.scope).href;"
        "e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true})"
        ".then(ws=>{const w=ws.find(w=>'navigate' in w);"
        "return w?w.navigate(u).then(c=>c&&c.focus()):clients.openWindow(u)}))});",
        content_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )


PUSH_JS = r"""(function(){
var s=document.currentScript,key=s.dataset.key,token=s.dataset.token,home=s.dataset.home,fingerOn=!!s.dataset.finger;
function post(path,fields){var f=new FormData();f.append('csrf',token);for(var n in fields)f.append(n,fields[n]);return fetch(home+path,{method:'POST',body:f,credentials:'same-origin'})}
function dialog(inner){var d=document.createElement('dialog');d.className='confirm';d.innerHTML=inner;d.addEventListener('close',function(){d.remove()});document.body.appendChild(d);return d}
document.addEventListener('click',function(e){var a=e.target.closest('a[data-ask]');if(!a||!window.HTMLDialogElement)return;e.preventDefault();
var d=dialog('<h2></h2><p></p><form method="post" enctype="multipart/form-data"><input type="hidden" name="csrf"><div class="actions"><button type="submit"></button><button type="button" class="quiet">Cancel</button></div></form>'),f=d.querySelector('form'),p=d.querySelector('p'),b=d.querySelector('[type=submit]'),i;
d.querySelector('h2').textContent=a.dataset.ask;p.textContent=a.dataset.detail||'';p.hidden=!a.dataset.detail;f.action=a.dataset.action?home+a.dataset.action:a.href;f.elements.csrf.value=token;for(var k in a.dataset)if(k.indexOf('post')===0&&k.length>4){var h=document.createElement('input');h.type='hidden';h.name=k.slice(4).toLowerCase();h.value=a.dataset[k];f.appendChild(h)}b.textContent=a.dataset.yes;if(a.hasAttribute('data-danger'))b.className='danger';
if(a.dataset.field){var l=document.createElement('label');l.textContent=a.dataset.field;i=document.createElement('input');i.name=a.dataset.name||'name';i.required=true;i.maxLength=+a.dataset.max||100;i.value=a.dataset.value||'';i.placeholder=a.dataset.placeholder||'';l.appendChild(i);f.insertBefore(l,f.querySelector('.actions'))}
d.querySelector('.quiet').onclick=function(){d.close()};d.showModal();if(i)i.select()});
var canFinger=!!(window.PublicKeyCredential&&PublicKeyCredential.parseCreationOptionsFromJSON);
function addFinger(){return fetch(home+'passkey/register/options',{method:'POST',body:(function(){var f=new FormData();f.append('csrf',token);return f})(),credentials:'same-origin'}).then(function(r){if(!r.ok)throw 0;return r.json()}).then(function(o){return navigator.credentials.create({publicKey:PublicKeyCredential.parseCreationOptionsFromJSON(o)})}).then(function(c){return post('passkey/register',{credential:JSON.stringify(c.toJSON())})}).then(function(r){if(!r.ok)throw 0})}
var finger=document.getElementById('finger-row');
if(finger&&canFinger){var fb=finger.querySelector('button'),fs=finger.querySelector('.muted');finger.hidden=false;
fb.onclick=function(){(fingerOn?post('passkey/remove',{}).then(function(r){if(!r.ok)throw 0}):addFinger()).then(function(){location.reload()}).catch(function(){fs.textContent="Didn't work. Try again."})}}
var pushOK=!!key&&'serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window&&matchMedia('(pointer: coarse)').matches&&(matchMedia('(display-mode: standalone)').matches||navigator.standalone);
var asked='';try{asked=localStorage.getItem('setup-asked')||''}catch(x){}
if(!asked&&!finger&&matchMedia('(pointer: coarse)').matches&&window.HTMLDialogElement){
var wantPush=pushOK&&Notification.permission==='default'?navigator.serviceWorker.ready.then(function(r){return r.pushManager.getSubscription()}).then(function(sub){return !sub}):Promise.resolve(false);
var wantFinger=canFinger&&!fingerOn&&PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable?PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable():Promise.resolve(false);
Promise.all([wantPush,wantFinger]).then(function(w){if(!w[0]&&!w[1])return;
var d=dialog('<h2>Set up this device</h2><p>You can change these later on your Profile.</p><ul class="list">'+(w[0]?'<li><div class="actions"><span class="grow">Notifications</span><span class="muted">Off</span><button type="button" class="small" data-setup="push">Turn On</button></div></li>':'')+(w[1]?'<li><div class="actions"><span class="grow">Fingerprint Login</span><span class="muted">Off</span><button type="button" class="small" data-setup="finger">Turn On</button></div></li>':'')+'</ul><div class="actions"><button type="button" class="quiet">Not Now</button></div>'),close=d.querySelector('.actions > .quiet');
d.querySelectorAll('[data-setup]').forEach(function(b){b.onclick=function(){var note=b.parentNode.querySelector('.muted');(b.dataset.setup==='push'?Notification.requestPermission().then(function(p){if(p!=='granted')throw 0;return store(true)}):addFinger()).then(function(){note.textContent='On';b.hidden=true;close.textContent='Done'}).catch(function(){note.textContent="Didn't work. Try on your Profile."})}});
close.onclick=function(){d.close()};d.addEventListener('close',function(){try{localStorage.setItem('setup-asked','1')}catch(x){}});d.showModal()}).catch(function(){})}
if(!pushOK)return;
var row=document.getElementById('push-row');
function code(k){var p='='.repeat((4-k.length%4)%4),r=atob((k+p).replace(/-/g,'+').replace(/_/g,'/')),a=new Uint8Array(r.length);for(var i=0;i<r.length;i++)a[i]=r.charCodeAt(i);return a}
function send(name,value){var o={};o[name]=value;return post('push',o)}
function current(){return navigator.serviceWorker.ready.then(function(r){return r.pushManager.getSubscription()})}
function store(get){return navigator.serviceWorker.ready.then(function(r){return r.pushManager.getSubscription().then(function(old){return old||(get&&r.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:code(key)}))})}).then(function(sub){if(!sub)return;var j=JSON.stringify(sub);try{if(localStorage.getItem('pushSent')===j)return}catch(x){}return send('phone',j).then(function(r){if(r.ok)try{localStorage.setItem('pushSent',j)}catch(x){}})})}
function show(){var p=Notification.permission;
if(row)current().then(function(sub){var on=p==='granted'&&!!sub,b=row.querySelector('button');row.hidden=false;row.querySelector('.muted').textContent=on?'On':p==='denied'?'Blocked in device settings':'Off';b.hidden=p==='denied';b.textContent=on?'Turn Off':'Turn On';b.dataset.push=on?'off':'on';b.className=on?'quiet small':'small'})}
document.addEventListener('click',function(e){var b=e.target.closest('[data-push]');if(!b)return;
if(b.dataset.push==='off'){current().then(function(sub){if(!sub)return;var end=sub.endpoint;return sub.unsubscribe().then(function(){try{localStorage.removeItem('pushSent')}catch(x){}return send('off',end)})}).catch(function(){}).then(show);return}
(Notification.permission==='granted'?Promise.resolve('granted'):Notification.requestPermission()).then(function(p){return p==='granted'&&store(true)}).catch(function(){}).then(show)});
store(false).catch(function(){});
show();
var keep=document.querySelector('[data-unread]');
if(keep){var ids=keep.dataset.unread.split(' ');navigator.serviceWorker.ready.then(function(r){return r.getNotifications()}).then(function(ns){ns.forEach(function(n){if(/^n\d+$/.test(n.tag)&&ids.indexOf(n.tag)<0)n.close()})}).catch(function(){})}
})();"""


async def push_script(request: web.Request) -> web.Response:
    """The phone side of notifications: the banner, the Profile row, signing
    the phone up, and closing ones already cleared on the site."""
    return web.Response(
        text=PUSH_JS,
        content_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )


async def push_phone(request: web.Request) -> web.Response:
    """Remember the phone someone just allowed notifications on, or forget the
    one they turned off (off holds its push address)."""
    sent = await request.post()
    if sent.get("off"):
        await push_drop(str(sent["off"]), request[USER])
        return web.Response(text="ok")
    try:
        phone = json.loads(str(sent.get("phone", "")))
        keys = phone["keys"]
        if not str(phone["endpoint"]).startswith("https://"):
            raise ValueError("not a push address")
    except (ValueError, KeyError, TypeError):
        raise web.HTTPBadRequest(text="That isn't a device to send to.")
    await push_save(
        request[USER],
        {
            "endpoint": phone["endpoint"],
            "keys": {"p256dh": str(keys["p256dh"]), "auth": str(keys["auth"])},
            "device": (request.get(DEVICE) or {}).get("id", ""),
        },
    )
    return web.Response(text="ok")


async def open_note(request: web.Request) -> web.Response:
    """A tapped phone notification: mark it seen on the site and open its page."""
    note_id = int(request.match_info["id"])
    note = next(
        (n for n in await push_targets(note_id) if n["user_id"] == request[USER]),
        None,
    )
    await notes_hide(request[USER], note_id)
    raise web.HTTPFound(
        request.app[HOME] + (note["path"] if note and note["path"] else "profile")
    )
