"""The website's fonts, light and dark colours, and its stylesheet."""

from weather_assist import STYLE as WEATHER_STYLE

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
.heading > a.button, .heading > h1 {{ margin: 0; }} .heading:has(> h1) {{ gap: 12px; margin: 8px 0 16px; }}
.notice > details > summary {{ padding-right: 72px; }}
.notice .close {{ position: absolute; top: 8px; right: 8px; }}
.notice .change {{ display: flex; align-items: flex-start; gap: 8px; margin: 0; padding: 12px 0; }}
.notice .change > div:first-child {{ flex: 1; min-width: 0; }}
.notice .change .buttons {{ display: flex; gap: 6px; flex: none; margin: -6px -8px 0 0; }}
.notice .change + .change {{ border-top: 1px solid var(--line); }}
.notice .change .body {{ display: block; white-space: pre-line; margin: 4px 0; }}
.notice .change .muted {{ display: block; font-size: 14px; }}
body[data-saved] .badge {{ display: none; }}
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
details.history summary {{ cursor: pointer; font-weight: 600; }}
.diff {{ padding: 10px 0; }} .diff + .diff {{ border-top: 1px solid var(--line); }}
.diff .was, .diff .now {{ white-space: pre-line; padding: 6px 10px; margin: 4px 0; border-radius: 8px; border-left: 3px solid; }}
.diff .was {{ border-color: var(--danger); background: var(--subtle); color: var(--muted); }}
.diff .now {{ border-color: var(--good); background: var(--subtle); }}
a.button.people {{ display: flex; justify-content: center; align-items: center; gap: 8px; margin: 28px 0 0; }}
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
.actions {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 8px 0; }} .list .actions {{ min-height: 52px; padding: 6px 16px; margin: 0; }} .card .text + .text {{ margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line); }}
.task-lists .row {{ display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 6px 0; }}
.task-lists .row + .row {{ border-top: 1px solid var(--line); }}
.task-lists .edit {{ display: none; }}
.task-lists.editing .edit {{ display: inline-flex; }}
dialog.confirm {{ width: calc(100% - 32px); max-width: 400px; padding: 20px; border: 0; border-radius: 16px; background: var(--card); color: var(--text); box-shadow: var(--shadow); }}
dialog.confirm::backdrop {{ background: rgb(0 0 0 / .5); }} dialog.confirm h2 {{ margin: 0 0 8px; font-size: 20px; color: var(--text); text-transform: none; letter-spacing: 0; }} dialog.confirm p {{ margin: 0 0 16px; color: var(--muted); }} dialog.confirm .actions {{ margin: 0; }} dialog.confirm .list {{ margin: 0 -16px 12px; background: none; }} .wide {{ width: 100%; }} .or {{ margin: 14px 0 4px; text-align: center; font-size: 14px; }} #finger-problem {{ margin: 12px 0 0; text-align: center; }}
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
