"""Adding, changing and removing the boats crews use: their draft and when they
sail."""

import re
from typing import Any

from ..db import setting_save, vessel_add, vessel_remove, vessel_update
from ..helpers import is_owner
from ..store import DATA
from . import actor_name
from .deletes import request_delete

MAX_NAME = 60
DRAFTS = (0.1, 10.0)
SAIL_HOURS = 10
CLEARANCES = (0.0, 5.0)


def check_vessel(
    name: str,
    draft: str,
    sail_time: str = "",
    keep: dict[str, Any] | None = None,
) -> tuple[str, float | None, str | None, str]:
    """A typed name, draft and sail time, tidied and checked. Returns the name, the
    draft in metres, the sail time as HH:MM (None if blank), and why it can't be
    saved (empty when it can). keep is the vessel being changed, so its own name
    doesn't count as taken."""
    name = " ".join(name.split())
    try:
        metres = round(float(draft.replace(",", ".").removesuffix("m").strip()), 2)
    except ValueError:
        return name, None, None, "⚠️ The draft must be a number of metres, like 1.8."
    if not name or len(name) > MAX_NAME:
        return name, None, None, f"⚠️ The name must be 1 to {MAX_NAME} characters."
    if not DRAFTS[0] <= metres <= DRAFTS[1]:
        return (
            name,
            None,
            None,
            f"⚠️ The draft must be {DRAFTS[0]} to {DRAFTS[1]:g} m.",
        )
    sail = None
    typed = sail_time.strip().lower().replace(".", ":").replace(" ", "")
    if typed:
        match = re.fullmatch(r"(\d{1,2})(?::?(\d{2}))?(am|pm)?", typed)
        hour = int(match.group(1)) if match else 99
        minute = int(match.group(2) or 0) if match else 0
        if match and match.group(3):
            pm = 12 if match.group(3) == "pm" else 0
            hour = 99 if hour > 12 else hour % 12 + pm
        if hour > 23 or minute > 59:
            return (
                name,
                None,
                None,
                "⚠️ The sail time must be a time of day, like 06:00 or 7pm.",
            )
        sail = f"{hour:02d}:{minute:02d}"
    if any(
        v["name"].casefold() == name.casefold() and v is not keep for v in DATA.vessels
    ):
        return name, None, None, f"⚠️ There's already a vessel called {name}."
    return name, metres, sail, ""


async def add_vessel(
    user: Any, name: str, draft: str, sail_time: str = ""
) -> tuple[dict[str, Any] | None, str]:
    """Add a vessel. Returns it, or None and why it wasn't added."""
    name, metres, sail, problem = check_vessel(name, draft, sail_time)
    if metres is None:
        return None, problem
    added_by = actor_name(user)
    new_id = await vessel_add(name, metres, sail, added_by)
    if not new_id:
        return None, f"⚠️ There's already a vessel called {name}."
    vessel = {
        "id": new_id,
        "name": name,
        "draft": metres,
        "sail_time": sail,
        "added_by": added_by,
    }
    vessels = DATA.vessels
    vessels.append(vessel)
    vessels.sort(key=lambda v: v["name"].casefold())
    return vessel, f"✅ Added {name}: {metres:g} m draft."


async def change_vessel(
    vessel: dict[str, Any], name: str, draft: str, sail_time: str = ""
) -> tuple[bool, str]:
    """Change a vessel's name, draft or sail time. Returns whether it was saved and
    why not."""
    name, metres, sail, problem = check_vessel(name, draft, sail_time, keep=vessel)
    if metres is None:
        return False, problem
    if (name, metres, sail) == (
        vessel["name"],
        vessel["draft"],
        vessel.get("sail_time"),
    ):
        return False, "ℹ️ Nothing changed."
    await vessel_update(vessel["id"], name, metres, sail)
    vessel.update(name=name, draft=metres, sail_time=sail)
    DATA.vessels.sort(key=lambda v: v["name"].casefold())
    return True, f"✅ Saved {name}."


async def remove_vessel(user: Any, vessel: dict[str, Any]) -> str:
    """Remove a vessel if the owner asks, or ask the owner for anyone else."""
    if not is_owner(user.id):
        return await request_delete(user, "vessel", vessel["id"], vessel["name"])
    await vessel_remove(vessel["id"])
    DATA.vessels = [v for v in DATA.vessels if v is not vessel]
    return f"✅ Removed {vessel['name']}."


async def change_keel_clearance(typed: str) -> tuple[bool, str]:
    """Change the water every vessel needs under its keel. Returns whether it was
    saved and why not."""
    try:
        metres = round(float(typed.replace(",", ".").removesuffix("m").strip()), 2)
    except ValueError:
        return False, "⚠️ Under the keel must be a number of metres, like 1.0."
    if not CLEARANCES[0] <= metres <= CLEARANCES[1]:
        return False, f"⚠️ Under the keel must be 0 to {CLEARANCES[1]:g} m."
    if metres == DATA.keel_clearance:
        return False, "ℹ️ Nothing changed."
    await setting_save("keel_clearance", str(metres))
    DATA.keel_clearance = metres
    return True, f"✅ Vessels now need {metres:g} m under the keel."
