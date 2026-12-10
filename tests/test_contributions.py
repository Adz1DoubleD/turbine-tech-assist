from turbine_tech_assist.actions.users import contributions
from turbine_tech_assist.store import DATA


def test_edits_to_codes_parts_and_content_all_count(monkeypatch):
    edit = {"by": "Ann Lee", "at": "2026-12-01 09:00", "changes": {}}
    DATA.content = [{"id": 1, "edits": [edit, edit]}]
    DATA.codes = {"E1": {"added_by": "Ann Lee", "edits": [edit]}}
    DATA.parts = [{"added_by": "Sam Smith", "edits": []}]

    added, edited = contributions()

    assert added == {"Ann Lee": 1, "Sam Smith": 1}
    assert edited == {"Ann Lee": 3}
