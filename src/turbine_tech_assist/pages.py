"""The website's page layout, and its Markdown text shown as HTML."""

import html
import re

from .confirm import CONFIRM_SCRIPT
from .icons import PATHS, SVG
from .loading import LOADING
from .style import FONTS, STYLE, THEME

MARKDOWN = re.compile(
    r"\\([_*`\[\]])"
    r"|```(?:\w*\n)?(.+?)```"
    r"|`([^`\n]+)`"
    r"|\*([^*\n]+)\*"
    r"|_([^_\n]+)_"
    r"|\[([^\]\n]+)\]\((https?://[^)\s]+)\)",
    re.DOTALL,
)

DESCRIPTION = (
    "Fault codes, spare parts, task lists, a turbine map, IO boards, offshore "
    "weather and tides, and a library of guides, for wind turbine technicians."
)
NOTE = re.compile("<div class='card note'>(✅|❌|⏳|⚠️?|ℹ️?|🗑️?|✉️?) *")
NOTE_KINDS = {
    "✅": ("good", "M5 12l5 5 9-10"),
    "🗑": ("good", "M5 12l5 5 9-10"),
    "✉": ("good", "M4 6h16v12H4z M4 7l8 6 8-6"),
    "❌": ("bad", "M12 3a9 9 0 100 18 9 9 0 100-18z M15 9l-6 6 M9 9l6 6"),
    "⚠": ("warn", "M12 3l9 16H3z M12 10v4 M12 17h.01"),
    "ℹ": ("info", "M12 3a9 9 0 100 18 9 9 0 100-18z M12 11v5 M12 8h.01"),
    "⏳": ("info", "M12 3a9 9 0 100 18 9 9 0 100-18z M12 7v5l3 2"),
}


def markdown(text: str | None) -> str:
    """Turn the Markdown text (*bold*, _italic_, `code`, links) into safe HTML."""
    text = text or ""
    out = []
    last = 0
    for m in MARKDOWN.finditer(text):
        out.append(html.escape(text[last : m.start()]))
        escaped, pre, code, bold, italic, label, url = m.groups()
        if escaped:
            out.append(html.escape(escaped))
        elif pre is not None:
            out.append(f"<pre>{html.escape(pre)}</pre>")
        elif code is not None:
            out.append(f"<code>{html.escape(code)}</code>")
        elif bold is not None:
            out.append(f"<b>{html.escape(bold)}</b>")
        elif italic is not None:
            out.append(f"<i>{html.escape(italic)}</i>")
        else:
            out.append(
                f'<a href="{html.escape(url)}" rel="noopener noreferrer">'
                f"{html.escape(label)}</a>"
            )
        last = m.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


def page(
    title: str,
    body: str,
    home: str,
    name: str,
    token: str = "",
    path: str = "",
    admin: bool = False,
    waiting: int = 0,
    notes: int = 0,
    push: str = "",
    finger: bool = False,
) -> str:
    """A whole page: the header with the light/dark switch and, when signed in,
    the Profile button and the bottom bar. waiting is how many requests and
    unread feedback the owner has, shown on the Admin tab; notes is how many of
    the person's own notifications are new, shown on the Profile button; push is
    the key phones sign up for notifications with, when the site sends them."""
    body = NOTE.sub(
        lambda m: (
            f"<div class='card note {NOTE_KINDS[m[1][0]][0]}'>"
            + SVG.format(
                size=20, width=2, extra=" class=icon", d=NOTE_KINDS[m[1][0]][1]
            )
        ),
        body,
    )
    section = path[len(home) :].split("/", 1)[0] if path.startswith(home) else ""
    if section in (
        "requests",
        "import",
        "export",
        "vessels",
        "tidal",
        "invite",
    ):
        section = "admin"
    links = [
        ("", "home", "Home"),
        ("search", "search", "Search"),
        ("add", "plus", "Add"),
    ] + (
        [
            (
                "admin",
                "shield",
                "Admin"
                + (
                    f"<span class='badge' aria-label='{waiting} waiting'>{waiting}"
                    "</span>"
                    if waiting
                    else ""
                ),
            )
        ]
        if admin
        else []
    )
    bar = (
        "<nav class='bar' aria-label='Main'><div>"
        + "".join(
            f"<a href='{home}{href}'{' class=on' if section == href else ''}>"
            f"{SVG.format(size=24, width=2, extra='', d=PATHS[kind])}{label}</a>"
            for href, kind, label in links
        )
        + "</div></nav>"
        if token
        else ""
    )
    top = (
        "<nav class='top' aria-label='Main'>"
        + "".join(
            f"<a href='{home}{href}'{' class=on' if section == href else ''}>{label}</a>"
            for href, kind, label in links
        )
        + "</nav>"
        if token
        else ""
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1, "
        "viewport-fit=cover'>"
        f"<title>{html.escape(title)}</title>"
        f"<meta name='description' content='{DESCRIPTION}'>"
        f"<meta property='og:title' content='{html.escape(name, quote=True)}'>"
        f"<meta property='og:description' content='{DESCRIPTION}'>"
        f"<meta property='og:site_name' content='{html.escape(name, quote=True)}'>"
        "<meta property='og:type' content='website'>"
        f"<link rel='icon' type='image/png' href='{home}icon-192.png'>{FONTS}{THEME}"
        f"<link rel='manifest' href='{home}manifest.webmanifest'>"
        "<meta name='theme-color' content='#0e7c86'>"
        f"<link rel='apple-touch-icon' href='{home}apple-touch-icon.png'>"
        "<meta name='mobile-web-app-capable' content='yes'>"
        "<meta name='apple-mobile-web-app-capable' content='yes'>"
        "<meta name='apple-mobile-web-app-title' content='Turbine'>"
        "<script>if('serviceWorker' in navigator)navigator.serviceWorker"
        f".register('{home}sw.js').catch(function(){{}})</script>"
        + CONFIRM_SCRIPT
        + f"<style>{STYLE}</style></head><body>"
        "<div id='offline' class='offline' hidden></div>"
        f"<header><a class='brand' href='{home}'><span class='logo'>"
        + SVG.format(size=22, width=1.8, extra=" style=color:#fff", d=PATHS["turbine"])
        + f"</span>{html.escape(name)}</a>{top}<div class='tools'>"
        "<button id='install' class='pill' type='button' hidden>"
        + SVG.format(size=15, width=2.2, extra="", d=PATHS["install"])
        + "Install</button>"
        + (
            f"<a class='round' href='{home}profile' aria-label='Profile'>"
            + SVG.format(size=20, width=2, extra="", d=PATHS["person"])
            + (
                f"<span class='badge' aria-label='{notes} new'>{notes}</span>"
                if notes
                else ""
            )
            + "</a>"
            if token
            else "<button class='round' type='button' onclick='toggleTheme()' "
            "aria-label='Switch light or dark mode'>"
            + SVG.format(size=20, width=2, extra=" class=moon", d=PATHS["moon"])
            + SVG.format(size=20, width=2, extra=" class=sun", d=PATHS["sun"])
            + "</button>"
        )
        + "</div></header>"
        + "<div id='install-tip' class='tip' hidden>Tap Share (the square with an arrow), then "
        "<b>Add to Home Screen</b>.<button type='button' class='close' "
        "aria-label='Close'>✕</button></div>"
        + (
            f"<script src='{home}push.js' data-key='{push}' data-token='{token}' data-home='{home}' data-finger='{'1' if finger else ''}' defer></script>"
            if token
            else ""
        )
        + "<script>(function(){var b=document.getElementById('install'),"
        "tip=document.getElementById('install-tip'),wait;"
        "if(matchMedia('(display-mode: standalone)').matches||navigator.standalone)"
        "return;var ios=/iPhone|iPad|iPod/.test(navigator.userAgent);"
        "function keep(on){try{on?localStorage.setItem('can-install','1'):"
        "localStorage.removeItem('can-install')}catch(x){}}"
        "try{b.hidden=!ios&&!localStorage.getItem('can-install')}catch(x){b.hidden=!ios}"
        "addEventListener('beforeinstallprompt',function(e){e.preventDefault();"
        "wait=e;b.hidden=false;keep(1)});setTimeout(function(){if(!wait&&!ios){"
        "b.hidden=true;keep(0)}},5000);b.onclick=function(){if(!wait){if(ios){"
        "tip.style.top="
        "b.closest('header').getBoundingClientRect().bottom+8+'px';tip.hidden="
        "!tip.hidden}return}wait.prompt();wait.userChoice.then(function(c){"
        "if(c.outcome==='accepted')b.hidden=true})};tip.onclick=function(){"
        "tip.hidden=true};addEventListener('appinstalled',function(){"
        "b.hidden=true;keep(0)})})();(function(){var o=document.getElementById('offline'),"
        "s=document.body.hasAttribute('data-saved');function f(){o.textContent="
        "'No signal. Showing a saved copy. Tap to retry.';o.hidden=navigator.onLine"
        "&&!s}f();o.onclick=function(){location.reload()};"
        "addEventListener('offline',f);addEventListener('online',function(){"
        "if(s)location.reload();else f()});document.addEventListener('submit',"
        "function(e){if(!navigator.onLine){e.preventDefault();o.textContent="
        "'No signal, so that wasn’t sent. Try again when you have signal.';"
        "o.hidden=false}})})()</script>"
        f"<main>{body}</main>{bar}{LOADING}"
        "<script>function fieldNote(f){var w=f.closest('label')||f.closest('form'),n=w.nextElementSibling;return n&&n.classList.contains('field-error')?n:null}document.addEventListener('invalid',function(e){e.preventDefault();var f=e.target,n=fieldNote(f);if(!n){n=document.createElement('p');n.className='field-error';(f.closest('label')||f.closest('form')).after(n)}n.textContent=f.validationMessage;f.classList.add('bad');if(f.form&&f===f.form.querySelector(':invalid'))f.focus()},true);document.addEventListener('input',function(e){var f=e.target,n;if(f.classList&&f.classList.contains('bad')&&f.checkValidity()){f.classList.remove('bad');n=fieldNote(f);if(n)n.remove()}});document.addEventListener('submit',function(e){var t=e.target;if(e.defaultPrevented||t.method!=='post')return;if(t.dataset.sent){e.preventDefault();return}t.dataset.sent=1;try{sessionStorage.setItem('sent:'+location.pathname+location.search,1)}catch(x){}"
        "if(e.target.hasAttribute('data-keep-place'))try{sessionStorage.setItem("
        "'place',JSON.stringify({y:scrollY,open:[].map.call(document."
        "querySelectorAll('.notice details[open]'),function(d){"
        "return d.parentNode.id})}))}catch(x){}});try{var p=JSON.parse("
        "sessionStorage.getItem('place')||'null');if(p){sessionStorage.removeItem("
        "'place');p.open.forEach(function(i){var c=document.getElementById(i);"
        "if(c)c.querySelector('details').open=true});scrollTo(0,p.y)}}"
        "catch(x){}(function(){var here=location.pathname+location.search,k='sent:'+here,n=performance.getEntriesByType('navigation')[0],s=sessionStorage;function skip(){try{if(s.getItem(k)&&document.querySelector('form[method=post]')||s.getItem('skip')&&(s.getItem('landed')===here||document.querySelector('[data-gone]'))){s.setItem('skip',1);history.back();return true}s.removeItem('skip')}catch(x){}}"
        "try{if(n&&n.type==='navigate'){s.removeItem(k);s.removeItem('skip');s.setItem('landed',here)}}catch(x){}if(n&&n.type==='back_forward')skip();addEventListener('pageshow',function(e){if(e.persisted&&!skip()&&navigator.onLine)location.reload()})})()</script></body></html>"
    )
