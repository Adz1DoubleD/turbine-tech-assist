"""Undoing one edit from an entry's history: a fault code, spare part, task list
or library item. Any admin can, from the history on the entry. The undo is
saved as an edit marked undo, which isn't counted as anyone's contribution,
and like any admin change it declines a user's edit waiting on that entry."""

from typing import Any

from ..db import (
    content_update,
    fault_code_add,
    mark_undo,
    part_update,
    task_list_update,
)
from ..store import DATA
from . import approvals, local_now


async def undo_change(user: Any, ref: str) -> str:
    """Undo the edit that ref ("kind:id:index") points to. Returns what
    happened, starting with ↩️ when it was undone."""
    if not approvals.is_admin(user.id):
        return "⚠️ Only admins can do that."
    bits = ref.split(":")
    if (
        len(bits) != 3
        or not bits[2].isdigit()
        or bits[0]
        not in (
            "code",
            "part",
            "task_list",
            "library",
        )
    ):
        return "⚠️ That edit can't be undone any more."
    kind, item_id, index = bits[0], bits[1], int(bits[2])
    item = approvals.live(kind, item_id)
    edits = (item or {}).get("edits") or []
    changes = edits[index].get("changes") if index < len(edits) else None
    if not item or not changes:
        return "⚠️ That edit can't be undone any more."
    if any((item.get(f) or "") != (new or "") for f, (_, new) in changes.items()):
        return "⚠️ It's been changed again since, so this edit can't be undone."

    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    back = {f: [new, old] for f, (old, new) in changes.items()}
    if kind == "library":
        for field, (old, new) in changes.items():
            await content_update(item["id"], field, old, user.id, edited_at, new)
            item[field] = old
    elif kind == "code":
        restored = {**item, **{f: old for f, (old, _) in changes.items()}}
        await fault_code_add(
            code=item["code"],
            advice=restored.get("advice"),
            parts=restored.get("parts"),
            edited_by=user.id,
            edited_at=edited_at,
            changes=back,
        )
        item.update(advice=restored.get("advice"), parts=restored.get("parts"))
    elif kind == "task_list":
        old = changes["name"][0]
        await task_list_update(item["number"], old, user.id, edited_at, item["name"])
        item["name"] = old
        DATA.task_lists[item["number"]] = old
    else:
        restored = {f: old for f, (old, _) in changes.items()}
        await part_update(
            int(item_id),
            restored,
            user.id,
            edited_at,
            old={f: new for f, (_, new) in changes.items()},
        )
        item.update(restored)

    await mark_undo(kind, approvals.key_of(kind, item))
    item["edits"] = edits + [
        {"by": user.id, "at": edited_at, "changes": back, "undo": True}
    ]
    await approvals.drop_change(kind, item, "The entry changed since you edited it.")
    return "✅ Undone."
