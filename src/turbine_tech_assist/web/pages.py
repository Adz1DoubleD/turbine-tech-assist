"""The website's page layout, and its Markdown text shown as HTML."""

import html
import re

MARKDOWN = re.compile(
    r"\\([_*`\[\]])"
    r"|```(?:\w*\n)?(.+?)```"
    r"|`([^`\n]+)`"
    r"|\*([^*\n]+)\*"
    r"|_([^_\n]+)_"
    r"|\[([^\]\n]+)\]\((https?://[^)\s]+)\)",
    re.DOTALL,
)

ICON = (
    "<link rel='icon' href=\"data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' "
    "viewBox='0 0 100 100'><text y='.9em' font-size='90'>🛠</text></svg>\">"
)

FONTS = (
    "<link rel='preconnect' href='https://fonts.googleapis.com'>"
    "<link rel='preconnect' href='https://fonts.gstatic.com' crossorigin>"
    "<link rel='stylesheet' href='https://fonts.googleapis.com/css2?family=Inter:"
    "wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap'>"
)

THEME = (
    "<script>try{var t=localStorage.getItem('theme');"
    "if(t==='light'||t==='dark')document.documentElement.dataset.theme=t}catch(e){}"
    "function toggleTheme(){var d=document.documentElement,"
    "now=d.dataset.theme||(matchMedia('(prefers-color-scheme: dark)').matches?"
    "'dark':'light'),next=now==='dark'?'light':'dark';d.dataset.theme=next;"
    "try{localStorage.setItem('theme',next)}catch(e){}}</script>"
)

LIGHT = """
  --bg: #f3f5f7; --card: #ffffff; --text: #0e1726; --muted: #5b6675;
  --body: #2a3441; --line: #e2e7ec; --subtle: #e8ecf0; --tint: #e3f2f3;
  --accent: #0e7c86; --accent-fg: #0e7c86; --accent-text: #ffffff; --code: #edf0f3;
  --hl: #fdf1dd; --danger: #c62828;
  --shadow: 0 1px 2px rgba(14,23,38,.06), 0 4px 16px rgba(14,23,38,.05);
"""

DARK = """
  --bg: #0b1118; --card: #151d27; --text: #e8edf2; --muted: #9aa5b1;
  --body: #c9d2dc; --line: #243040; --subtle: #1f2935; --tint: #12343a;
  --accent: #0e7c86; --accent-fg: #4cc3cc; --accent-text: #ffffff; --code: #1f2935;
  --hl: #5a4012; --danger: #e05a5a; --shadow: none;
"""

STYLE = f"""
:root {{ color-scheme: light; {LIGHT} }}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme=light]) {{ color-scheme: dark; {DARK} }}
}}
:root[data-theme=dark] {{ color-scheme: dark; {DARK} }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.5 Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}}
header {{
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  max-width: 760px; margin: 0 auto; padding: 16px 16px 4px;
}}
header .brand {{
  display: flex; align-items: center; gap: 10px; color: var(--text);
  text-decoration: none; font: 700 18px/1.2 "Space Grotesk", Inter, sans-serif;
}}
header .logo {{
  width: 36px; height: 36px; border-radius: 10px; background: var(--accent);
  display: flex; align-items: center; justify-content: center; flex: none;
}}
header .tools {{ display: flex; align-items: center; gap: 8px; }}
header form {{ margin: 0; }}
header form button {{ white-space: nowrap; }}
.round {{
  width: 44px; height: 44px; padding: 0; border-radius: 22px; background: var(--subtle);
  color: var(--text); display: inline-flex; align-items: center; justify-content: center;
}}
:root .sun, :root[data-theme=dark] .moon {{ display: none; }}
:root[data-theme=dark] .sun {{ display: block; }}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme=light]) .moon {{ display: none; }}
  :root:not([data-theme=light]) .sun {{ display: block; }}
}}
main {{ max-width: 760px; margin: 0 auto; padding: 12px 16px 112px; }}
h1 {{
  font: 700 28px/1.2 "Space Grotesk", Inter, sans-serif; letter-spacing: -0.4px;
  margin: 8px 0 16px;
}}
h2 {{
  font-size: 13px; font-weight: 600; text-transform: uppercase; letter-spacing: .6px;
  margin: 24px 0 10px; color: var(--muted);
}}
a {{ color: var(--accent-fg); }}
.card {{
  background: var(--card); border-radius: 16px; padding: 16px 18px; margin: 0 0 12px;
  overflow-wrap: anywhere; color: var(--body); overflow-x: auto;
}}
.card b {{ color: var(--text); }}
.list {{
  list-style: none; padding: 0; margin: 0 0 12px; background: var(--card);
  border-radius: 16px; overflow: hidden;
}}
.list li + li {{ border-top: 1px solid var(--line); }}
.list a {{
  display: flex; align-items: center; min-height: 52px; padding: 12px 16px;
  color: var(--text); text-decoration: none; font-weight: 500;
}}
.list a::after {{ content: "›"; margin-left: auto; padding-left: 12px; color: var(--muted); font-size: 20px; }}
.tiles {{
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px;
  margin: 0 0 12px;
}}
@media (min-width: 600px) {{ .tiles {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }} }}
.tiles a {{
  background: var(--card); border-radius: 16px; padding: 16px; min-height: 104px;
  display: flex; flex-direction: column; gap: 10px; color: var(--text);
  text-decoration: none;
}}
.tiles svg {{ color: var(--accent-fg); }}
.tiles b {{ font-size: 15px; font-weight: 600; }}
.tiles span {{ font-size: 13px; color: var(--muted); }}
form.search {{
  display: flex; align-items: center; gap: 8px; margin: 0 0 12px; padding: 0 6px 0 16px;
  background: var(--card); border-radius: 14px; box-shadow: var(--shadow); min-height: 52px;
}}
input[type=search] {{
  flex: 1; min-width: 0; padding: 12px 0; font: inherit; color: var(--text);
  background: transparent; border: 0; outline: none;
}}
form.search button {{ padding: 8px 14px; }}
button {{
  padding: 11px 16px; font: 600 15px Inter, sans-serif; border: 0; border-radius: 12px;
  background: var(--accent); color: var(--accent-text); cursor: pointer; min-height: 44px;
}}
button.quiet {{ background: transparent; color: var(--muted); padding: 4px 8px; }}
a.button {{
  display: inline-flex; align-items: center; min-height: 44px; margin: 8px 8px 0 0;
  padding: 10px 16px; border-radius: 12px; background: var(--accent);
  color: var(--accent-text); text-decoration: none; font-weight: 600;
}}
a.button.quiet {{ background: var(--card); color: var(--accent-fg); }}
.muted {{ color: var(--muted); }}
.text {{ white-space: pre-wrap; }}
code, pre {{ background: var(--code); border-radius: 6px; font-size: .92em; color: var(--text); }}
code {{ padding: 1px 6px; }}
pre {{ padding: 10px; overflow-x: auto; white-space: pre-wrap; }}
img {{ max-width: 100%; height: auto; border-radius: 10px; display: block; }}
.files a.file {{ display: inline-block; margin: 4px 0; }}
.crumbs {{ font-size: .9rem; margin: 0 0 4px; color: var(--muted); }}
label {{ display: block; margin: 0 0 14px; color: var(--muted); font-size: .9rem; }}
label input, label textarea, label select {{
  display: block; width: 100%; margin-top: 6px; padding: 12px 14px; font: inherit;
  font-size: 16px; color: var(--text); background: var(--card);
  border: 1px solid var(--line); border-radius: 12px;
}}
label input[type=checkbox] {{ display: inline; width: auto; margin: 0 8px 0 0; }}
textarea {{ min-height: 140px; resize: vertical; }}
.note {{ background: var(--tint); color: var(--text); }}
.actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 8px 0; }}
.actions form {{ margin: 0; }}
.actions a.button {{ margin: 0; }}
button.danger, a.button.danger {{ background: var(--danger); color: #fff; }}
.table {{ overflow-x: auto; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ text-align: left; padding: 8px; border-bottom: 1px solid var(--line); vertical-align: top; }}
th {{ color: var(--muted); font-weight: 600; }}
tr:last-child td {{ border-bottom: 0; }}
a.hit {{
  display: flex; flex-direction: column; gap: 4px; margin: 0 0 10px; padding: 14px 16px;
  background: var(--card); border-radius: 16px; color: var(--text); text-decoration: none;
}}
a.hit b {{ font: 700 17px/1.3 "Space Grotesk", Inter, sans-serif; }}
a.hit span {{ font-size: 14px; line-height: 20px; color: var(--body); }}
mark {{ background: var(--hl); color: var(--text); border-radius: 3px; padding: 0 2px; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 8px; }}
a.chip {{
  display: inline-flex; align-items: center; min-height: 36px; padding: 0 14px;
  border-radius: 18px; border: 1px solid var(--line); background: var(--card);
  color: var(--text); text-decoration: none; font-size: 14px; font-weight: 500;
}}
a.chip.on {{ background: var(--text); color: var(--bg); border-color: var(--text); font-weight: 600; }}
nav.bar {{
  position: fixed; left: 0; right: 0; bottom: 0; background: var(--card);
  border-top: 1px solid var(--line); padding: 6px 8px calc(6px + env(safe-area-inset-bottom));
}}
nav.bar div {{
  max-width: 760px; margin: 0 auto; display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}}
nav.bar a {{
  display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 0;
  color: var(--muted); text-decoration: none; font-size: 12px; font-weight: 500;
}}
nav.bar a.on {{ color: var(--accent-fg); font-weight: 600; }}
"""

SVG = (
    "<svg width='{size}' height='{size}' viewBox='0 0 24 24' fill='none' "
    "stroke='currentColor' stroke-width='{width}' stroke-linecap='round' "
    "stroke-linejoin='round' aria-hidden='true'{extra}><path d='{d}'/></svg>"
)

PATHS = {
    "turbine": "M12 8.4V2.5 M13.4 10.8l5.2 3 M10.6 10.8l-5.2 3 M12 11.6V22 M9 22h6 "
    "M10.4 10a1.6 1.6 0 103.2 0 1.6 1.6 0 10-3.2 0",
    "home": "M3 11l9-7 9 7 M5 10v10h14V10",
    "search": "M11 4a7 7 0 100 14 7 7 0 100-14z M20 20l-3.5-3.5",
    "code": "M12 3l9 16H3z M12 10v4 M12 17h.01",
    "part": "M21 8l-9-5-9 5 9 5z M3 8v8l9 5 9-5V8 M12 13v8",
    "list": "M9 6h11 M9 12h11 M9 18h11 M4 6h.01 M4 12h.01 M4 18h.01",
    "board": "M6 4h12a2 2 0 012 2v12a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2z "
    "M9 4v16 M13 9h4 M13 13h4",
    "wtg": "M12 7.6V3 M13.2 9.7l4 2.3 M10.8 9.7l-4 2.3 M12 10.4V21 "
    "M10.6 9a1.4 1.4 0 102.8 0 1.4 1.4 0 10-2.8 0",
    "weather": "M7 18a4 4 0 010-8 5 5 0 019.6-1.5A3.5 3.5 0 1117 18z",
    "moon": "M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z",
    "sun": "M12 8a4 4 0 100 8 4 4 0 100-8z M12 2v2 M12 20v2 M4.9 4.9l1.4 1.4 "
    "M17.7 17.7l1.4 1.4 M2 12h2 M20 12h2 M4.9 19.1l1.4-1.4 M17.7 6.3l1.4-1.4",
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
    title: str, body: str, home: str, name: str, token: str = "", path: str = ""
) -> str:
    """A whole page: the header with the light/dark switch and, when signed in,
    Log out and the bottom bar."""
    logout = (
        f"<form method='post' action='{home}logout'>"
        f"<input type='hidden' name='csrf' value='{token}'>"
        "<button class='quiet' type='submit'>Log out</button></form>"
        if token
        else ""
    )
    section = path[len(home) :].split("/", 1)[0] if path.startswith(home) else ""
    bar = (
        "<nav class='bar' aria-label='Main'><div>"
        + "".join(
            f"<a href='{home}{href}'{' class=on' if section == href else ''}>"
            f"{SVG.format(size=24, width=2, extra='', d=PATHS[kind])}{label}</a>"
            for href, kind, label in (
                ("", "home", "Home"),
                ("search", "search", "Search"),
                ("task-lists", "list", "Task Lists"),
            )
        )
        + "</div></nav>"
        if token
        else ""
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1, "
        "viewport-fit=cover'>"
        f"<title>{html.escape(title)}</title>{ICON}{FONTS}{THEME}"
        f"<link rel='manifest' href='{home}manifest.webmanifest'>"
        "<meta name='theme-color' content='#0e7c86'>"
        f"<link rel='apple-touch-icon' href='{home}apple-touch-icon.png'>"
        "<meta name='mobile-web-app-capable' content='yes'>"
        "<meta name='apple-mobile-web-app-capable' content='yes'>"
        "<meta name='apple-mobile-web-app-title' content='Turbine'>"
        "<script>if('serviceWorker' in navigator)navigator.serviceWorker"
        f".register('{home}sw.js').catch(function(){{}})</script>"
        f"<style>{STYLE}</style></head><body>"
        f"<header><a class='brand' href='{home}'><span class='logo'>"
        + SVG.format(size=22, width=1.8, extra=" style=color:#fff", d=PATHS["turbine"])
        + f"</span>{html.escape(name)}</a><div class='tools'>"
        "<button class='round' type='button' onclick='toggleTheme()' "
        "aria-label='Switch light or dark mode'>"
        + SVG.format(size=20, width=2, extra=" class=moon", d=PATHS["moon"])
        + SVG.format(size=20, width=2, extra=" class=sun", d=PATHS["sun"])
        + f"</button>{logout}</div></header>"
        f"<main>{body}</main>{bar}</body></html>"
    )
