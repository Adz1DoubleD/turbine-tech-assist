"""The Turbine Tech Assist's database: codes, parts, content, users and settings."""

from .accounts import (
    account_add,
    account_emails,
    account_failed,
    account_get,
    account_update,
    alert_choices,
    alert_choices_save,
    push_drop,
    push_forget,
    push_save,
)
from .codes import (
    fault_code_add,
)
from .content import (
    attachment_add,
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
from .devices import devices_save, passkeys_save
from .export import (
    EXPORT_TABLES,
    db_export,
    db_tables,
)
from .feedback import (
    feedback_add,
    feedback_get,
    feedback_read,
)
from .notifications import (
    ALERTS,
    CHANGES,
    deletes_count,
    deletes_get,
    notes_add,
    notes_get,
    notes_hide,
    notes_read,
    push_people,
    push_targets,
)
from .parts import (
    part_add,
    part_update,
)
from .schema import (
    init_turbine_tech_assist_db,
)
from .stats import (
    stat_add,
    stats_get,
)
from .task_lists import (
    task_list_add,
    task_lists_replace,
)
from .users import (
    admin_add,
    admin_remove,
    name_request,
    request_add,
    request_remove,
    user_add,
    user_approve,
    user_get,
    user_rename,
    user_revoke,
    user_seen,
    users_get,
)
from .vessels import (
    setting_save,
    vessel_add,
    vessel_remove,
    vessel_update,
)
from .wtgs import (
    WTG_FIELDS,
    WTG_MARKS,
    wtg_bank_set,
    wtgs_replace,
)

__all__ = [
    "account_add",
    "account_emails",
    "account_failed",
    "account_get",
    "account_update",
    "alert_choices",
    "alert_choices_save",
    "push_drop",
    "push_save",
    "push_forget",
    "devices_save",
    "passkeys_save",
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
    "feedback_add",
    "feedback_get",
    "feedback_read",
    "ALERTS",
    "CHANGES",
    "deletes_count",
    "deletes_get",
    "push_people",
    "push_targets",
    "notes_add",
    "notes_get",
    "notes_hide",
    "notes_read",
    "stat_add",
    "stats_get",
    "attachment_add",
    "attachments_remove",
    "content_add",
    "content_delete",
    "content_update",
    "part_add",
    "part_update",
    "init_turbine_tech_assist_db",
    "admin_add",
    "admin_remove",
    "name_request",
    "request_add",
    "request_remove",
    "user_add",
    "user_approve",
    "user_get",
    "user_rename",
    "user_seen",
    "user_revoke",
    "users_get",
    "task_list_add",
    "task_lists_replace",
    "vessel_add",
    "vessel_remove",
    "vessel_update",
    "wtgs_replace",
    "wtg_bank_set",
    "setting_save",
    "WTG_FIELDS",
    "WTG_MARKS",
]
