from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from turbine_tech_assist.tides import access_windows, tide_height

LONDON = ZoneInfo("Europe/London")
DAY = datetime(2026, 12, 10, tzinfo=LONDON)
EVENTS = [
    (DAY, 0.0),
    (DAY + timedelta(hours=6), 4.0),
    (DAY + timedelta(hours=12), 0.0),
]


def at(hours):
    return DAY + timedelta(hours=hours)


def test_the_tide_follows_a_smooth_curve_between_high_and_low():
    assert tide_height(EVENTS, at(0)) == 0.0
    assert tide_height(EVENTS, at(6)) == 4.0
    assert round(tide_height(EVENTS, at(3)), 6) == 2.0
    assert round(tide_height(EVENTS, at(2)), 6) == 1.0
    assert tide_height(EVENTS, at(1)) < tide_height(EVENTS, at(2)) < 2.0
    assert tide_height(EVENTS, at(13)) is None


def test_hourly_levels_join_with_straight_lines():
    hourly = [(at(0), 1.0), (at(1), 3.0)]

    assert tide_height(hourly, at(0.25), smooth=False) == 1.5
    assert access_windows(hourly, 2.0, at(0), at(1), smooth=False) == [(at(0.5), at(1))]


def test_access_is_when_the_tide_is_deep_enough():
    windows = access_windows(EVENTS, 2.0, at(0), at(12))

    assert windows == [(at(3), at(9))]


def test_access_can_be_none_or_cut_by_the_time_at_sea():
    assert access_windows(EVENTS, 4.5, at(0), at(12)) == []
    assert access_windows(EVENTS, 2.0, at(4), at(7)) == [(at(4), at(7))]


def test_no_answer_when_the_forecast_does_not_cover_the_time_at_sea():
    assert access_windows(EVENTS, 2.0, at(1), at(14)) is None
    assert access_windows([], 2.0, at(1), at(2)) is None
