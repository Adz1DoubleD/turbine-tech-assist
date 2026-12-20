"""The website's page layout, and its Markdown text shown as HTML."""

import html
import re

from weather_assist import STYLE as WEATHER_STYLE

from .confirm import CONFIRM_SCRIPT
from .loading import LOADING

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
    "try{localStorage.setItem('theme',next)}catch(e){}}"
    "function setTheme(v){var d=document.documentElement;"
    "if(v==='auto')delete d.dataset.theme;else d.dataset.theme=v;"
    "try{v==='auto'?localStorage.removeItem('theme'):localStorage.setItem('theme',v)"
    "}catch(e){}document.querySelectorAll('[data-pick]').forEach(function(b){"
    "b.setAttribute('aria-pressed',b.dataset.pick===v)})}</script>"
)

LIGHT = """
  --bg: #f4f6f8; --card: #ffffff; --text: #0e1726; --muted: #5b6675;
  --body: #2a3441; --line: #dde3ea; --subtle: #eaeef2; --tint: #e3f2f3; --edge: 0 0 0 1px #dde3ea, 0 1px 2px rgba(14,23,38,.05); --hover: rgb(14 23 38 / .05); --press: rgb(14 23 38 / .1); --quiet: #ffffff;
  --accent: #0e7c86; --accent-fg: #0e7c86; --accent-text: #ffffff; --code: #edf0f3;
  --hl: #fdf1dd; --danger: #c62828; --good: #2e7d32; --warn: #b26a00; --tiles: none;
  --shadow: 0 1px 2px rgba(14,23,38,.08), 0 4px 16px rgba(14,23,38,.06);
"""

DARK = """
  --bg: #0b1118; --card: #151d27; --text: #e8edf2; --muted: #9aa5b1;
  --body: #c9d2dc; --line: #243040; --subtle: #1f2935; --tint: #12343a; --edge: none; --hover: rgb(255 255 255 / .06); --press: rgb(255 255 255 / .12); --quiet: #1f2935;
  --accent: #0e7c86; --accent-fg: #4cc3cc; --accent-text: #ffffff; --code: #1f2935;
  --hl: #5a4012; --danger: #e05a5a; --good: #5cb860; --warn: #e3a33b;
  --shadow: none; --tiles: invert(1) hue-rotate(180deg) brightness(.85) contrast(.9);
"""

STYLE = f"""
:root {{ color-scheme: light; {LIGHT} }}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme=light]) {{ color-scheme: dark; {DARK} }}
}}
:root[data-theme=dark] {{ color-scheme: dark; {DARK} }}
* {{ box-sizing: border-box; }}
[id] {{ scroll-margin-top: 84px; }}
body {{
  margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.5 Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}}
header {{
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  position: sticky; top: 0; z-index: 20; background: var(--bg);
  padding: 12px max(16px, calc((100% - 728px) / 2)); border-bottom: 1px solid var(--line);
}}
header .brand {{
  display: flex; align-items: center; gap: 10px; color: var(--text);
  text-decoration: none; font: 700 18px/1.2 "Space Grotesk", Inter, sans-serif;
  margin: -6px; padding: 6px 12px 6px 6px; border-radius: 14px;
}}
header .logo {{
  width: 36px; height: 36px; border-radius: 10px; background: var(--accent);
  display: flex; align-items: center; justify-content: center; flex: none;
}}
header .tools {{ display: flex; align-items: center; gap: 8px; }}
.pill {{
  display: inline-flex; align-items: center; gap: 4px; padding: 0 10px; min-height: 36px;
  border-radius: 18px; font-size: 13px;
}}
[hidden] {{ display: none !important; }}
.offline {{
  position: sticky; top: 0; z-index: 30; padding: 10px 16px; text-align: center;
  font-size: 14px; font-weight: 600; background: var(--tint); color: var(--text);
  cursor: pointer;
}}
.tip {{
  position: fixed; right: 12px; left: 12px; max-width: 360px; margin-left: auto;
  z-index: 20; padding: 14px 52px 14px 16px; border-radius: 14px; background: var(--card);
  color: var(--text); box-shadow: var(--shadow);
}}
a.round {{ text-decoration: none; }}
.tip .close {{ position: absolute; top: 6px; right: 6px; }}
.notice {{ position: relative; border-left: 4px solid var(--accent-fg); }}
.notice.info {{ border-left-color: var(--muted); }}
.heading {{ display: flex; align-items: center; justify-content: space-between; }}
.heading form, .notice > form, .notice .change .buttons form {{ margin: 0; }}
.notice > details > summary {{ padding-right: 72px; }}
.notice .close {{ position: absolute; top: 8px; right: 8px; }}
.notice .change {{ display: flex; align-items: flex-start; gap: 8px; margin: 0; padding: 12px 0; }}
.notice .change > div:first-child {{ flex: 1; min-width: 0; }}
.notice .change .buttons {{ display: flex; gap: 6px; flex: none; margin: -6px -8px 0 0; }}
.notice .change + .change {{ border-top: 1px solid var(--line); }}
.notice .change .body {{ display: block; white-space: pre-line; margin: 4px 0; }}
.notice .change .muted {{ display: block; font-size: 14px; }}
body[data-saved] .badge {{ display: none; }}
.logout {{ margin: 24px 0; }}
.logout button {{ width: 100%; }}
.picks {{ display: flex; gap: 6px; padding: 6px; }}
.picks button {{
  flex: 1; background: transparent; color: var(--muted); min-height: 40px;
}}
.picks button[aria-pressed=true] {{ background: var(--accent); color: var(--accent-text); }}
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
.card > p:first-child {{ margin-top: 0; }}
.card > p:last-child {{ margin-bottom: 0; }}
.list {{
  list-style: none; padding: 0; margin: 0 0 12px; background: var(--card);
  border-radius: 16px; overflow: hidden;
}}
.list li + li {{ border-top: 1px solid var(--line); }} .list li > * > .muted {{ flex: none; padding-left: 12px; white-space: nowrap; }}
.list a:not(.button), .list .gone {{
  display: flex; align-items: center; min-height: 52px; padding: 12px 16px;
  color: var(--text); text-decoration: none; font-weight: 500;
}}
.list .sub {{ display: block; margin-top: 2px; font-size: 14px; font-weight: 400; color: var(--muted); }}
.list a:not(.button)::after {{ content: "›"; margin-left: auto; padding-left: 12px; color: var(--muted); font-size: 20px; }}
ul.plain {{ list-style: none; margin: 0; padding: 0; }}
ul.plain li + li {{ margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--line); }}
.tiles {{
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px;
  margin: 0 0 12px;
}}
@media (min-width: 600px) {{ .tiles {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }} .tiles a:last-child:nth-child(odd) {{ grid-column: 1 / -1; }}
.tiles a {{
  background: var(--card); border-radius: 16px; padding: 16px; min-height: 104px;
  display: flex; flex-direction: column; gap: 10px; color: var(--text);
  text-decoration: none;
}}
.tiles svg {{ color: var(--accent-fg); }}
.live-map {{ padding: 0; overflow: hidden; }}
.live-map iframe {{ display: block; width: 100%; height: 70vh; min-height: 360px; border: 0; }}
:root[data-theme=dark] .live-map iframe {{ filter: invert(.9) hue-rotate(180deg); }}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme=light]) .live-map iframe {{ filter: invert(.9) hue-rotate(180deg); }}
}}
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
button, a.button {{
  display: inline-flex; align-items: center; justify-content: center; gap: 6px; min-height: 44px;
  padding: 10px 16px; font: 600 15px Inter, sans-serif; border: 0; border-radius: 12px;
  background: var(--accent); color: var(--accent-text); text-decoration: none; cursor: pointer;
}}
a.button {{ margin: 8px 8px 0 0; }} :is(button, a.button).quiet {{ background: var(--quiet); color: var(--accent-fg); box-shadow: var(--edge); }} :is(button, a.button).danger {{ background: var(--danger); color: #fff; }} :is(button, a.button).small, form.search button, .notice .change button {{ min-height: 36px; padding: 6px 14px; font-size: 14px; }} button.close {{ min-height: 36px; padding: 4px 10px; background: transparent; color: var(--muted); }}
:is(button, a.button, .chip, .list a, .tiles a, .round, .back, nav.top a, header .brand) {{ -webkit-tap-highlight-color: transparent; }} :is(button, a.button, .chip, .list a, .tiles a, .round, .back, nav.top a, header .brand):active {{ background-image: linear-gradient(var(--press), var(--press)); }} @media (hover: hover) {{ :is(button, a.button, .chip, .list a, .tiles a, .round, .back, nav.top a, header .brand):hover {{ background-image: linear-gradient(var(--hover), var(--hover)); }} }} .card, .list, .tiles a, a.hit {{ box-shadow: var(--edge); }}
.card.split {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; }}
.card.split a.button {{ margin: 0; white-space: nowrap; }}
.muted {{ color: var(--muted); }}
.history {{ margin: 10px 0 0; font-size: 13px; }}
{WEATHER_STYLE}
.site-map {{
  margin: 12px 0 0; padding: 10px; background: var(--card); border-radius: 16px;
  box-shadow: var(--shadow);
}}
#site-map {{
  height: 60vh; min-height: 320px; max-height: 640px; border-radius: 12px;
  background: var(--subtle); z-index: 0;
}}
.leaflet-tile-pane {{ filter: var(--tiles); }}
.leaflet-container {{ font: inherit; }}
.site-map .source {{ flex-basis: 100%; font-size: 12px; }}
.site-map figcaption {{
  display: flex; flex-wrap: wrap; gap: 6px 16px; padding: 8px 4px 0;
  color: var(--muted); font-size: 13px;
}}
.swatch {{
  display: inline-block; width: 11px; height: 11px; margin-right: 6px;
  border-radius: 50%; vertical-align: -1px;
}}
.swatch.wtg {{ background: var(--muted); }}
.swatch.tidal {{ background: var(--accent-fg); }}
.swatch.oss {{ background: var(--text); }}
.swatch.here {{ background: var(--danger); }}
#site-map.wide .farm-label {{ display: none; }}
.swatch.cable {{ height: 3px; border-radius: 2px; vertical-align: 3px; background: var(--warn); }}
.swatch.corridor {{ border-radius: 2px; background: var(--warn); opacity: .35; }}
.layers {{ display: flex; flex-wrap: wrap; gap: 8px; padding: 10px 4px 0; }}
.leaflet-tooltip.wtg-label {{
  padding: 0 2px; background: none; border: 0; box-shadow: none;
  color: var(--text); font-size: 11px; font-weight: 600;
  text-shadow: 0 0 3px var(--bg), 0 0 3px var(--bg), 0 0 2px var(--bg);
}}
.leaflet-tooltip.wtg-label::before, .leaflet-tooltip.farm-label::before {{ display: none; }}
.leaflet-tooltip.farm-label {{
  padding: 0; background: none; border: 0; box-shadow: none; color: var(--muted);
  font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em;
  text-shadow: 0 0 3px var(--bg), 0 0 3px var(--bg);
}}
.leaflet-tooltip.wtg-label.here {{ font-size: 13px; color: var(--danger); }}
#site-map.far .wtg-label:not(.here) {{ display: none; }}
.text {{ white-space: pre-wrap; }}
.sheet section + section {{ margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line); }} .sheet section:has(> h2:only-child) + section {{ margin-top: 6px; padding-top: 0; border-top: 0; }}
.sheet h3 {{ margin: 0 0 4px; font-size: 1rem; }}
.sheet h2 {{ margin: 0; font-size: 1.1rem; color: var(--accent-fg); text-transform: none; letter-spacing: 0; }}
.sheet h3 b, .sheet h2 b {{ font-weight: inherit; }}
.sheet ul {{ margin: 0; padding-left: 20px; color: var(--body); }}
.sheet li {{ margin: 2px 0; }}
.sheet li::marker {{ color: var(--muted); }}
code, pre {{ background: var(--code); border-radius: 6px; font-size: .92em; color: var(--text); }}
code {{ padding: 1px 6px; }}
pre {{ padding: 10px; overflow-x: auto; white-space: pre-wrap; }}
img {{ max-width: 100%; height: auto; border-radius: 10px; display: block; }}
.files a.file {{ display: inline-block; margin: 4px 0; }}
.back {{
  display: inline-flex; align-items: center; gap: 2px; min-height: 36px; margin: 0 0 2px -6px;
  padding: 0 8px 0 2px; border-radius: 8px; color: var(--accent-fg); text-decoration: none;
  font-size: .95rem; font-weight: 500;
}}
label {{ display: block; margin: 0 0 14px; color: var(--muted); font-size: .9rem; }}
label input, label textarea, label select {{
  display: block; width: 100%; margin-top: 6px; padding: 12px 14px; font: inherit;
  font-size: 16px; color: var(--text); background: var(--card);
  border: 1px solid var(--line); border-radius: 12px;
}}
label input[type=checkbox], label input[type=radio] {{ appearance: none; -webkit-appearance: none; display: inline-block; width: 20px; height: 20px; margin: 0 10px 0 0; padding: 0; vertical-align: -4px; border: 1.5px solid var(--muted); border-radius: 6px; background: var(--card) center / 14px no-repeat; cursor: pointer; }} label input[type=radio] {{ border-radius: 50%; }} label input:checked {{ background-color: var(--accent); border-color: var(--accent); }} label input[type=checkbox]:checked {{ background-image: url("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'><path d='M3 8.5l3 3 7-7' fill='none' stroke='white' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'/></svg>"); }} label input[type=radio]:checked {{ box-shadow: inset 0 0 0 4px var(--card); }} .field-error {{ margin: -8px 0 14px; color: var(--danger); font-size: 14px; }} label :is(input, textarea, select) {{ transition: border-color .15s, box-shadow .15s; }} @media (hover: hover) {{ label :is(input, textarea, select):hover {{ border-color: var(--muted); }} }} label :is(input, textarea, select):focus-visible, label :is(input, textarea, select):focus {{ outline: none; border-color: var(--accent-fg); box-shadow: 0 0 0 3px var(--tint); }} form.search:focus-within {{ box-shadow: 0 0 0 2px var(--accent-fg); }} label :is(input, textarea, select).bad {{ border-color: var(--danger); }} form.search:has(.bad) {{ box-shadow: 0 0 0 2px var(--danger); }} label select {{ appearance: none; -webkit-appearance: none; padding-right: 42px; cursor: pointer; }} label:has(> select) {{ position: relative; }} label:has(> select)::after {{ content: ''; position: absolute; right: 18px; bottom: 22px; width: 8px; height: 8px; border: solid var(--muted); border-width: 0 2px 2px 0; transform: rotate(45deg); pointer-events: none; }} label select option {{ background: var(--card); color: var(--text); }} @supports (appearance: base-select) {{ label select, label select::picker(select) {{ appearance: base-select; }} label select::picker-icon {{ display: none; }} label select::picker(select) {{ margin-top: 6px; padding: 6px; border: 1px solid var(--line); border-radius: 12px; background: var(--card); box-shadow: 0 8px 24px rgb(0 0 0 / .25); scrollbar-width: thin; scrollbar-color: var(--line) transparent; }} label select option {{ padding: 10px 12px; border-radius: 8px; }} label select option:hover, label select option:checked {{ background: var(--subtle); }} label select option::checkmark {{ display: none; }} }}
textarea {{ min-height: 140px; resize: vertical; }}
label input[type=file] {{
  padding: 10px; border-style: dashed; color: var(--muted); font-size: 14px; cursor: pointer;
}}
input[type=file]::file-selector-button {{
  margin-right: 12px; padding: 8px 14px; border: 0; border-radius: 10px;
  background: var(--subtle); color: var(--text); font: inherit; font-weight: 600; cursor: pointer;
}}
.hint {{ margin: -8px 0 16px; color: var(--muted); font-size: 13px; line-height: 2; }}
.hint code {{ margin-right: 4px; font-size: 12px; white-space: nowrap; }}
form:has(input[name=kind][value=folder]:checked) .page-only {{ display: none; }}
.note {{ background: var(--tint); color: var(--text); }}
.note.good, .note.bad, .note.warn, .note.info {{ position: relative; padding-left: 44px; border-left: 4px solid; }}
.note .icon {{ position: absolute; left: 14px; top: 16px; }}
.note.good {{ border-left-color: var(--good); }} .note.good .icon {{ color: var(--good); }}
.note.bad {{ border-left-color: var(--muted); }} .note.bad .icon {{ color: var(--muted); }}
.note.warn {{ border-left-color: var(--warn); }} .note.warn .icon {{ color: var(--warn); }}
.note.info {{ border-left-color: var(--accent-fg); }} .note.info .icon {{ color: var(--accent-fg); }}
.note:has(> .close) {{ position: relative; padding-right: 52px; }}
.note > .close {{ position: absolute; top: 6px; right: 6px; }}
nav.bar .badge {{ position: absolute; top: 2px; left: calc(50% + 6px); margin: 0; }}
details.thread > summary .gist {{ display: block; font-weight: 400; margin: 6px 0 2px; }}
details.thread > summary .muted {{ display: block; font-weight: 400; font-size: 14px; }}
details.thread > summary .new {{ color: var(--accent-fg); }}
details.thread[open] > summary {{ padding-bottom: 10px; border-bottom: 1px solid var(--line); }}
details.thread[open] > summary .gist, details.thread[open] > summary .muted {{ display: none; }}
.actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 8px 0; }} .list .actions {{ min-height: 52px; padding: 6px 16px; margin: 0; }} .list li.under .actions {{ padding-left: 32px; }} .card .text + .text {{ margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line); }}
.task-lists .row {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 6px 0; }}
.task-lists .row + .row {{ border-top: 1px solid var(--line); }}
.task-lists .remove {{ display: none; color: var(--danger); font-weight: 600; text-decoration: none; white-space: nowrap; }}
.task-lists.editing .remove {{ display: inline; }}
.task-lists form {{ margin: 0; }} .task-lists button.remove {{ min-height: 0; padding: 0; background: none; box-shadow: none; }}
dialog.confirm {{ width: calc(100% - 32px); max-width: 400px; padding: 20px; border: 0; border-radius: 16px; background: var(--card); color: var(--text); box-shadow: var(--shadow); }}
dialog.confirm::backdrop {{ background: rgb(0 0 0 / .5); }} dialog.confirm h2 {{ margin: 0 0 8px; font-size: 20px; color: var(--text); text-transform: none; letter-spacing: 0; }} dialog.confirm p {{ margin: 0 0 16px; color: var(--muted); }} dialog.confirm .actions {{ margin: 0; }} dialog.confirm .list {{ margin: 0 -16px 12px; background: none; }} .wide {{ width: 100%; }} .or {{ margin: 14px 0 4px; text-align: center; font-size: 14px; }}
.actions form {{ margin: 0; }} .grow {{ flex: 1; }}
.actions a.button {{ margin: 0; }}
.table {{ overflow-x: auto; }}
.thread .msg {{ margin: 0 0 12px; }}
.thread .msg.owner {{ padding-left: 10px; border-left: 3px solid var(--accent-fg); }}
details summary {{ cursor: pointer; font-weight: 600; }}
details[open] summary {{ margin-bottom: 8px; }}
table {{ width: 100%; border-collapse: collapse; }}
th, td {{ text-align: left; padding: 8px; border-bottom: 1px solid var(--line); vertical-align: top; overflow-wrap: normal; }}
th {{ color: var(--muted); font-weight: 600; white-space: nowrap; }}
tr:last-child td {{ border-bottom: 0; }}
a.hit {{
  display: flex; flex-direction: column; gap: 4px; margin: 0 0 10px; padding: 14px 16px;
  background: var(--card); border-radius: 16px; color: var(--text); text-decoration: none;
}}
a.hit b {{ font: 700 17px/1.3 "Space Grotesk", Inter, sans-serif; }}
a.hit span {{ font-size: 14px; line-height: 20px; color: var(--body); }}
mark {{ background: var(--hl); color: var(--text); border-radius: 3px; padding: 0 2px; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 0 0 8px; }}
a.chip, button.chip {{
  display: inline-flex; align-items: center; min-height: 36px; padding: 0 14px;
  border-radius: 18px; border: 1px solid var(--line); background: var(--card);
  color: var(--text); text-decoration: none; font-size: 14px; font-weight: 500;
}}
a.chip.on, button.chip[aria-pressed=true] {{ background: var(--text); color: var(--bg); border-color: var(--text); font-weight: 600; }}
nav.bar {{
  position: fixed; left: 0; right: 0; bottom: 0; background: var(--card);
  border-top: 1px solid var(--line); padding: 6px 8px calc(6px + env(safe-area-inset-bottom));
}}
nav.bar div {{
  max-width: 760px; margin: 0 auto; display: grid; grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
}}
nav.bar a {{
  display: flex; flex-direction: column; align-items: center; gap: 2px; padding: 6px 0;
  color: var(--muted); text-decoration: none; font-size: 12px; font-weight: 500;
}}
nav.bar a.on {{ color: var(--accent-fg); font-weight: 600; }}
.badge {{
  display: inline-block; min-width: 18px; margin-left: 4px; padding: 0 5px;
  border-radius: 9px; background: var(--danger); color: #fff; font-size: 11px;
  font-weight: 700; line-height: 18px; text-align: center;
}}
nav.bar a {{ position: relative; }}
a.round {{ position: relative; }}
a.round .badge {{ position: absolute; top: -4px; right: -4px; margin: 0; }}
nav.top {{ display: none; }}
@media (min-width: 760px) {{
  nav.bar {{ display: none; }}
  main {{ padding-bottom: 48px; }}
  header {{ padding-inline: max(16px, calc((100% - 928px) / 2)); }}
  nav.top {{ display: flex; gap: 4px; margin-left: auto; }}
  nav.top a {{
    padding: 8px 14px; border-radius: 10px; color: var(--muted); text-decoration: none;
    font-weight: 500;
  }}
  nav.top a.on {{ color: var(--accent-fg); font-weight: 600; background: var(--subtle); }}
}}
.hero {{ text-align: center; margin: 8px 0 28px; }} .hero p {{ max-width: 440px; margin: 0 auto 20px; color: var(--muted); }} .hero .actions {{ justify-content: center; }} .hero .actions + p {{ margin: 20px auto 0; }}
.broken {{ display: block; width: 140px; height: 140px; margin: 0 auto 8px; filter: drop-shadow(0 10px 24px color-mix(in srgb, var(--accent-fg) 20%, transparent)); }}
.broken .left {{ animation: crack-left 4s ease-in-out infinite; transform-origin: 50px 70px; }} .broken .right {{ animation: crack-right 4s ease-in-out infinite; transform-origin: 70px 50px; }} .broken .chip {{ animation: chip 4s ease-in-out infinite; }}
@keyframes crack-left {{ 0%, 100% {{ transform: translate(-6px, 4px) rotate(-7deg); }} 50% {{ transform: translate(-9px, 7px) rotate(-10deg); }} }} @keyframes crack-right {{ 0%, 100% {{ transform: translate(6px, -2px) rotate(6deg); }} 50% {{ transform: translate(9px, -5px) rotate(9deg); }} }}
@keyframes chip {{ 0%, 100% {{ transform: translate(0, 0); opacity: .8; }} 50% {{ transform: translate(3px, 6px); opacity: .5; }} }} @media (prefers-reduced-motion: reduce) {{ .broken * {{ animation: none; }} }}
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
    "install": "M12 3v12 M7 10l5 5 5-5 M5 21h14",
    "ship": "M2 20c2 1 4 1 6 0s4-1 6 0 4 1 6 0 M4 16l2-5h12l2 5 M12 11V4 M12 4l5 7",
    "page": "M6 3h9l5 5v13H6z M14 3v6h6 M9 13h6 M9 17h6",
    "shield": "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
    "prev": "M15 18l-6-6 6-6",
    "next": "M9 18l6-6-6-6",
    "person": "M12 3a4 4 0 100 8 4 4 0 100-8z M4 21a8 8 0 0116 0",
    "moon": "M21 12.8A9 9 0 1111.2 3a7 7 0 009.8 9.8z",
    "sun": "M12 8a4 4 0 100 8 4 4 0 100-8z M12 2v2 M12 20v2 M4.9 4.9l1.4 1.4 "
    "M17.7 17.7l1.4 1.4 M2 12h2 M20 12h2 M4.9 19.1l1.4-1.4 M17.7 6.3l1.4-1.4",
}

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
        "add",
        "users",
        "requests",
        "import",
        "export",
        "vessels",
        "tidal",
        "invite",
    ):
        section = "admin"
    links = [("", "home", "Home"), ("search", "search", "Search")] + (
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
        "return;if(/iPhone|iPad|iPod/.test(navigator.userAgent))b.hidden=false;"
        "addEventListener('beforeinstallprompt',function(e){e.preventDefault();"
        "wait=e;b.hidden=false});b.onclick=function(){if(!wait){tip.style.top="
        "b.closest('header').getBoundingClientRect().bottom+8+'px';tip.hidden="
        "!tip.hidden;return}wait.prompt();wait.userChoice.then(function(c){"
        "if(c.outcome==='accepted')b.hidden=true})};tip.onclick=function(){"
        "tip.hidden=true};addEventListener('appinstalled',function(){"
        "b.hidden=true})})();(function(){var o=document.getElementById('offline'),"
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
