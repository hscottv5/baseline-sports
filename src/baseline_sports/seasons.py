"""Published season dates, because the reports do not say which part of a season they cover.

Used by `baseline load` to choose days, and by transform.py and injuries.py to name a day's season.
"""

from datetime import date, timedelta

# season: (regular season start, regular season end, play-in start, playoffs start, Finals end)
SEASONS = {
    "2021-22": (date(2021, 10, 19), date(2022, 4, 10), date(2022, 4, 12), date(2022, 4, 16),
                date(2022, 6, 16)),
    "2022-23": (date(2022, 10, 18), date(2023, 4, 9), date(2023, 4, 11), date(2023, 4, 15),
                date(2023, 6, 12)),
    "2023-24": (date(2023, 10, 24), date(2024, 4, 14), date(2024, 4, 16), date(2024, 4, 20),
                date(2024, 6, 17)),
    "2024-25": (date(2024, 10, 22), date(2025, 4, 13), date(2025, 4, 15), date(2025, 4, 19),
                date(2025, 6, 22)),
    "2025-26": (date(2025, 10, 21), date(2026, 4, 12), date(2026, 4, 14), date(2026, 4, 18),
                date(2026, 6, 13)),
    # The 2027 Finals dates are not published yet, so its playoffs cannot be loaded.
    "2026-27": (date(2026, 10, 20), date(2027, 4, 11), date(2027, 4, 13), date(2027, 4, 17), None),
}
# The parts of a season that `baseline load --phase` can load.
PHASES = ("regular", "play-in", "playoffs")


# Look up the first and last day of one part of a season.
def phase_dates(season, phase):
    """Return (first day, last day)."""
    regular_start, regular_end, play_in_start, playoffs_start, finals_end = SEASONS[season]
    if phase == "regular":
        return regular_start, regular_end
    # The play-in games are over by the day before the playoffs.
    if phase == "play-in":
        return play_in_start, playoffs_start - timedelta(days=1)
    # The playoffs, if their dates are known.
    if finals_end is None:
        raise ValueError(f"the {season} Finals dates are not known yet, add them to seasons.py")
    return playoffs_start, finals_end


# Find the season a day belongs to.
def season_of(day):
    """date(2026, 3, 17) -> '2025-26'"""
    for season, (start, *_, finals_end) in SEASONS.items():
        # A season without Finals dates is taken to end on June 30.
        if start <= day <= (finals_end or date(start.year + 1, 6, 30)):
            return season
    raise ValueError(f"{day} is outside every known season")
