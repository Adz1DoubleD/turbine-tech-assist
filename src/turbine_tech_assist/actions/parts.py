"""Adding, changing and removing spare parts."""

from typing import Any

from ..db import delete_entry, part_add, part_update
from ..helpers import is_owner
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from . import actor_name, local_now
from .deletes import request_delete

PART_FIELDS = {
    "part_no": ("🔢", "", 20),
    "stock_no": ("🏷️", "", 20),
    "location": ("📍", "", 40),
    "description": ("📝", "Description", 160),
}
OPTIONAL_FIELDS = ("stock_no", "location")


def part_label(field: str) -> str:
    """A part field's name as people see it."""
    return PART_FIELDS[field][1] or getattr(SETTINGS, f"{field}_label")


def clean_part_value(field: str, text: str) -> str:
    """A typed value as it's saved: trimmed, in capitals except the description,
    cut to the field's length, and "-" clears an optional field."""
    value = text.strip()
    if field != "description":
        value = value.upper()
    if field in OPTIONAL_FIELDS and value == "-":
        value = ""
    return value[: PART_FIELDS[field][2]]


def find_part(bot_data: dict, part_id: int | str) -> dict[str, Any] | None:
    """The loaded part with this id, if there is one."""
    return next(
        (p for p in bot_data.get("parts", []) if str(p.get("id")) == str(part_id)),
        None,
    )


async def add_part(
    bot_data: dict,
    user: Any,
    part_no: str,
    description: str,
    stock_no: str = "",
    location: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """Add a part. Returns the new part, or None and why it wasn't added."""
    entry = {
        "part_no": clean_part_value("part_no", part_no),
        "description": clean_part_value("description", description),
        "stock_no": clean_part_value("stock_no", stock_no),
        "location": clean_part_value("location", location),
    }
    parts = bot_data.setdefault("parts", [])
    if not entry["part_no"] or not entry["description"]:
        return None, f"⚠️ {part_label('part_no')} and Description are both needed."
    if any(p["part_no"] == entry["part_no"] for p in parts):
        return None, f"⚠️ {entry['part_no']} already exists."

    added_by = actor_name(user)
    new_id = await part_add(
        entry["part_no"],
        entry["description"],
        added_by=added_by,
        stock_no=entry["stock_no"],
        location=entry["location"],
    )
    if not new_id:
        return None, f"⚠️ {entry['part_no']} already exists."
    part = {"id": new_id, "added_by": added_by, "edits": [], **entry}
    parts.append(part)
    await send_notification_turbine_tech_assist(
        user, "part_added", entry["part_no"], entry["description"]
    )
    return part, f"✅ Part added: {entry['part_no']} – {entry['description']}"


async def change_part(
    bot_data: dict, user: Any, part: dict[str, Any], typed: dict[str, str]
) -> tuple[bool, str]:
    """Save new values for some of a part's fields as one edit, with one alert.
    Returns whether anything was saved and what to tell the person."""
    values = {f: clean_part_value(f, t) for f, t in typed.items() if f in PART_FIELDS}
    changed = {f: v for f, v in values.items() if v != (part.get(f) or "")}
    empty = [f for f, v in values.items() if not v and f not in OPTIONAL_FIELDS]
    if empty:
        return False, f"⚠️ {part_label(empty[0])} can't be empty."
    if not changed:
        return False, "ℹ️ No change."
    new_no = changed.get("part_no")
    if new_no and any(
        p["part_no"].upper() == new_no and p.get("id") != part["id"]
        for p in bot_data.get("parts", [])
    ):
        return False, f"⚠️ {new_no} already exists."

    editor = actor_name(user)
    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    old = {f: part.get(f) or "" for f in changed}
    await part_update(part["id"], changed, editor, edited_at, old=old)
    part.update(changed)
    part["edits"] = (part.get("edits") or []) + [
        {
            "by": editor,
            "at": edited_at,
            "changes": {f: [old[f], v] for f, v in changed.items()},
        }
    ]
    await send_notification_turbine_tech_assist(
        user,
        "part_edited",
        part["part_no"],
        part["description"],
        message="; ".join(
            f"{part_label(f)}: {old[f] or 'None'} → {v or 'None'}"
            for f, v in changed.items()
        ),
        undo=None
        if is_owner(user.id)
        else f"turbine:undo:part:{part['id']}:{len(part['edits']) - 1}",
    )
    return True, "✅ Saved"


async def remove_part(bot_data: dict, user: Any, part: dict[str, Any]) -> str:
    """Delete a part if the owner asks, or ask the owner for anyone else."""
    label = f"{part['part_no']} – {part['description']}"
    if not is_owner(user.id):
        return await request_delete(bot_data, user, "part", part["id"], label)
    if not await delete_entry("parts", "id", part["id"]):
        return "⚠️ Part not found in the database."
    parts = bot_data.get("parts", [])
    if part in parts:
        parts.remove(part)
    await send_notification_turbine_tech_assist(
        user, "part_deleted", part["part_no"], part["description"]
    )
    return f"✅ Part {part['part_no']} removed."
