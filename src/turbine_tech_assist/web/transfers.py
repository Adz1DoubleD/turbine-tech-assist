"""Admin pages for downloading tables as CSV, and the owner's imports."""

import base64
import html
from datetime import datetime

from aiohttp import web

from ..actions.transfers import (
    EXPORTS,
    IMPORTS,
    MAX_IMPORT_BYTES,
    export_everything,
    export_name,
    import_summary,
    read_import,
    save_import,
)
from ..db import db_export, db_tables
from .core import HOME, OWNER, done, form, respond
from .manage import admins_only


@admins_only
async def exports(request: web.Request) -> web.Response:
    """Links to download each table, and everything at once for the owner."""
    home = request.app[HOME]
    links = "".join(
        f"<li><a href='{home}export/{table}.csv'>{label}</a></li>"
        for table, label in EXPORTS.items()
    )
    return respond(
        request,
        "Export",
        "<h1>Export</h1><p class='muted'>Download a table as a CSV file.</p>"
        + (
            f"<ul class='list'><li><a href='{home}export/everything.zip'>"
            "Everything (ZIP)</a></li></ul>"
            if request[OWNER]
            else ""
        )
        + f"<ul class='list'>{links}</ul>",
        back=("admin", "Admin"),
    )


@admins_only
async def export_file(request: web.Request) -> web.Response:
    """One table as CSV, or every content table in a ZIP for the owner."""
    name = request.match_info["name"]
    stamp = f"{datetime.now():%Y%m%d_%H%M}"
    if name == "everything.zip":
        if not request[OWNER]:
            raise web.HTTPForbidden(text="Only the owner can do that.")
        data, _ = await export_everything()
        filename, kind = f"turbine_tech_assist_content_{stamp}.zip", "application/zip"
    else:
        table = name.removesuffix(".csv")
        rows = (
            await db_tables(table)
            if table in EXPORTS and name.endswith(".csv")
            else None
        )
        if rows is None:
            raise web.HTTPNotFound()
        if not rows:
            raise done(request, "export", f"{EXPORTS[table]} is empty.")
        data = db_export(rows).getvalue()
        filename, kind = f"{export_name(table)}_{stamp}.csv", "text/csv"
    return web.Response(
        body=data,
        content_type=kind,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


async def imports(request: web.Request) -> web.Response:
    """For the owner: replace every turbine or IO board pin from a CSV file,
    after seeing what changes."""
    if not request[OWNER]:
        raise web.HTTPForbidden(text="Only the owner can do that.")
    home = request.app[HOME]
    if request.method == "POST":
        sent = await request.post()
        kind = str(sent.get("kind", ""))
        if kind not in IMPORTS:
            raise web.HTTPBadRequest(text="Pick what to import.")
        part = sent.get("file")
        if getattr(part, "filename", ""):
            filename, data = part.filename, part.file.read(MAX_IMPORT_BYTES + 1)
        else:
            filename = "import.csv"
            data = base64.b64decode(str(sent.get("checked", "")))
        rows, errors = read_import(kind, filename, data)
        if errors:
            body = (
                "<div class='card note'><b>Nothing was saved.</b> Fix these and try "
                "again:<ul>"
                + "".join(f"<li>{html.escape(e)}</li>" for e in errors[:10])
                + "</ul>"
                + (f"…and {len(errors) - 10} more." if len(errors) > 10 else "")
                + "</div>"
            )
        elif sent.get("confirm"):
            raise done(request, "import", await save_import(kind, rows))
        else:
            headline, counts = import_summary(kind, rows)
            return respond(
                request,
                "Check the import",
                f"<h1>{html.escape(headline)}</h1><div class='card text'>"
                f"{html.escape(counts)}</div><div class='actions'>"
                + form(
                    request,
                    f"{home}import",
                    f"<input type='hidden' name='kind' value='{kind}'>"
                    "<input type='hidden' name='confirm' value='1'>"
                    "<input type='hidden' name='checked' "
                    f"value='{base64.b64encode(data).decode()}'>",
                    "Import",
                )
                + f"<a class='button quiet' href='{home}import'>Cancel</a></div>",
                back=("import", "Import"),
            )
    else:
        body = ""
    choices = "".join(
        f"<label><input type='radio' name='kind' value='{kind}' required> {label}: "
        f"<code>{', '.join(required + optional)}</code></label>"
        for kind, (label, required, optional, _) in IMPORTS.items()
    )
    return respond(
        request,
        "Import",
        "<h1>Import</h1>"
        + body
        + "<div class='card'><p>Replace every turbine, IO board pin or task list from a "
        "CSV file. To start from what's there now, export it, edit the file and "
        "import it here. You'll see what changes before anything is saved.</p>"
        + form(
            request,
            f"{home}import",
            choices
            + "<label>CSV file<input type='file' name='file' accept='.csv' required>"
            "</label>",
            "Check",
        )
        + "</div>",
        back=("admin", "Admin"),
    )
