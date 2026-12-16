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
        default_factory=lambda: {"access": {}, "admin": {}, "name": {}}
    )
    delete_requests: dict[int, Row] = field(default_factory=dict)
    feedback_unread: int = 0
    unseen_replies: dict[int, int] = field(default_factory=dict)
    unread_notes: dict[int, int] = field(default_factory=dict)

    def owner_waiting(self, owner_id: int) -> int:
        """What waits for the owner on the Admin badge: requests, delete requests,
        unread feedback and their new notifications."""
        return (
            sum(len(r) for r in self.requests.values())
            + len(self.delete_requests)
            + self.feedback_unread
            + self.unread_notes.get(owner_id, 0)
        )

    def clear(self) -> None:
        """Back to empty, as before the database is loaded."""
        vars(self).update(vars(Store()))


DATA = Store()
