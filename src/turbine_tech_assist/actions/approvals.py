"""Users' submissions, waiting until an admin approves or declines them.

A new entry is saved with status 'waiting' and kept in DATA.waiting, never in
the live data, so no page can show it to anyone but its sender. A new folder or
page and everything its sender builds inside it is one submission. An edit
of something live is kept on that row as its pending change, one at a time.
Only admins remove things, so there's nothing to approve for that. Admins get
one notification each per submission, cleared for all of them once one admin
decides. Nobody decides on their own submission.
"""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import sentry_sdk

from ..db import (
    notes_add,
    notes_drop,
    pending_set,
    waiting_delete,
)
from ..push import push_note
from ..settings import SETTINGS
from ..storage import r2
from ..store import DATA
from . import local_now

LIMIT = 20


def is_admin(user_id: Any) -> bool:
    """Whether this person can approve and change things live."""
    return int(user_id) in DATA.admins or str(user_id) == str(SETTINGS.owner_id)


def key_of(kind: str, row: dict[str, Any]) -> Any:
    return row["number"] if kind == "task_list" else row["id"]


def live(kind: str, key: Any) -> dict[str, Any] | None:
    """The live row of this kind, by its id (or number for a task list)."""
    rows: Any = {
        "code": DATA.codes.values(),
        "part": DATA.parts,
        "task_list": DATA.task_list_info.values(),
        "library": DATA.content,
    }[kind]
    return next((r for r in rows if str(key_of(kind, r)) == str(key)), None)


def new(kind: str, key: Any) -> dict[str, Any] | None:
    """The waiting new row of this kind, by its id (or number)."""
    return next(
        (
            w
            for w in DATA.waiting
            if w["kind"] == kind and str(key_of(kind, w)) == str(key)
        ),
        None,
    )


def editable(kind: str, key: Any, user_id: Any) -> dict[str, Any] | None:
    """What this person can open to edit: the live row, or their own waiting
    one."""
    row = live(kind, key) or new(kind, key)
    if row is None or (row.get("kind") and row.get("added_by") != user_id):
        return None
    return row


def nodes(user_id: Any = None) -> dict[int, dict[str, Any]]:
    """Library items by id: the live ones, plus this person's waiting ones."""
    found = {n["id"]: n for n in DATA.content}
    for w in DATA.waiting:
        if w["kind"] == "library" and (user_id is None or w["added_by"] == user_id):
            found[w["id"]] = w
    return found


def place(node_id: Any, user_id: Any = None) -> str:
    """Where a library item sits, such as "Gearbox › Oil Change", counting the
    person's own waiting folders."""
    every = nodes(user_id)
    names: list[str] = []
    while node_id in every:
        names.insert(0, every[node_id]["title"])
        node_id = every[node_id]["parent_id"]
    return " › ".join(names) or "Library"


def top(row: dict[str, Any]) -> dict[str, Any]:
    """The submission a waiting item belongs to: the highest waiting folder or
    page above it, or itself."""
    if row["kind"] == "file":
        page = new("library", row["node_id"])
        return top(page) if page else row
    if row["kind"] != "library":
        return row
    parent = new("library", row["parent_id"])
    return top(parent) if parent else row


def inside(row: dict[str, Any]) -> list[dict[str, Any]]:
    """A waiting submission and everything in it, deepest first."""
    if row["kind"] != "library":
        return [row]
    found = []
    for w in DATA.waiting:
        if w["kind"] == "library" and w["parent_id"] == row["id"]:
            found += inside(w)
    found += [
        w for w in DATA.waiting if w["kind"] == "file" and w["node_id"] == row["id"]
    ]
    return found + [row]


def label(kind: str, row: dict[str, Any], user_id: Any = None) -> str:
    """What a submission is, in words."""
    if kind == "code":
        return f"Fault code {row['code']}"
    if kind == "part":
        return f"Spare part {row['part_no']}"
    if kind == "task_list":
        return f"Task list {row['number']} {row['name']}"
    if kind == "file":
        return f"File on {place(row['node_id'], user_id)}"
    return (
        f"{'Folder' if row['type'] == 'folder' else 'Page'} {place(row['id'], user_id)}"
    )


def queue() -> list[dict[str, Any]]:
    """Every submission waiting for an admin, oldest first. Each has its ref
    ("new:kind:key" or "change:kind:key"), what it is, its rows, who sent it
    and when."""
    found = [
        {
            "ref": f"new:{w['kind']}:{key_of(w['kind'], w)}",
            "kind": w["kind"],
            "what": "new",
            "row": w,
            "rows": inside(w),
            "by": w.get("added_by"),
            "at": str(w.get("added_at") or ""),
        }
        for w in DATA.waiting
        if top(w) is w
    ]
    for kind, rows in (
        ("code", DATA.codes.values()),
        ("part", DATA.parts),
        ("task_list", DATA.task_list_info.values()),
        ("library", DATA.content),
    ):
        found += [
            {
                "ref": f"change:{kind}:{key_of(kind, r)}",
                "kind": kind,
                "what": "edit",
                "row": r,
                "rows": [r],
                "by": r["pending"]["by"],
                "at": str(r["pending"]["at"]),
            }
            for r in rows
            if r.get("pending")
        ]
    return sorted(found, key=lambda s: s["at"])


def find(ref: str) -> dict[str, Any] | None:
    return next((s for s in queue() if s["ref"] == ref), None)


def mine(user_id: Any) -> list[dict[str, Any]]:
    """One person's waiting submissions."""
    return [s for s in queue() if s["by"] == user_id]


def stamp(submission: dict[str, Any]) -> str:
    """A short fingerprint of a submission as it is now, so an admin's decision
    is refused if the sender changed it after the admin opened it."""
    return hashlib.sha1(
        json.dumps(
            [
                {k: v for k, v in r.items() if k not in ("edits",)}
                for r in submission["rows"]
            ],
            sort_keys=True,
            default=str,
        ).encode()
    ).hexdigest()[:12]


def full(user_id: Any) -> str | None:
    """Why someone can't send another submission, or None if they can."""
    if len(mine(user_id)) >= LIMIT:
        return (
            f"⚠️ You have {LIMIT} things waiting for approval. Wait for some "
            "to be approved before sending more."
        )
    return None


async def tell_admins(sender: Any, text: str, ref: str) -> None:
    """A notification and push for each admin, except the sender, about a
    new submission."""
    try:
        for admin in {int(a) for a in DATA.admins} | (
            {int(SETTINGS.owner_id)} if SETTINGS.owner_id else set()
        ):
            if admin == sender.id:
                continue
            await push_note(
                await notes_add(
                    "waiting",
                    text,
                    "admin#approvals",
                    ref,
                    user_id=admin,
                    by_id=sender.id,
                )
            )
    except Exception as e:
        sentry_sdk.capture_exception(e)


async def tell_sender(user_id: Any, text: str, path: str = "") -> None:
    """Tell the sender what happened to their submission, on their devices
    too."""
    try:
        await push_note(await notes_add("decision", text, path, user_id=int(user_id)))
    except Exception as e:
        sentry_sdk.capture_exception(e)


async def submitted(user: Any, kind: str, row: dict[str, Any]) -> str:
    """Keep a new waiting row and tell the admins, unless it went inside the
    sender's own waiting folder or page, which they were already told about."""
    row = {**row, "kind": kind, "added_by": user.id}
    row.setdefault("added_at", local_now())
    DATA.waiting.append(row)
    if top(row) is row:
        await tell_admins(
            user,
            f"Waiting for approval: {label(kind, row, user.id)}\n\n"
            f"By: {user.full_name}",
            f"new:{kind}:{key_of(kind, row)}",
        )
    return "⏳ Sent for approval. Only you can see it until an admin approves it."


async def propose(
    user: Any, kind: str, row: dict[str, Any], values: dict[str, Any]
) -> str:
    """Keep a user's edit (values) of a live row until an admin decides, and
    tell the admins."""
    if row.get("pending"):
        return "⏳ A change to this is already waiting for approval."
    problem = full(user.id)
    if problem:
        return problem
    pending = {
        "by": user.id,
        "at": local_now().strftime("%Y-%m-%d %H:%M"),
        "values": values,
    }
    await pending_set(kind, key_of(kind, row), pending)
    row["pending"] = pending
    await tell_admins(
        user,
        f"Edit waiting for approval: {label(kind, row)}\n\nBy: {user.full_name}",
        f"change:{kind}:{key_of(kind, row)}",
    )
    return "⏳ Sent for approval. It stays as it is until an admin approves it."


async def drop_change(kind: str, row: dict[str, Any], why: str) -> None:
    """Throw away a row's waiting edit because an admin changed or removed
    it first, and tell the sender."""
    pending = row.get("pending")
    if not pending:
        return
    row["pending"] = None
    await pending_set(kind, key_of(kind, row), None)
    await notes_drop(f"change:{kind}:{key_of(kind, row)}")
    await tell_sender(
        pending["by"],
        f"Declined: your edit of {label(kind, row)}\n\nWhy: {why}",
    )


async def throw_away(submission: dict[str, Any]) -> None:
    """Delete a declined or withdrawn new submission and everything in it,
    with its admins' notifications and its files' stored copies."""
    rows = submission["rows"]
    for r in rows:
        await notes_drop(f"new:{r['kind']}:{key_of(r['kind'], r)}")
    for kind in ("file", "library", "code", "part", "task_list"):
        await waiting_delete(kind, [key_of(kind, r) for r in rows if r["kind"] == kind])
    for f in (r for r in rows if r["kind"] == "file"):
        try:
            if SETTINGS.r2_bucket:
                await r2("DELETE", f["path"])
            elif SETTINGS.files_dir:
                (Path(SETTINGS.files_dir) / f["path"]).unlink(missing_ok=True)
        except Exception as e:
            sentry_sdk.capture_exception(e)
    DATA.waiting[:] = [w for w in DATA.waiting if not any(w is r for r in rows)]


async def withdraw(user: Any, ref: str) -> str:
    """The sender takes back a submission that's still waiting."""
    submission = find(ref)
    if not submission or submission["by"] != user.id:
        return "ℹ️ That isn't waiting any more."
    await notes_drop(ref)
    if submission["what"] == "new":
        await throw_away(submission)
    else:
        row = submission["row"]
        row["pending"] = None
        await pending_set(submission["kind"], key_of(submission["kind"], row), None)
    return "✅ Withdrawn."


async def decide(
    admin: Any, ref: str, seen: str, approve: bool, reason: str = ""
) -> str:
    """An admin approves or declines a submission they've seen (seen is its
    stamp then). Returns what to tell them."""
    from .publish import publish

    submission = find(ref)
    if not submission:
        return "ℹ️ Someone has already dealt with that."
    if not is_admin(admin.id):
        return "⚠️ Only admins can do that."
    if submission["by"] == admin.id:
        return "⚠️ You can't approve or decline your own."
    if stamp(submission) != seen:
        return (
            f"⚠️ {DATA.names.get(submission['by'], 'They')} changed this since you "
            "opened it. Have another look."
        )
    kind, row = submission["kind"], submission["row"]
    what = label(kind, row, submission["by"])
    sender = SimpleNamespace(
        id=submission["by"], full_name=DATA.names.get(submission["by"]), username=None
    )
    change = submission["what"]
    of = "your edit of " if change == "edit" else ""
    if not approve:
        if not reason.strip():
            return "⚠️ Say why, so they know."
        await notes_drop(ref)
        if change == "new":
            await throw_away(submission)
        else:
            row["pending"] = None
            await pending_set(kind, key_of(kind, row), None)
        await tell_sender(
            submission["by"],
            f"Declined: {of}{what}\n\nWhy: {reason.strip()}",
        )
        return f"✅ Declined · {what}"

    problem, path = await publish(admin, sender, submission)
    if problem:
        return problem
    await notes_drop(ref)
    await tell_sender(submission["by"], f"Approved: {of}{what}", path)
    return f"✅ Approved · {what}"
