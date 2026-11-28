"""Adding, changing and removing fault codes."""

from typing import Any

from ..db import delete_entry, fault_code_add
from ..helpers import is_owner
from ..notify import send_notification_turbine_tech_assist
from . import actor_name, local_now
from .deletes import request_delete


async def add_code(
    bot_data: dict, user: Any, code: str, advice: str, parts: str
) -> tuple[dict[str, Any] | None, str]:
    """Add a fault code. Returns the new code, or None and why it wasn't added."""
    code = code.strip()
    codes = bot_data.setdefault("codes", {})
    if not code:
        return None, "⚠️ The code can't be empty."
    if code in codes:
        return None, f"⚠️ Fault code {code} already exists."
    entry: dict[str, Any] = {
        "code": code,
        "advice": advice,
        "parts": parts,
        "added_by": actor_name(user),
        "added_at": local_now(),
    }
    entry["id"] = await fault_code_add(**entry)
    codes[code] = entry
    await send_notification_turbine_tech_assist(user, "code_added", code, advice, parts)
    return entry, f"✅ Code {code} added."


async def change_code(
    bot_data: dict, user: Any, code: str, advice: str, parts: str
) -> tuple[bool, str]:
    """Save a code's advice and parts as one edit, with one alert. Returns whether
    anything was saved and what to tell the person."""
    before = bot_data.get("codes", {}).get(code)
    if not before:
        return False, "❌ Code not found — it may have been removed."
    after = {**before, "advice": advice, "parts": parts}
    changes = {
        f: [before.get(f), after.get(f)]
        for f in ("advice", "parts")
        if (before.get(f) or "") != (after.get(f) or "")
    }
    if not changes:
        return False, "ℹ️ No change."

    editor = actor_name(user)
    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    await fault_code_add(
        code=code,
        advice=advice,
        parts=parts,
        added_by=before.get("added_by"),
        added_at=before.get("added_at"),
        edited_by=editor,
        edited_at=edited_at,
        changes=changes,
    )
    after["edits"] = (before.get("edits") or []) + [
        {"by": editor, "at": edited_at, "changes": changes}
    ]
    bot_data["codes"][code] = after
    await send_notification_turbine_tech_assist(
        user,
        "code_edited",
        code,
        advice,
        parts,
        undo=None
        if is_owner(user.id)
        else f"turbine:undo:code:{after['id']}:{len(after['edits']) - 1}",
        was="\n".join(
            f"{f.capitalize()}: {old or 'None'}" for f, (old, _) in changes.items()
        ),
    )
    return True, "✅ Saved"


async def remove_code(bot_data: dict, user: Any, code: str) -> str:
    """Delete a code if the owner asks, or ask the owner for anyone else."""
    if not is_owner(user.id):
        return await request_delete(bot_data, user, "code", code, code)
    if not await delete_entry("codes", "code", code):
        return f"⚠️ Code {code} was not found in the database."
    bot_data.get("codes", {}).pop(code, None)
    await send_notification_turbine_tech_assist(user, "code_deleted", code)
    return f"✅ Code {code} has been removed."
