"""Creating the tables and loading everything into memory on start."""

import json
import logging
from typing import Any

from ..settings import SETTINGS
from ..store import DATA
from .core import db_session
from .feedback import feedback_counts
from .notifications import notes_count
from .wtgs import WTG_FIELDS, WTG_MARKS

TABLES = (
    """CREATE TABLE IF NOT EXISTS codes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        code VARCHAR(50) NOT NULL UNIQUE,
        advice TEXT,
        parts TEXT,
        added_by BIGINT NULL,
        added_at DATETIME NULL DEFAULT CURRENT_TIMESTAMP,
        edits JSON NULL,
        status VARCHAR(8) NOT NULL DEFAULT 'live',
        pending JSON NULL
    )""",
    """CREATE TABLE IF NOT EXISTS users (
        user_id BIGINT PRIMARY KEY,
        email VARCHAR(255) NOT NULL UNIQUE,
        name VARCHAR(100) NOT NULL,
        password_hash VARCHAR(255) NOT NULL,
        verified TINYINT NOT NULL DEFAULT 0,
        failed_logins INT NOT NULL DEFAULT 0,
        locked_until DATETIME NULL,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        is_admin TINYINT NOT NULL DEFAULT 0,
        is_approved TINYINT NOT NULL DEFAULT 0,
        last_login DATETIME NULL,
        notes_seen INT NULL,
        notes_hidden TEXT NULL,
        request VARCHAR(10) NULL,
        invited_by BIGINT NULL,
        new_name VARCHAR(100) NULL,
        push TEXT NULL,
        devices MEDIUMTEXT NULL,
        passkeys TEXT NULL
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS parts (
        id INT AUTO_INCREMENT PRIMARY KEY,
        part_no VARCHAR(20) NOT NULL,
        stock_no VARCHAR(20) DEFAULT NULL,
        location VARCHAR(40) DEFAULT NULL,
        description VARCHAR(160) NOT NULL,
        added_by BIGINT NULL,
        added_at DATETIME NULL DEFAULT CURRENT_TIMESTAMP,
        edits JSON NULL,
        status VARCHAR(8) NOT NULL DEFAULT 'live',
        pending JSON NULL,
        UNIQUE KEY part_no (part_no)
    )""",
    """CREATE TABLE IF NOT EXISTS library (
        id INT AUTO_INCREMENT PRIMARY KEY,
        parent_id INT NULL,
        type VARCHAR(10) NOT NULL,
        title VARCHAR(255) NOT NULL,
        body TEXT NULL,
        sort_order INT NOT NULL DEFAULT 0,
        verified TINYINT NOT NULL DEFAULT 0,
        added_by BIGINT NULL,
        added_at DATETIME NULL DEFAULT CURRENT_TIMESTAMP,
        edits JSON NULL,
        status VARCHAR(8) NOT NULL DEFAULT 'live',
        pending JSON NULL,
        KEY parent_order (parent_id, sort_order),
        FOREIGN KEY (parent_id) REFERENCES library (id)
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS attachments (
        id INT AUTO_INCREMENT PRIMARY KEY,
        node_id INT NULL,
        type VARCHAR(10) NOT NULL,
        path VARCHAR(255) NULL,
        status VARCHAR(10) NOT NULL DEFAULT 'saved',
        caption VARCHAR(1024) NULL,
        sort_order INT NOT NULL DEFAULT 0,
        added_by BIGINT NULL,
        added_at DATETIME NULL DEFAULT CURRENT_TIMESTAMP,
        KEY node_order (node_id, sort_order),
        FOREIGN KEY (node_id) REFERENCES library (id) ON DELETE CASCADE
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS wtgs (
        wtg VARCHAR(32) PRIMARY KEY,
        serial VARCHAR(64) NULL,
        ip VARCHAR(64) NULL,
        latitude DOUBLE NULL,
        longitude DOUBLE NULL,
        aviation_light TINYINT NOT NULL DEFAULT 0,
        navigation_light TINYINT NOT NULL DEFAULT 0,
        fog_horn TINYINT NOT NULL DEFAULT 0,
        wave_radar TINYINT NOT NULL DEFAULT 0,
        bank_height DOUBLE NULL,
        sort_order INT NOT NULL DEFAULT 0
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS task_lists (
        number INT PRIMARY KEY,
        name VARCHAR(160) NOT NULL,
        added_by BIGINT NULL,
        added_at DATETIME NULL DEFAULT CURRENT_TIMESTAMP,
        edits JSON NULL,
        status VARCHAR(8) NOT NULL DEFAULT 'live',
        pending JSON NULL
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS vessels (
        id INT AUTO_INCREMENT PRIMARY KEY,
        name VARCHAR(60) NOT NULL UNIQUE,
        draft DOUBLE NOT NULL,
        sail_time VARCHAR(5) NULL,
        added_by BIGINT NULL,
        added_at DATETIME NULL DEFAULT CURRENT_TIMESTAMP
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS site_settings (
        name VARCHAR(40) PRIMARY KEY,
        value MEDIUMTEXT NOT NULL
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS feedback (
        id INT AUTO_INCREMENT PRIMARY KEY,
        thread_id INT NULL,
        title VARCHAR(100) NULL,
        user_id BIGINT NOT NULL,
        from_owner TINYINT NOT NULL DEFAULT 0,
        message TEXT NOT NULL,
        sent_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        read_at DATETIME NULL,
        KEY thread_id (thread_id)
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS stats (
        kind VARCHAR(10) NOT NULL,
        name VARCHAR(100) NOT NULL,
        hits INT NOT NULL DEFAULT 0,
        found INT NOT NULL DEFAULT 0,
        last_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (kind, name)
    ) DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notifications (
        id INT AUTO_INCREMENT PRIMARY KEY,
        kind VARCHAR(10) NOT NULL,
        user_id BIGINT NULL,
        by_id BIGINT NULL,
        text TEXT NOT NULL,
        path VARCHAR(255) NOT NULL DEFAULT '',
        undo_ref VARCHAR(64) NULL,
        sent_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        KEY user_id (user_id)
    ) DEFAULT CHARSET=utf8mb4""",
)


def loaded(value: Any) -> Any:
    """A JSON column as Python, or None when it's empty."""
    return json.loads(value) if value else None


async def init_turbine_tech_assist_db() -> None:
    codes = {}
    admins = {}
    names = {}
    parts = []
    requests: dict[str, dict[Any, Any]] = {"access": {}, "name": {}}
    waiting: list[dict[str, Any]] = []
    devices: dict[int, list[dict[str, Any]]] = {}
    passkeys: dict[int, list[dict[str, Any]]] = {}

    DATA.clear()

    try:
        async with db_session() as cur:
            for table in TABLES:
                await cur.execute(table)

            await cur.execute(
                "SELECT id, code, advice, parts, added_by, added_at, edits, status, "
                "pending FROM codes"
            )
            for record in await cur.fetchall():
                row = {
                    "id": record["id"],
                    "code": record["code"],
                    "advice": record["advice"],
                    "parts": record["parts"],
                    "added_by": record.get("added_by"),
                    "added_at": record.get("added_at"),
                    "edits": json.loads(record["edits"]) if record.get("edits") else [],
                    "pending": loaded(record.get("pending")),
                }
                if record.get("status") == "waiting":
                    waiting.append({**row, "kind": "code"})
                else:
                    codes[str(record["code"]).strip()] = row

            await cur.execute(
                "SELECT user_id, name, email, is_admin, devices, passkeys FROM users"
            )
            owner_email = str(SETTINGS.owner_email or "").strip().lower()
            for record in await cur.fetchall():
                names[int(record["user_id"])] = record["name"]
                if record.get("devices"):
                    devices[int(record["user_id"])] = json.loads(record["devices"])
                if record.get("passkeys"):
                    passkeys[int(record["user_id"])] = json.loads(record["passkeys"])
                if record["is_admin"]:
                    admins[int(record["user_id"])] = record["name"]
                if owner_email and record.get("email") == owner_email:
                    SETTINGS.owner_id = str(record["user_id"])

            await cur.execute(
                "SELECT user_id FROM users WHERE is_approved = 1 OR is_admin = 1"
            )
            approved = {int(r["user_id"]) for r in await cur.fetchall()}

            await cur.execute(
                "SELECT id, part_no, stock_no, location, description, added_by, "
                "added_at, edits, status, pending FROM parts"
            )
            for r in await cur.fetchall():
                row = {
                    "id": r["id"],
                    "part_no": r["part_no"],
                    "stock_no": r.get("stock_no") or "",
                    "location": r.get("location") or "",
                    "description": r["description"],
                    "added_by": r.get("added_by"),
                    "added_at": r.get("added_at"),
                    "edits": json.loads(r["edits"]) if r.get("edits") else [],
                    "pending": loaded(r.get("pending")),
                }
                if r.get("status") == "waiting":
                    waiting.append({**row, "kind": "part"})
                else:
                    parts.append(row)

            await cur.execute(
                "SELECT user_id, request, name FROM users WHERE request IS NOT NULL"
            )
            for r in await cur.fetchall():
                if r["request"] in requests:
                    uid = int(r["user_id"])
                    requests[r["request"]][uid] = r["name"] or str(uid)

            await cur.execute(
                "SELECT user_id, new_name FROM users WHERE new_name IS NOT NULL"
            )
            for r in await cur.fetchall():
                requests["name"][int(r["user_id"])] = r["new_name"]

        DATA.codes = codes
        DATA.names = names
        DATA.devices = devices
        DATA.passkeys = passkeys
        DATA.admins = admins
        DATA.approved = approved
        DATA.parts = parts
        DATA.requests = requests
        DATA.waiting = waiting

        try:
            async with db_session() as cur:
                await cur.execute(
                    "SELECT id, parent_id, type, title, body, sort_order, "
                    "added_by, added_at, edits, status, pending FROM library "
                    "ORDER BY sort_order, id"
                )
                nodes = []
                for n in await cur.fetchall():
                    row = {
                        **{k: v for k, v in n.items() if k != "status"},
                        "edits": json.loads(n["edits"]) if n.get("edits") else [],
                        "pending": loaded(n.get("pending")),
                    }
                    if n.get("status") == "waiting":
                        DATA.waiting.append({**row, "kind": "library"})
                    else:
                        nodes.append(row)
                await cur.execute(
                    "SELECT id, node_id, type, path, status, added_by, added_at "
                    "FROM attachments "
                    "WHERE node_id IS NOT NULL "
                    "ORDER BY sort_order, id"
                )
                attachments = []
                for a in await cur.fetchall():
                    if a["status"] == "waiting":
                        DATA.waiting.append({**a, "kind": "file"})
                    else:
                        attachments.append(a)
                DATA.content = nodes
                DATA.attachments = attachments
                DATA.content_loaded = True
        except Exception:
            logging.exception("Turbine Tech Assist content failed to load")

        try:
            async with db_session() as cur:
                await cur.execute(
                    f"SELECT wtg, {', '.join(WTG_FIELDS)} FROM wtgs "
                    "ORDER BY sort_order, wtg"
                )
                DATA.turbines = {
                    r["wtg"]: {
                        k: bool(r.get(k)) if k in WTG_MARKS else r.get(k)
                        for k in WTG_FIELDS
                    }
                    for r in await cur.fetchall()
                }
        except Exception:
            logging.exception("Turbine Tech Assist turbines failed to load")

        try:
            async with db_session() as cur:
                await cur.execute(
                    "SELECT number, name, added_by, added_at, edits, status, pending "
                    "FROM task_lists ORDER BY number"
                )
                for r in await cur.fetchall():
                    row = {
                        "number": int(r["number"]),
                        "name": r["name"],
                        "added_by": r.get("added_by"),
                        "added_at": r.get("added_at"),
                        "edits": json.loads(r["edits"]) if r.get("edits") else [],
                        "pending": loaded(r.get("pending")),
                    }
                    if r.get("status") == "waiting":
                        DATA.waiting.append({**row, "kind": "task_list"})
                    else:
                        DATA.task_lists[row["number"]] = row["name"]
                        DATA.task_list_info[row["number"]] = row
        except Exception:
            logging.exception("Turbine Tech Assist task lists failed to load")

        try:
            async with db_session() as cur:
                await cur.execute(
                    "SELECT id, name, draft, sail_time, added_by, added_at FROM vessels "
                    "ORDER BY name"
                )
                DATA.vessels = [
                    {**r, "id": int(r["id"]), "draft": float(r["draft"])}
                    for r in await cur.fetchall()
                ]
                await cur.execute("SELECT name, value FROM site_settings")
                saved = {r["name"]: r["value"] for r in await cur.fetchall()}
                DATA.keel_clearance = float(
                    saved.get("keel_clearance", DATA.keel_clearance)
                )
                DATA.invites = json.loads(saved.get("invites", "{}"))
                DATA.viewers = json.loads(saved.get("viewers", "[]"))
                DATA.msl_above_cd = (
                    float(saved["msl_above_cd"]) if "msl_above_cd" in saved else None
                )
                DATA.map_layers = {
                    name.removeprefix("map:"): (
                        json.loads(value)["at"],
                        json.loads(value)["data"],
                    )
                    for name, value in saved.items()
                    if name.startswith("map:")
                }
        except Exception:
            logging.exception("Turbine Tech Assist vessels failed to load")

        try:
            await feedback_counts()
            await notes_count()
        except Exception:
            logging.exception("Turbine Tech Assist notifications failed to load")

        print(
            f"✅ Turbine Tech Assist database ready: {len(codes)} codes, "
            f"{len(parts)} parts, "
            f"{len(DATA.content)} content items, "
            f"{len(DATA.turbines)} turbines, "
            f"{len(DATA.task_lists)} task lists, "
            f"{len(admins)} admins, {len(approved)} users"
        )

    except Exception:
        logging.exception("Turbine Tech Assist DB init failed")
