"""Adding, changing and removing spare parts. Admins do it straight away; a
user's change waits for an admin (approvals)."""

from typing import Any

from ..db import delete_entry, part_add, part_update, waiting_update
from ..settings import SETTINGS
from ..store import DATA
from . import approvals, local_now

PART_FIELDS = {
    "part_no": ("", 20),
    "stock_no": ("", 20),
    "location": ("", 40),
    "description": ("Description", 160),
}
OPTIONAL_FIELDS = ("stock_no", "location")


def part_label(field: str) -> str:
    """A part field's name as people see it."""
    return PART_FIELDS[field][0] or getattr(SETTINGS, f"{field}_label")


def clean_part_value(field: str, text: str) -> str:
    """A typed value as it's saved: trimmed, in capitals except the description,
    cut to the field's length, and "-" clears an optional field."""
    value = text.strip()
    if field != "description":
        value = value.upper()
    if field in OPTIONAL_FIELDS and value == "-":
        value = ""
    return value[: PART_FIELDS[field][1]]


def taken(part_no: str, part_id: Any = None) -> str | None:
    """Why a part number can't be used, or None: another part, live or
    waiting, has it."""
    if any(p["part_no"] == part_no and p["id"] != part_id for p in DATA.parts):
        return f"⚠️ {part_no} already exists."
    if any(
        w["kind"] == "part" and w["part_no"] == part_no and w["id"] != part_id
        for w in DATA.waiting
    ):
        return f"⏳ {part_no} is already waiting for approval."
    return None


async def add_part(
    user: Any,
    part_no: str,
    description: str,
    stock_no: str = "",
    location: str = "",
) -> tuple[dict[str, Any] | None, str]:
    """Add a part: live for an admin, waiting for anyone else. Returns the new
    part, or None and why it wasn't added."""
    entry = {
        "part_no": clean_part_value("part_no", part_no),
        "description": clean_part_value("description", description),
        "stock_no": clean_part_value("stock_no", stock_no),
        "location": clean_part_value("location", location),
    }
    if not entry["part_no"] or not entry["description"]:
        return None, f"⚠️ {part_label('part_no')} and Description are both needed."
    admin = approvals.is_admin(user.id)
    problem = taken(entry["part_no"]) or (None if admin else approvals.full(user.id))
    if problem:
        return None, problem
    new_id = await part_add(
        entry["part_no"],
        entry["description"],
        added_by=user.id,
        stock_no=entry["stock_no"],
        location=entry["location"],
        status="live" if admin else "waiting",
    )
    if not new_id:
        return None, f"⚠️ {entry['part_no']} already exists."
    part = {
        "id": new_id,
        "added_by": user.id,
        "added_at": local_now(),
        "edits": [],
        "pending": None,
        **entry,
    }
    if not admin:
        return part, await approvals.submitted(user, "part", part)
    DATA.parts.append(part)
    return part, f"✅ Part added: {entry['part_no']} – {entry['description']}"


async def change_part(
    user: Any, part: dict[str, Any], typed: dict[str, str], approved: bool = False
) -> tuple[bool, str]:
    """Save new values for some of a part's fields as one edit. A sender
    changes their own waiting part in place; a user's edit of a live part waits
    for an admin unless it's being approved now. Returns whether anything was
    saved and what to tell the person."""
    values = {f: clean_part_value(f, t) for f, t in typed.items() if f in PART_FIELDS}
    changed = {f: v for f, v in values.items() if v != (part.get(f) or "")}
    empty = [f for f, v in values.items() if not v and f not in OPTIONAL_FIELDS]
    if empty:
        return False, f"⚠️ {part_label(empty[0])} can't be empty."
    if not changed:
        return False, "ℹ️ No change."
    problem = taken(changed["part_no"], part["id"]) if "part_no" in changed else None
    if problem:
        return False, problem
    if part.get("kind") == "part":
        await waiting_update("part", part["id"], changed)
        part.update(changed)
        return True, "✅ Saved. It's still waiting for approval."
    if not approved and not approvals.is_admin(user.id):
        message = await approvals.propose(user, "part", part, changed)
        return message.startswith("⏳"), message

    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    old = {f: part.get(f) or "" for f in changed}
    await part_update(part["id"], changed, user.id, edited_at, old=old)
    part.update(changed)
    part["edits"] = (part.get("edits") or []) + [
        {
            "by": user.id,
            "at": edited_at,
            "changes": {f: [old[f], v] for f, v in changed.items()},
        }
    ]
    if not approved:
        await approvals.drop_change(
            "part", part, "The entry changed since you edited it."
        )
    return True, "✅ Saved"


async def remove_part(user: Any, part: dict[str, Any]) -> str:
    """Delete a part. Only admins can."""
    if not approvals.is_admin(user.id):
        return "⚠️ Only admins can remove things."
    if not await delete_entry("parts", "id", part["id"]):
        return "⚠️ Part not found in the database."
    if part in DATA.parts:
        DATA.parts.remove(part)
    await approvals.drop_change("part", part, "The entry was removed.")
    return f"✅ Part {part['part_no']} removed."
