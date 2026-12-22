"""Adding, changing and removing fault codes. Admins do it straight away; a
user's change waits for an admin (approvals)."""

from typing import Any

from ..db import delete_entry, fault_code_add, waiting_update
from ..store import DATA
from . import approvals, local_now


def taken(code: str) -> str | None:
    """Why a code can't be used, or None: it's live, or someone's waiting one."""
    if any(str(k).casefold() == code.casefold() for k in DATA.codes):
        return f"⚠️ Fault code {code} already exists."
    if any(
        w["kind"] == "code" and str(w["code"]).casefold() == code.casefold()
        for w in DATA.waiting
    ):
        return f"⏳ Fault code {code} is already waiting for approval."
    return None


async def add_code(
    user: Any, code: str, advice: str, parts: str
) -> tuple[dict[str, Any] | None, str]:
    """Add a fault code: live for an admin, waiting for anyone else. Returns the
    new code, or None and why it wasn't added."""
    code = " ".join(code.split())
    if not code:
        return None, "⚠️ The code can't be empty."
    admin = approvals.is_admin(user.id)
    problem = taken(code) or (None if admin else approvals.full(user.id))
    if problem:
        return None, problem
    entry: dict[str, Any] = {
        "code": code,
        "advice": advice,
        "parts": parts,
        "added_by": user.id,
        "added_at": local_now(),
        "edits": [],
        "pending": None,
    }
    entry["id"] = await fault_code_add(
        **{k: v for k, v in entry.items() if k not in ("edits", "pending")},
        status="live" if admin else "waiting",
    )
    if not admin:
        return entry, await approvals.submitted(user, "code", entry)
    DATA.codes[code] = entry
    return entry, f"✅ Code {code} added."


async def change_code(
    user: Any,
    entry: dict[str, Any],
    advice: str,
    parts: str,
    approved: bool = False,
) -> tuple[bool, str]:
    """Save a code's advice and parts as one edit. A sender changes their own
    waiting code in place; a user's edit of a live code waits for an admin
    unless it's being approved now. Returns whether anything was saved and
    what to tell the person."""
    changes = {
        f: [entry.get(f), new]
        for f, new in (("advice", advice), ("parts", parts))
        if (entry.get(f) or "") != (new or "")
    }
    if not changes:
        return False, "ℹ️ No change."
    if entry.get("kind") == "code":
        await waiting_update("code", entry["id"], {"advice": advice, "parts": parts})
        entry.update(advice=advice, parts=parts)
        return True, "✅ Saved. It's still waiting for approval."
    if not approved and not approvals.is_admin(user.id):
        message = await approvals.propose(
            user, "code", entry, {"advice": advice, "parts": parts}
        )
        return message.startswith("⏳"), message

    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    await fault_code_add(
        code=entry["code"],
        advice=advice,
        parts=parts,
        added_by=entry.get("added_by"),
        added_at=entry.get("added_at"),
        edited_by=user.id,
        edited_at=edited_at,
        changes=changes,
    )
    entry.update(advice=advice, parts=parts)
    entry["edits"] = (entry.get("edits") or []) + [
        {"by": user.id, "at": edited_at, "changes": changes}
    ]
    if not approved:
        await approvals.drop_change(
            "code", entry, "The entry changed since you edited it."
        )
    return True, "✅ Saved"


async def remove_code(user: Any, entry: dict[str, Any]) -> str:
    """Delete a code. Only admins can."""
    code = entry["code"]
    if not approvals.is_admin(user.id):
        return "⚠️ Only admins can remove things."
    if not await delete_entry("codes", "code", code):
        return f"⚠️ Code {code} was not found in the database."
    DATA.codes.pop(code, None)
    await approvals.drop_change("code", entry, "The entry was removed.")
    return f"✅ Code {code} has been removed."
