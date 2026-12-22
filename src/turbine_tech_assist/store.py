"""Everything the site loads from the database when it starts, kept in memory so
pages and searches don't wait on the database. Each change is saved to the
database first, then made here too."""

from dataclasses import dataclass, field
from typing import Any

Row = dict[str, Any]


@dataclass
class Store:
    codes: dict[str, Row] = field(default_factory=dict)
    parts: list[Row] = field(default_factory=list)
    task_lists: dict[int, str] = field(default_factory=dict)
    turbines: dict[str, Row] = field(default_factory=dict)
    content: list[Row] = field(default_factory=list)
    attachments: list[Row] = field(default_factory=list)
    content_loaded: bool = False
    vessels: list[Row] = field(default_factory=list)
    keel_clearance: float = 1.0
    msl_above_cd: float | None = None
    invites: dict[str, Row] = field(default_factory=dict)
    viewers: list[Row] = field(default_factory=list)
    map_layers: dict[str, tuple[float, Any]] = field(default_factory=dict)
    names: dict[int, str] = field(default_factory=dict)
    admins: dict[int, str | None] = field(default_factory=dict)
    devices: dict[int, list[Row]] = field(default_factory=dict)
    passkeys: dict[int, list[Row]] = field(default_factory=dict)
    approved: set[int] = field(default_factory=set)
    requests: dict[str, dict[int, str]] = field(
        default_factory=lambda: {"access": {}, "name": {}}
    )
    task_list_info: dict[int, Row] = field(default_factory=dict)
    waiting: list[Row] = field(default_factory=list)
    feedback_unread: int = 0
    unseen_replies: dict[int, int] = field(default_factory=dict)
    unread_notes: dict[int, int] = field(default_factory=dict)
    people_unread: int = 0

    def submissions(self) -> int:
        """How many submissions wait for an admin: new items, and waiting edits
        on live ones. A new folder or page and everything in it is
        one; a file added to a live page is one of its own."""
        new_nodes = {w["id"] for w in self.waiting if w["kind"] == "library"}
        return sum(
            1
            for w in self.waiting
            if w.get("node_id" if w["kind"] == "file" else "parent_id") not in new_nodes
        ) + sum(
            1
            for rows in (
                self.codes.values(),
                self.parts,
                self.content,
                self.task_list_info.values(),
            )
            for r in rows
            if r.get("pending")
        )

    def admin_waiting(self, owner: bool) -> int:
        """What waits for an admin on the Admin badge: submissions, and for the
        owner also access and name requests, unread feedback and who's joined."""
        return self.submissions() + (
            sum(len(r) for r in self.requests.values())
            + self.feedback_unread
            + self.people_unread
            if owner
            else 0
        )

    def clear(self) -> None:
        """Back to empty, as before the database is loaded."""
        vars(self).update(vars(Store()))


DATA = Store()
