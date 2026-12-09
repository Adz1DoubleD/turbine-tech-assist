import pytest

import turbine_tech_assist.helpers as helpers
from turbine_tech_assist.settings import SETTINGS


@pytest.mark.parametrize(
    "chat_id, user_id, expected",
    [("42", 42, True), ("42", "42", True), ("42", 7, False), (None, 42, False)],
)
def test_is_owner(monkeypatch, chat_id, user_id, expected):
    monkeypatch.setattr(SETTINGS, "owner_id", chat_id)

    assert helpers.is_owner(user_id) is expected


def test_escape_markdown():
    assert helpers.escape_markdown("a_b*c[d`e") == r"a\_b\*c\[d\`e"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("A5", "WTA05"),
        ("a5", "WTA05"),
        ("WTB3", "WTB03"),
        ("wt b 12", "WTB12"),
        ("C07", "WTC07"),
    ],
)
def test_find_turbine_normalises(monkeypatch, text, expected):
    info = {"serial": 1000001, "ip": "192.0.2.10"}
    monkeypatch.setattr(SETTINGS.content, "WTG_MAP", {expected: info})
    assert helpers.find_wtg(text) == (expected, info)


def test_find_turbine_unknown_wtg_returns_none_info(monkeypatch):
    monkeypatch.setattr(SETTINGS.content, "WTG_MAP", {})
    assert helpers.find_wtg("A5") == ("WTA05", None)


@pytest.mark.parametrize("text", ["", "hello", "A123", "5A", "LA", "AB5", "LA5"])
def test_find_turbine_invalid(text):
    assert helpers.find_wtg(text) == (None, None)


def node(id, title, parent=None, kind="page", body="", order=1):
    return {
        "id": id,
        "parent_id": parent,
        "type": kind,
        "title": title,
        "body": body,
        "sort_order": order,
        "edits": [],
    }


CODES = {
    "14031": {"id": 1, "code": "14031"},
    "14040": {"id": 2, "code": "14040"},
    "15031": {"id": 3, "code": "15031"},
    "9001": {"id": 4, "code": "9001"},
}


def test_find_codes_skips_exact_and_ranks_prefix_first():
    results = [c["code"] for c in helpers.find_codes("140", CODES)]

    assert results[:2] == ["14031", "14040"]
    assert "9001" not in results
    assert "14031" not in [c["code"] for c in helpers.find_codes("14031", CODES)]


def test_find_codes_empty_query():
    assert helpers.find_codes("  ", CODES) == []


PARTS = [
    {
        "part_no": "PN00081115",
        "description": "OILPUMP W MOTOR,280L/MIN",
    },
    {
        "part_no": "PN10044840",
        "description": "Gear Oil Pump Bracket",
    },
    {
        "part_no": "PN00400484",
        "description": "YAW MOTOR",
    },
]


def test_find_parts_exact_part_number():
    assert helpers.find_parts("pn00400484", PARTS) == [PARTS[2]]


def test_find_parts_part_number_prefix():
    assert [p["part_no"] for p in helpers.find_parts("PN1", PARTS)] == ["PN10044840"]


def test_find_parts_accessories_ranked_lower():
    results = helpers.find_parts("oil pump", PARTS)

    assert results[0]["part_no"] == "PN00081115"
    assert results.index(PARTS[1]) > results.index(PARTS[0])


def test_find_parts_accessory_not_penalised_when_searched():
    assert helpers.find_parts("oil pump bracket", PARTS)[0]["part_no"] == "PN10044840"


def test_find_parts_empty_query():
    assert helpers.find_parts("", PARTS) == []
