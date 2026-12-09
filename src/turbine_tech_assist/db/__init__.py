"""The Turbine Tech Assist's database: codes, parts, content, users and settings."""

from .accounts import (
    WEB_IDS,
    account_add,
    account_failed,
    account_get,
    account_update,
    email_mute_toggle,
    email_muted,
)
from .codes import (
    fault_code_add,
)
from .content import (
    attachment_add,
    attachment_status,
    attachments_remove,
    content_add,
    content_delete,
    content_update,
)
from .core import (
    close_db,
    db_session,
    delete_entry,
    get_db_pool,
    get_neighbours,
)
from .deletes import (
    delete_request_add,
    delete_request_remove,
)
from .export import (
    EXPORT_TABLES,
    db_export,
    db_tables,
)
from .io_boards import (
    io_boards_replace,
)
from .parts import (
    part_add,
    part_update,
)
from .schema import (
    init_turbine_tech_assist_db,
)
from .settings import (
    setting_mark,
    setting_toggle,
)
from .task_lists import (
    task_list_add,
    task_lists_replace,
)
from .users import (
    admin_add,
    admin_remove,
    request_add,
    request_remove,
    user_add,
    user_approve,
    user_get,
    user_notifications_get,
    user_notifications_toggle,
    user_revoke,
    users_get,
)
from .wtgs import (
    wtgs_replace,
)

__all__ = [
    "WEB_IDS",
    "account_add",
    "account_failed",
    "account_get",
    "account_update",
    "email_mute_toggle",
    "email_muted",
    "fault_code_add",
    "close_db",
    "db_session",
    "delete_entry",
    "get_db_pool",
    "get_neighbours",
    "delete_request_add",
    "delete_request_remove",
    "EXPORT_TABLES",
    "db_export",
    "db_tables",
    "io_boards_replace",
    "attachment_add",
    "attachment_status",
    "attachments_remove",
    "content_add",
    "content_delete",
    "content_update",
    "part_add",
    "part_update",
    "init_turbine_tech_assist_db",
    "setting_mark",
    "setting_toggle",
    "admin_add",
    "admin_remove",
    "request_add",
    "request_remove",
    "user_add",
    "user_approve",
    "user_get",
    "user_notifications_get",
    "user_notifications_toggle",
    "user_revoke",
    "users_get",
    "task_list_add",
    "task_lists_replace",
    "wtgs_replace",
]
