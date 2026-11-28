"""The website's page layout and the Telegram text it shows as HTML."""

import html
import re

TELEGRAM_MARKDOWN = re.compile(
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

STYLE = """
:root {
  --bg: #f6f7f9; --card: #ffffff; --text: #1c2128; --muted: #5b6573;
  --line: #dde1e6; --accent: #1f6feb; --accent-text: #ffffff; --code: #eef1f4;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0f1216; --card: #181c22; --text: #e6e9ed; --muted: #9aa4b1;
    --line: #2b313a; --accent: #4c8dff; --accent-text: #0b0d10; --code: #222831;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
header {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 12px 16px; background: var(--card); border-bottom: 1px solid var(--line);
}
header a { color: var(--text); text-decoration: none; font-weight: 600; }
header form { margin: 0; }
main { max-width: 760px; margin: 0 auto; padding: 16px; }
h1 { font-size: 1.35rem; margin: 8px 0 16px; }
h2 { font-size: 1.05rem; margin: 24px 0 8px; color: var(--muted); }
a { color: var(--accent); }
.card {
  background: var(--card); border: 1px solid var(--line); border-radius: 10px;
  padding: 14px 16px; margin: 0 0 12px; overflow-wrap: anywhere;
}
.list { list-style: none; padding: 0; margin: 0; }
.list a {
  display: block; padding: 12px 16px; margin: 0 0 8px; background: var(--card);
  border: 1px solid var(--line); border-radius: 10px; color: var(--text);
  text-decoration: none;
}
form.search { display: flex; gap: 8px; margin: 0 0 12px; }
input[type=search] {
  flex: 1; min-width: 0; padding: 10px 12px; font: inherit; color: var(--text);
  background: var(--card); border: 1px solid var(--line); border-radius: 8px;
}
button {
  padding: 10px 14px; font: inherit; border: 0; border-radius: 8px;
  background: var(--accent); color: var(--accent-text); cursor: pointer;
}
button.quiet { background: transparent; color: var(--muted); padding: 4px 8px; }
a.button {
  display: inline-block; margin: 8px 8px 0 0; padding: 9px 14px; border-radius: 8px;
  background: var(--accent); color: var(--accent-text); text-decoration: none;
}
a.button.quiet {
  background: transparent; color: var(--accent); border: 1px solid var(--line);
}
.muted { color: var(--muted); }
.text { white-space: pre-wrap; }
code, pre { background: var(--code); border-radius: 6px; font-size: 0.92em; }
code { padding: 1px 5px; }
pre { padding: 10px; overflow-x: auto; white-space: pre-wrap; }
img { max-width: 100%; height: auto; border-radius: 8px; display: block; }
.files a.file { display: inline-block; margin: 4px 0; }
.crumbs { font-size: 0.9rem; margin: 0 0 4px; }
label { display: block; margin: 0 0 12px; color: var(--muted); font-size: 0.9rem; }
label input, label textarea, label select {
  display: block; width: 100%; margin-top: 4px; padding: 10px 12px; font: inherit;
  color: var(--text); background: var(--card); border: 1px solid var(--line);
  border-radius: 8px;
}
label input[type=checkbox] { display: inline; width: auto; margin: 0 8px 0 0; }
textarea { min-height: 140px; resize: vertical; }
.note { border-color: var(--accent); }
.actions { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 8px 0; }
.actions form { margin: 0; }
.actions a.button { margin: 0; }
button.danger, a.button.danger { background: #c62828; color: #fff; }
table { width: 100%; border-collapse: collapse; }
th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { color: var(--muted); font-weight: 600; }
tr:last-child td { border-bottom: 0; }
"""


def markdown(text: str | None) -> str:
    """Turn the bot's Telegram Markdown into safe HTML."""
    text = text or ""
    out = []
    last = 0
    for m in TELEGRAM_MARKDOWN.finditer(text):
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


def page(title: str, body: str, home: str, name: str, token: str = "") -> str:
    """A whole page: the header with a Log out button when signed in, then the body."""
    logout = (
        f"<form method='post' action='{home}logout'>"
        f"<input type='hidden' name='csrf' value='{token}'>"
        "<button class='quiet' type='submit'>Log out</button></form>"
        if token
        else ""
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{html.escape(title)}</title>{ICON}<style>{STYLE}</style></head><body>"
        f"<header><a href='{home}'>🛠 {html.escape(name)}</a>{logout}</header>"
        f"<main>{body}</main></body></html>"
    )
