"""When a boat can reach a tidal turbine: the water height at any time, from a
tide station's high and low waters or from hourly water levels at sea, and the
times it's deep enough within the boat's time at sea."""

import math
from datetime import datetime, timedelta

STEP = timedelta(minutes=5)


def tide_height(
    points: list[tuple[datetime, float]], when: datetime, smooth: bool = True
) -> float | None:
    """The water height at a time, between the known heights either side of it:
    on the usual smooth curve between high and low waters, or a straight line
    between hourly levels when smooth is False. None outside the forecast."""
    for (start, height), (end, next_height) in zip(points, points[1:], strict=False):
        if start <= when <= end:
            share = (when - start) / (end - start)
            if smooth:
                share = (1 - math.cos(math.pi * share)) / 2
            return height + (next_height - height) * share
    return None


def access_windows(
    points: list[tuple[datetime, float]],
    needed: float,
    start: datetime,
    end: datetime,
    smooth: bool = True,
) -> list[tuple[datetime, datetime]] | None:
    """The stretches between start and end when the water is at least needed
    metres, to the nearest 5 minutes. None when the forecast doesn't cover all
    of it."""
    if not points or start < points[0][0] or end > points[-1][0]:
        return None
    windows: list[tuple[datetime, datetime]] = []
    run: list[datetime] | None = None
    when = start
    while when <= end:
        height = tide_height(points, when, smooth)
        if height is not None and round(height, 6) >= needed:
            if run is None:
                run = [when, when]
            else:
                run[1] = when
        elif run is not None:
            windows.append((run[0], run[1]))
            run = None
        when += STEP
    if run is not None:
        windows.append((run[0], run[1]))
    return windows
