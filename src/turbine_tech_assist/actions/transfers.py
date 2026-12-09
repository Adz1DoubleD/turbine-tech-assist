"""Importing turbines, IO board pins and task lists from CSV, and exporting tables."""

import csv
import io
import re
import zipfile
from typing import Any

from ..db import (
    db_export,
    db_tables,
    io_boards_replace,
    task_lists_replace,
    wtgs_replace,
)
from ..settings import SETTINGS

MAX_IMPORT_BYTES = 1024 * 1024
IMPORTS = {
    "wtgs": ("🔢 Turbines", ["name", "serial", "ip"], [], "turbine"),
    "io_boards": (
        "📋 IO Boards",
        ["board", "board_name", "pin"],
        ["section", "can_node", "description"],
        "IO board pin",
    ),
    "task_lists": ("🧰 Task Lists", ["number", "name"], [], "task list"),
}
EXPORTS = {
    "codes": "Fault Codes",
    "parts": "Spare Parts",
    "io_boards": "IO Boards",
    "users": "Users",
    "content": "Content",
    "wtgs": "Turbines",
    "task_lists": "Task Lists",
}
EVERYTHING = ("content", "io_boards", "wtgs", "task_lists", "codes", "parts")


def export_name(table: str) -> str:
    """A table's file name in exports, from its label, such as fault_codes."""
    return EXPORTS[table].lower().replace(" ", "_")


def read_import(kind: str, filename: str, data: bytes) -> tuple[list[dict], list[str]]:
    """Check an import file. Returns its rows, ready to save, and any problems."""
    _, required, _, _ = IMPORTS[kind]
    if not filename.lower().endswith(".csv"):
        return [], ["Send the list as a .csv file."]
    if len(data) > MAX_IMPORT_BYTES:
        return [], ["That file is over 1 MB."]
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return [], ['Save the file as "CSV UTF-8" and send it again.']

    reader = csv.DictReader(io.StringIO(text))
    columns = [(c or "").strip() for c in reader.fieldnames or []]
    missing = [c for c in required if c not in columns]
    if missing:
        return [], [f"Missing columns: {', '.join(missing)}."]

    errors: list[str] = []
    rows: list[dict] = []
    prefix = SETTINGS.wtg_prefix.upper()
    seen: dict[Any, Any] = {}
    for line, raw in enumerate(reader, 2):
        r = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
        if not any(r.values()):
            continue
        if kind == "wtgs":
            name = r["name"].upper()
            if not re.fullmatch(rf"{re.escape(prefix)}[A-Z]\d{{2}}", name):
                errors.append(
                    f"Row {line}: {name or 'no name'} isn't a turbine name "
                    f"Search WTG Serials can find, like {prefix}A05."
                )
            elif name in seen:
                errors.append(f"Row {line}: {name} is also on row {seen[name]}.")
            elif len(r["serial"]) > 64 or len(r["ip"]) > 64:
                errors.append(f"Row {line}: the serial or IP is too long.")
            seen.setdefault(name, line)
            rows.append(
                {"wtg": name, "serial": r["serial"] or None, "ip": r["ip"] or None}
            )
        elif kind == "task_lists":
            number = r["number"]
            if not re.fullmatch(r"\d{1,4}", number):
                errors.append(
                    f"Row {line}: {number or 'no number'} isn't a task list number."
                )
                continue
            if int(number) in seen:
                errors.append(
                    f"Row {line}: task list {int(number)} is also on row {seen[int(number)]}."
                )
            elif not r["name"] or len(r["name"]) > 160:
                errors.append(f"Row {line}: the name is blank or over 160 characters.")
            seen.setdefault(int(number), line)
            rows.append({"number": int(number), "name": r["name"]})
        else:
            key = r["board"].lower()
            board = (r["board_name"], r.get("can_node", ""))
            if not re.fullmatch(r"[a-z0-9_]{1,32}", key):
                errors.append(
                    f"Row {line}: board must be letters, numbers or _, up to 32."
                )
            elif not all(r[c] for c in required):
                errors.append(f"Row {line}: board_name and pin can't be blank.")
            elif any(
                len(r.get(c, "")) > 100
                for c in ["board_name", "pin", "section", "can_node"]
            ):
                errors.append(f"Row {line}: a value is over 100 characters.")
            elif seen.setdefault(key, (board, line))[0] != board:
                errors.append(
                    f"Row {line}: {key} has a different board_name or can_node from "
                    f"row {seen[key][1]}."
                )
            rows.append(
                {
                    "board": key,
                    "board_name": r["board_name"],
                    "can_node": r.get("can_node", ""),
                    "section": r.get("section") or None,
                    "pin": r["pin"],
                    "description": r.get("description") or None,
                }
            )
    if not rows and not errors:
        errors.append("The file has no rows.")
    return rows, errors


def import_summary(bot_data: dict, kind: str, rows: list[dict]) -> tuple[str, str]:
    """What an import would change: a headline and the new, changed and removed
    counts, with a warning when some are removed."""
    if kind == "wtgs":
        old = SETTINGS.content.WTG_MAP
        new: dict[Any, Any] = {r["wtg"]: r for r in rows}
        changed = [
            w
            for w in new.keys() & old.keys()
            if str(old[w].get("serial") or "") != str(new[w]["serial"] or "")
            or (old[w].get("ip") or "") != (new[w]["ip"] or "")
        ]
        headline = f"{len(rows)} turbines"
    elif kind == "task_lists":
        old = SETTINGS.content.TASK_LISTS
        new = {r["number"]: r["name"] for r in rows}
        changed = [n for n in new.keys() & old.keys() if old[n] != new[n]]
        headline = f"{len(rows)} task lists"
    else:
        old = bot_data.get("io_boards", {})
        new = {}
        for r in rows:
            new.setdefault(r["board"], []).append(
                {k: r[k] for k in ("section", "pin", "description")}
            )
        changed = [
            k
            for k in new.keys() & old.keys()
            if new[k] != old[k]
            or SETTINGS.content.IO_BOARDS.get(k, {}).get("name")
            != next(r["board_name"] for r in rows if r["board"] == k)
        ]
        headline = f"{len(new)} IO boards, {len(rows)} pins"
    removed = len(old.keys() - new.keys())
    counts = f"{len(new.keys() - old.keys())} new, {len(changed)} changed, {removed} removed."
    return headline, counts + ("\n\n⚠️ Removed ones are deleted." if removed else "")


async def save_import(bot_data: dict, kind: str, rows: list[dict]) -> str:
    """Replace every turbine, IO board pin or task list with the import's rows."""
    if kind == "wtgs":
        await wtgs_replace(rows)
        SETTINGS.content.WTG_MAP = {
            r["wtg"]: {"serial": r["serial"], "ip": r["ip"]} for r in rows
        }
        return f"✅ Imported {len(rows)} turbines."
    if kind == "task_lists":
        await task_lists_replace(rows)
        SETTINGS.content.TASK_LISTS = {r["number"]: r["name"] for r in rows}
        return f"✅ Imported {len(rows)} task lists."
    await io_boards_replace(rows)
    boards: dict[Any, Any] = {}
    pins: dict[Any, Any] = {}
    for r in rows:
        boards.setdefault(r["board"], {"name": r["board_name"], "can": r["can_node"]})
        pins.setdefault(r["board"], []).append(
            {"section": r["section"], "pin": r["pin"], "description": r["description"]}
        )
    SETTINGS.content.IO_BOARDS = boards
    current = bot_data.setdefault("io_boards", {})
    current.clear()
    current.update(pins)
    return f"✅ Imported {len(boards)} IO boards with {len(rows)} pins."


async def export_everything() -> tuple[bytes, list[str]]:
    """A ZIP with a CSV for each content table, and a count line for each."""
    archive = io.BytesIO()
    counts = []
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for name in EVERYTHING:
            rows = await db_tables(name)
            if rows:
                z.writestr(f"{export_name(name)}.csv", db_export(rows).getvalue())
            counts.append(f"{EXPORTS[name]}: {len(rows or [])}")
    return archive.getvalue(), counts
