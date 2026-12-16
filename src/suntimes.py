"""Sunrise and sunset from a grid square. No internet needed.

Uses the standard "sunrise equation", good to a couple of minutes -- much
finer than the grid square's own size or the one-hour grayline window.
"""
from datetime import date, datetime, timedelta, timezone
from math import acos, asin, cos, degrees, radians, sin

GRID_SQUARES = {
    "CHARLOTTE": "EM95",
    "CAPECOD": "FN41",
}


def grid_center(grid: str):
    """Latitude and longitude (east positive) of a 4-character grid square's center."""
    grid = grid.upper()
    longitude = (ord(grid[0]) - ord("A")) * 20 + int(grid[2]) * 2 - 180 + 1
    latitude = (ord(grid[1]) - ord("A")) * 10 + int(grid[3]) - 90 + 0.5
    return latitude, longitude


def sun_times(day: date, latitude: float, longitude: float):
    """(sunrise, sunset) in UTC for the given local day. Not valid in polar
    regions, where the sun may not rise or set at all."""
    noon = datetime(2000, 1, 1, 12, tzinfo=timezone.utc)
    t = (day - noon.date()).days + 0.0008 - longitude / 360
    anomaly = radians((357.5291 + 0.98560028 * t) % 360)
    center = 1.9148 * sin(anomaly) + 0.02 * sin(2 * anomaly) + 0.0003 * sin(3 * anomaly)
    sun_longitude = radians((degrees(anomaly) + center + 180 + 102.9372) % 360)
    transit = t + 0.0053 * sin(anomaly) - 0.0069 * sin(2 * sun_longitude)
    declination = asin(sin(sun_longitude) * sin(radians(23.4397)))
    lat = radians(latitude)
    # -0.833 degrees: the sun's radius plus atmospheric refraction
    half_day = degrees(acos((sin(radians(-0.833)) - sin(lat) * sin(declination))
                            / (cos(lat) * cos(declination)))) / 360
    return noon + timedelta(days=transit - half_day), noon + timedelta(days=transit + half_day)


def next_windows(now: datetime, grid: str, count: int = 1, margin=timedelta(hours=1)):
    """The next grayline windows that haven't ended, as (name, start, event,
    end) in UTC. The first may already be under way."""
    latitude, longitude = grid_center(grid)
    today = now.astimezone(timezone.utc).date()
    windows = []
    for offset in range(-1, count + 2):
        rise, set_ = sun_times(today + timedelta(days=offset), latitude, longitude)
        windows += [("sunrise", rise - margin, rise, rise + margin),
                    ("sunset", set_ - margin, set_, set_ + margin)]
    return sorted((w for w in windows if w[3] > now), key=lambda w: w[1])[:count]
