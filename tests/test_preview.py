from types import SimpleNamespace

import pytest

from turbine_tech_assist import preview

LIVE = "mysql://u:p@live.example.com:3306/site"
LOCAL = "mysql://root:p@127.0.0.1:3306/preview"


class Cursor:
    def __init__(self, log, tables=None):
        self.log, self.tables, self.description, self.result = log, tables or {}, [], []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, query):
        self.log.append(query)
        if query == "SHOW TABLES":
            self.result = [(t,) for t in self.tables]
        elif query.startswith("SHOW CREATE TABLE"):
            table = query.split("`")[1]
            self.result = [(table, f"CREATE TABLE `{table}` (id INT)")]
        elif query.startswith("SELECT * FROM"):
            columns, rows = self.tables[query.split("`")[1]]
            self.description = [(c,) for c in columns]
            self.result = rows

    async def executemany(self, query, rows):
        self.log.append((query, list(rows)))

    async def fetchall(self):
        return self.result

    async def fetchone(self):
        return self.result[0]


class Connection:
    def __init__(self, cursor):
        self._cursor, self.closed, self.committed = cursor, False, False

    def cursor(self):
        return self._cursor

    async def commit(self):
        self.committed = True

    def close(self):
        self.closed = True


@pytest.fixture
def setup(monkeypatch):
    for key in ("DB_URL", "PREVIEW_DB_URL", "PREVIEW_SOURCE_DB_URL", "SECRET_KEY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(preview, "load_dotenv", lambda *a, **k: None)
    reads, writes, started = [], [], {}
    tables = {"codes": (["id", "code"], [(1, "E100"), (2, "E200")]), "users": ([], [])}
    connections = {
        "live.example.com": Connection(Cursor(reads, tables)),
        "127.0.0.1": Connection(Cursor(writes)),
    }

    async def connect(**kwargs):
        return connections[kwargs["host"]]

    async def start(prefix, **options):
        started.update(options, prefix=prefix)
        raise ValueError("stop here")

    monkeypatch.setattr(preview.aiomysql, "connect", connect)
    monkeypatch.setattr(preview, "start_turbine_tech_assist", start)
    return SimpleNamespace(
        reads=reads, writes=writes, started=started, connections=connections
    )


async def test_it_copies_live_read_only_then_runs_in_test_mode(setup, monkeypatch):
    monkeypatch.setenv("DB_URL", LIVE)
    monkeypatch.setenv("PREVIEW_DB_URL", LOCAL)

    assert await preview.main([]) == 1

    assert setup.reads[0] == "SET SESSION TRANSACTION READ ONLY"
    assert not any("DROP" in str(q) or "INSERT" in str(q) for q in setup.reads)
    assert setup.writes[:3] == [
        "DROP DATABASE IF EXISTS `preview`",
        "CREATE DATABASE `preview` CHARACTER SET utf8mb4",
        "USE `preview`",
    ]
    assert (
        "INSERT INTO `codes` (`id`, `code`) VALUES (%s, %s)",
        [(1, "E100"), (2, "E200")],
    ) in setup.writes
    assert setup.connections["127.0.0.1"].committed
    assert all(c.closed for c in setup.connections.values())
    s = setup.started
    assert s["db_url"] == LOCAL and s["test_mode"] is True
    assert s["smtp_user"] == s["smtp_password"] == s["r2_access_key_id"] == ""
    assert len(s["secret_key"]) == 64


async def test_the_copy_can_come_from_a_separate_live_setting(setup, monkeypatch):
    monkeypatch.setenv("TTA_DB_URL", "mysql://root:p@127.0.0.1:3306/dev")
    monkeypatch.setenv("TTA_PREVIEW_SOURCE_DB_URL", LIVE)
    monkeypatch.setenv("TTA_PREVIEW_DB_URL", LOCAL)

    await preview.main(["--prefix", "TTA_"])

    assert "SHOW TABLES" in setup.reads
    assert setup.started["prefix"] == "TTA_"


async def test_no_copy_runs_on_the_last_copy(setup, monkeypatch):
    monkeypatch.setenv("DB_URL", LIVE)
    monkeypatch.setenv("PREVIEW_DB_URL", LOCAL)

    await preview.main(["--no-copy"])

    assert setup.reads == setup.writes == []
    assert setup.started["db_url"] == LOCAL


@pytest.mark.parametrize(
    ("target", "problem"),
    [
        (None, "PREVIEW_DB_URL to a database on this computer"),
        ("mysql://u:p@other.example.com/preview", "must be on this computer"),
        ("mysql://root:p@127.0.0.1:3306/", "needs a database name"),
        ("mysql://root:p@127.0.0.1:3306/bad-name", "needs a database name"),
    ],
)
async def test_it_refuses_anything_but_a_local_database(
    setup, monkeypatch, capsys, target, problem
):
    monkeypatch.setenv("DB_URL", LIVE)
    if target:
        monkeypatch.setenv("PREVIEW_DB_URL", target)

    assert await preview.main([]) == 1

    assert problem in capsys.readouterr().out
    assert setup.reads == setup.writes == [] and not setup.started


async def test_it_never_copies_a_database_onto_itself(setup, monkeypatch, capsys):
    monkeypatch.setenv("DB_URL", LOCAL)
    monkeypatch.setenv("PREVIEW_DB_URL", "mysql://other:x@127.0.0.1/preview")

    assert await preview.main([]) == 1

    assert "can't be the live one" in capsys.readouterr().out
    assert setup.writes == []
