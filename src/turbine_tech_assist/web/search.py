"""The one search page across fault codes, spare parts, Task Lists and the Library."""

import html
import re
from urllib.parse import quote

from aiohttp import web

from ..db import stat_add
from ..helpers import find_codes, find_parts, find_task_lists, page_path
from ..settings import SETTINGS
from ..store import DATA
from .core import ADMIN, HOME, MOST, let_us_know, respond, show_all
from .pages import PATHS, SVG


async def search(request: web.Request) -> web.Response:
    home = request.app[HOME]
    text = request.query.get("q", "").strip()[:100]
    only = request.query.get("only", "")
    words = [
        w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
        for w in re.findall(
            r"\w+", re.sub(r"\b([a-z]{1,3}) (\d+)\b", r"\1\2", text.lower())
        )
        if len(w) > 1
    ]
    finds = [
        re.compile(rf"(?<![a-z0-9]){re.escape(w)}(?!\d)", re.IGNORECASE) for w in words
    ]
    titled = [
        re.compile(
            f.pattern
            + (
                rf"|(?<![a-z0-9]){split[1]}[a-z]*\W.*?(?<![a-z0-9]){split[2]}(?!\d)"
                if (split := re.fullmatch(r"([a-z]+)(\d+)", w))
                else ""
            ),
            re.IGNORECASE,
        )
        for w, f in zip(words, finds)
    ]
    mark = (
        re.compile("|".join(f.pattern for f in finds), re.IGNORECASE) if finds else None
    )

    codes = DATA.codes
    exact = codes.get(text)
    by_number = find_codes(text, codes, limit=10) if text else []
    by_text = [
        c
        for c in codes.values()
        if finds
        and all(
            f.search(f"{c.get('advice') or ''} {c.get('parts') or ''}") for f in finds
        )
    ]
    found_codes = list(
        {
            c["code"]: c for c in ([exact] if exact else []) + by_number + by_text
        }.values()
    )[: MOST + 1]
    found_parts = find_parts(text, DATA.parts, limit=MOST + 1) if text else []
    every = DATA.task_lists
    found_lists = find_task_lists(text, limit=MOST + 1) if text else []
    clean = {
        n["id"]: re.sub(
            r"[*_]", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", n.get("body") or "")
        )
        for n in DATA.content
        if finds
        and all(
            t.search(n["title"]) or f.search(n.get("body") or "")
            for f, t in zip(finds, titled)
        )
    }
    lines = {
        i: [
            " ".join(line.lstrip("- ").split())
            for line in body.splitlines()
            if all(f.search(line) for f in finds)
        ]
        for i, body in clean.items()
    }
    found_pages = sorted(
        (n for n in DATA.content if n["id"] in clean),
        key=lambda n: (
            not all(t.search(n["title"]) for t in titled),
            not lines[n["id"]],
        ),
    )[: MOST + 1]
    if request.query.get("log"):
        if len(text) > 1:
            await stat_add(
                "search",
                " ".join(text.lower().split()),
                len(found_codes)
                + len(found_parts)
                + len(found_lists)
                + len(found_pages),
            )
        return web.Response(status=204)
    nodes = {n["id"]: n for n in DATA.content}
    trails = {}
    for n in found_pages:
        names: list[str] = []
        up = nodes.get(n["parent_id"])
        while up:
            names.insert(0, up["title"])
            up = nodes.get(up["parent_id"])
        trails[n["id"]] = " › ".join(["Library", *names])
    snippets = {}
    for key, full in [
        (
            c["code"],
            " ".join(
                filter(
                    None,
                    [
                        c.get("advice"),
                        f"Parts: {c['parts']}" if c.get("parts") else None,
                    ],
                )
            ),
        )
        for c in found_codes
    ] + [
        (f"library:{n['id']}", " ".join(clean[n["id"]].split()))
        for n in found_pages
        if not lines[n["id"]]
    ]:
        at = [hit.start() for f in finds if (hit := f.search(full))]
        start = max(0, min(at) - 40) if at else 0
        snippets[key] = (
            ("…" if start else "")
            + full[start : start + 140]
            + ("…" if len(full) > start + 140 else "")
        )
    for n in found_pages:
        if lines[n["id"]]:
            snippets[f"library:{n['id']}"] = "\n".join(lines[n["id"]][:3])

    groups = [
        (
            "library",
            "Library",
            [
                f"<a class='hit' href='{home}{page_path('library', n)}'><b>"
                + (
                    mark.sub(
                        lambda m: f"<mark>{m.group(0)}</mark>",
                        html.escape(n["title"]),
                    )
                    if mark
                    else html.escape(n["title"])
                )
                + f"</b><span class='muted'>{html.escape(trails[n['id']])}</span>"
                + (
                    "<span>"
                    + (
                        mark.sub(
                            lambda m: f"<mark>{m.group(0)}</mark>",
                            html.escape(snippets[f"library:{n['id']}"]),
                        )
                        if mark
                        else html.escape(snippets[f"library:{n['id']}"])
                    ).replace("\n", "<br>")
                    + "</span>"
                    if snippets[f"library:{n['id']}"]
                    else ""
                )
                + "</a>"
                for n in found_pages
            ],
        ),
        (
            "codes",
            "Fault Codes",
            [
                f"<a class='hit' href='{home}{page_path('codes', c)}'><b>"
                f"{html.escape(str(c['code']))}</b><span>"
                + (
                    mark.sub(
                        lambda m: f"<mark>{m.group(0)}</mark>",
                        html.escape(snippets[c["code"]]),
                    )
                    if mark
                    else html.escape(snippets[c["code"]])
                )
                + "</span></a>"
                for c in found_codes
            ],
        ),
        (
            "parts",
            "Spare Parts",
            [
                f"<a class='hit' href='{home}parts?q={quote(p['part_no'])}'><b>"
                + (
                    mark.sub(
                        lambda m: f"<mark>{m.group(0)}</mark>",
                        html.escape(p["description"]),
                    )
                    if mark
                    else html.escape(p["description"])
                )
                + f"</b><span>{html.escape(SETTINGS.part_no_label)} "
                f"{html.escape(p['part_no'])}"
                + (
                    f" · {html.escape(SETTINGS.location_label)} "
                    f"{html.escape(p['location'])}"
                    if p.get("location")
                    else ""
                )
                + "</span></a>"
                for p in found_parts
            ],
        ),
        (
            "task-lists",
            "Task Lists",
            [
                f"<a class='hit' href='{home}task-lists?q={n}'><b>{n}</b><span>"
                + (
                    mark.sub(
                        lambda m: f"<mark>{m.group(0)}</mark>",
                        html.escape(every[n]),
                    )
                    if mark
                    else html.escape(every[n])
                )
                + "</span></a>"
                for n in found_lists
            ],
        ),
    ]
    chips = "".join(
        f"<a class='chip{' on' if only == key else ''}' "
        f"href='{home}search?q={quote(text)}&amp;only={key}'>{label}"
        + (f" · {f'{MOST}+' if len(hits) > MOST else len(hits)}" if hits else "")
        + "</a>"
        for key, label, hits in [("", "All", []), *groups]
        if hits or key in ("", only)
    )
    shown = [(k, label, hits) for k, label, hits in groups if only in ("", k) and hits]
    results = (
        (f"<div class='chips'>{chips}</div>" if text else "")
        + "".join(
            f"<h2>{label}</h2>"
            + "".join(hits[: MOST if only == k else 10])
            + show_all(
                f"{home}search?q={quote(text)}&amp;only={k}",
                len(hits),
                MOST if only == k else 10,
                label,
            )
            for k, label, hits in shown
        )
        + (
            f"<div class='card'>Nothing matches <b>{html.escape(text)}</b>.</div>"
            if text and not shown
            else ""
        )
        + (
            (
                f"<a class='button' href='{home}add'>Add Entry</a>"
                if request[ADMIN]
                else let_us_know(
                    request,
                    "Can't find it?" if not shown else "Something missing?",
                    f"Can't find: {text}",
                    f"search?q={text}",
                )
            )
            if text and not exact
            else ""
        )
        + (
            "<p class='muted'>Search fault codes, spare parts, task lists and the "
            "library. "
            "Results appear as you type.</p>"
            if not text
            else ""
        )
    )
    if request.query.get("partial"):
        return web.Response(text=results, content_type="text/html")
    return respond(
        request,
        f"Search: {text}" if text else "Search",
        "<h1>Search</h1>"
        f"<form class='search' action='{home}search' role='search'>"
        + SVG.format(size=20, width=2, extra="", d=PATHS["search"])
        + f"<input id='q' type='search' name='q' value='{html.escape(text)}' "
        "aria-label='Search codes, parts, task lists and the library' "
        "placeholder='Codes, parts, task lists, library…' autocomplete='off' "
        "autofocus>"
        + (
            f"<input type='hidden' name='only' value='{html.escape(only)}'>"
            if only
            else ""
        )
        + "<button type='submit'>Search</button></form>"
        f"<div id='results' aria-live='polite'>{results}</div>"
        "<script>(function(){var q=document.getElementById('q'),r=document.getElementById"
        "('results'),t,s,n=0;function log(){clearTimeout(s);s=setTimeout(function(){"
        "var v=q.value.trim();if(v.length>1)fetch('search?log=1&q='+"
        "encodeURIComponent(v),{credentials:'same-origin'}).catch(function(){})},"
        "1500)}log();q.addEventListener('input',function(){clearTimeout(t);log();"
        "t=setTimeout(function(){var v=q.value.trim(),u='search?q='+"
        "encodeURIComponent(v),k=++n;fetch(u+'&partial=1',{credentials:'same-origin'})"
        ".then(function(x){return x.ok?x.text():null}).then(function(h){if(h!==null&&"
        "k===n){r.innerHTML=h;history.replaceState(null,'',u)}}).catch(function(){"
        "if(k===n)r.innerHTML=\"<div class='card note'>No signal. Search needs "
        "signal, but pages you've opened before still work.</div>\"})},"
        "200)})})()</script>",
    )
