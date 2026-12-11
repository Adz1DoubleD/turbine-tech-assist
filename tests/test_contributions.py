from turbine_tech_assist.actions.users import contributions
from turbine_tech_assist.store import DATA

ANN, SAM = 4444, 1111


def test_everything_someone_added_or_edited_is_theirs_by_account(monkeypatch):
    edit = {"by": ANN, "at": "2026-12-01 09:00", "changes": {}}
    page = {"id": 1, "title": "Gearbox", "edits": [edit, edit]}
    code = {"id": 2, "code": "E1", "added_by": ANN, "edits": [edit]}
    part = {"id": 3, "part_no": "P1", "added_by": SAM, "edits": []}
    vessel = {"id": 4, "name": "Boat", "added_by": SAM}
    monkeypatch.setattr(DATA, "content", [page])
    monkeypatch.setattr(DATA, "codes", {"E1": code})
    monkeypatch.setattr(DATA, "parts", [part])
    monkeypatch.setattr(DATA, "vessels", [vessel])

    found = contributions()

    assert sorted(found) == [SAM, ANN]
    assert [(c["kind"], c["added"], len(c["edits"])) for c in found[ANN]] == [
        ("Fault code", True, 1),
        ("Library", False, 2),
    ]
    assert [(c["kind"], c["item"]) for c in found[SAM]] == [
        ("Spare part", part),
        ("Vessel", vessel),
    ]
