"""Undoing an admin's change: an edit to a code, part or page, or a file added."""

from typing import Any

from ..db import attachments_remove, content_update, fault_code_add, part_update
from ..helpers import is_owner
from ..notify import send_notification_turbine_tech_assist
from ..settings import SETTINGS
from . import local_now


async def undo_change(bot_data: dict, user: Any, ref: str) -> str:
    """Undo the change that ref ("kind:id:index") points to. Only the owner can.
    Returns what happened, starting with ↩️ when it was undone."""
    if not is_owner(user.id):
        return "⚠️ Only the owner can do that."
    bits = ref.split(":")
    if len(bits) != 3 or not bits[2].isdigit():
        return "⚠️ That edit can't be undone any more."
    kind, item_id, index = bits[0], bits[1], int(bits[2])

    if kind == "file":
        attachments = (SETTINGS.content_items or {}).get("attachments", [])
        added = next((a for a in attachments if str(a.get("id")) == item_id), None)
        if not added or any(
            a["node_id"] == added["node_id"] and a is not added for a in attachments
        ):
            return (
                "⚠️ That file has been removed or replaced since, so this can't be "
                "undone."
            )
        await attachments_remove(added["node_id"])
        attachments[:] = [a for a in attachments if a is not added]
        page: Any = next(
            (n for n in SETTINGS.content_items["nodes"] if n["id"] == added["node_id"]),
            {},
        )
        await send_notification_turbine_tech_assist(
            user,
            "content_edited",
            page.get("title", ""),
            message="File removed (undone)",
        )
        return "↩️ Undone. The file is off the page."

    item: Any
    if kind == "content":
        item = next(
            (
                n
                for n in (SETTINGS.content_items or {}).get("nodes", [])
                if str(n["id"]) == item_id
            ),
            None,
        )
    elif kind == "code":
        item = next(
            (
                c
                for c in bot_data.get("codes", {}).values()
                if str(c.get("id")) == item_id
            ),
            None,
        )
    elif kind == "part":
        item = next(
            (p for p in bot_data.get("parts", []) if str(p.get("id")) == item_id),
            None,
        )
    else:
        item = None
    edits = (item or {}).get("edits") or []
    changes = edits[index].get("changes") if index < len(edits) else None

    if not changes:
        return "⚠️ That edit can't be undone any more."
    if any((item.get(f) or "") != (new or "") for f, (_, new) in changes.items()):
        return "⚠️ It's been changed again since, so this edit can't be undone."

    editor = f"@{user.username}" if user.username else user.full_name
    edited_at = local_now().strftime("%Y-%m-%d %H:%M")
    back = {f: [new, old] for f, (old, new) in changes.items()}

    if kind == "content":
        for field, (old, new) in changes.items():
            await content_update(
                item["id"], field, old, user.id, editor, edited_at, new
            )
            item[field] = old
        await send_notification_turbine_tech_assist(
            user, "content_edited", item["title"], message="Undone"
        )
    elif kind == "code":
        restored = {**item, **{f: old for f, (old, _) in changes.items()}}
        await fault_code_add(
            code=item["code"],
            advice=restored.get("advice"),
            parts=restored.get("parts"),
            edited_by=editor,
            edited_at=edited_at,
            changes=back,
        )
        item.update(advice=restored.get("advice"), parts=restored.get("parts"))
        await send_notification_turbine_tech_assist(
            user, "code_edited", item["code"], item.get("advice"), item.get("parts")
        )
    else:
        restored = {f: old for f, (old, _) in changes.items()}
        await part_update(
            int(item_id),
            restored,
            editor,
            edited_at,
            old={f: new for f, (_, new) in changes.items()},
        )
        item.update(restored)
        await send_notification_turbine_tech_assist(
            user,
            "part_edited",
            item["part_no"],
            item["description"],
            message="; ".join(
                f"{f}: {new or 'None'} → {old or 'None'}"
                for f, (old, new) in changes.items()
            ),
        )

    item["edits"] = edits + [{"by": editor, "at": edited_at, "changes": back}]
    return "↩️ Undone."
