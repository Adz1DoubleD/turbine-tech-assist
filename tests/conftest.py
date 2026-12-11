import copy
import sys
from unittest.mock import AsyncMock

import pytest

import example_content
from turbine_tech_assist.settings import SETTINGS
from turbine_tech_assist.store import DATA


class FakeCursor:
    def __init__(
        self, *, fetchone=None, fetchall=None, rowcount=1, lastrowid=7, error=None
    ):
        self.fetchone_values = list(fetchone or [])
        self.fetchall_values = list(fetchall or [])
        self.rowcount = rowcount
        self.lastrowid = lastrowid
        self.error = error
        self.calls = []
        self._fetchone_index = 0
        self._fetchall_index = 0
        self.execute = AsyncMock(side_effect=self._execute)
        self.fetchone = AsyncMock(side_effect=self._fetchone)
        self.fetchall = AsyncMock(side_effect=self._fetchall)

    async def _execute(self, *args):
        self.calls.append(args)
        if self.error:
            raise self.error

    async def _fetchone(self):
        if self._fetchone_index >= len(self.fetchone_values):
            return None
        value = self.fetchone_values[self._fetchone_index]
        self._fetchone_index += 1
        if isinstance(value, Exception):
            raise value
        return value

    async def _fetchall(self):
        if self._fetchall_index >= len(self.fetchall_values):
            return []
        value = self.fetchall_values[self._fetchall_index]
        self._fetchall_index += 1
        if isinstance(value, Exception):
            raise value
        return value


class FakeSession:
    def __init__(self, cursor):
        self.cursor = cursor

    async def __aenter__(self):
        return self.cursor

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def __call__(self):
        return self


@pytest.fixture
def make_cursor():
    return FakeCursor


@pytest.fixture
def patch_session(monkeypatch):
    def _patch(module, cursor):
        session = FakeSession(cursor)
        targets = [module]
        if module.__name__.startswith("turbine_tech_assist.db"):
            targets = [
                m
                for name, m in sys.modules.items()
                if name.startswith("turbine_tech_assist.db")
                and hasattr(m, "db_session")
            ]
        for target in targets:
            monkeypatch.setattr(target, "db_session", session)
        return cursor

    return _patch


@pytest.fixture(autouse=True)
def turbine_tech_assist_settings(monkeypatch):
    for name, value in {
        "name": "Acme Turbine Tech Assist",
        "wtg_prefix": "WT",
        "secret_key": "test-secret",
        "owner_id": None,
        "timezone": "Europe/London",
        "files_dir": None,
        "cefas_buoy": None,
        "windquest_api_key": None,
        "windquest_api_token": None,
        "windquest_location": None,
        "test_mode": False,
        "owner_email": None,
        "allowed_email_domains": None,
        "website_url": None,
        "smtp_user": None,
        "smtp_password": None,
        "r2_account_id": None,
        "r2_access_key_id": None,
        "r2_secret_access_key": None,
        "r2_bucket": None,
    }.items():
        monkeypatch.setattr(SETTINGS, name, value)
    DATA.clear()
    DATA.turbines = copy.deepcopy(example_content.WTG_MAP)
    DATA.io_boards = copy.deepcopy(example_content.IO_BOARDS)
    DATA.task_lists = copy.deepcopy(example_content.TASK_LISTS)
    DATA.content = copy.deepcopy(example_content.CONTENT["nodes"])
    DATA.attachments = copy.deepcopy(example_content.CONTENT["attachments"])
    DATA.content_loaded = True
    yield SETTINGS
    DATA.clear()


@pytest.fixture(autouse=True)
def no_real_email(monkeypatch):
    import turbine_tech_assist.actions.users as user_actions
    import turbine_tech_assist.mail as mail
    import turbine_tech_assist.notify as notify

    async def no_account(email=None, user_id=None):
        return None

    monkeypatch.setattr(mail, "account_get", no_account)
    monkeypatch.setattr(notify, "notes_add", AsyncMock())
    monkeypatch.setattr(notify, "setting_save", AsyncMock())
    monkeypatch.setattr(user_actions, "notes_add", AsyncMock())
