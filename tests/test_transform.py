from datetime import date

import pytest

from baseline_sports.parse import Listing, ParsedReport
from baseline_sports.transform import build_rows, first_last, split_reason

DAY = date(2026, 3, 17)


def listing(day=DAY, player="Guard, Test", status="Out", reason="Rest"):
    return Listing(day, "07:00", "DET@WAS", "DET", player, status, reason)


@pytest.mark.parametrize(("text", "expected"), [
    # The examples from the handoff document.
    ("Injury/Illness - Left Calf; Strain", ("Injury/Illness", "Left Calf", "Strain")),
    ("Injury/Illness - Low Back; Pain; Right Quad Contusion",
     ("Injury/Illness", "Low Back", "Pain; Right Quad Contusion")),
    ("Injury/Illness - N/A; Illness", ("Injury/Illness", "NA", "Illness")),
    ("G League - Two-Way", ("G League", "Two-Way", "NA")),
    ("Rest", ("Rest", "NA", "NA")),
    # Other spellings of a missing value.
    ("Injury/Illness - N/a; Illness", ("Injury/Illness", "NA", "Illness")),
    ("-", ("NA", "NA", "NA")),
    ("", ("NA", "NA", "NA")),
    ("Injury/Illness - Left Knee;", ("Injury/Illness", "Left Knee", "NA")),
])
def test_split_reason(text, expected):
    assert split_reason(text) == expected


@pytest.mark.parametrize(("printed", "expected"), [
    ("Stewart, Isaiah", "Isaiah Stewart"),
    ("Moore Jr., Wendell", "Wendell Moore Jr."),
    ("Guard, Jr., Test", "Test Guard Jr."),
    ("da Silva, Tristan", "Tristan da Silva"),
])
def test_first_last(printed, expected):
    assert first_last(printed) == expected


def test_only_games_on_the_report_day_are_kept():
    tomorrow = listing(day=date(2026, 3, 18), player="Other, Test")
    rows = build_rows(ParsedReport(DAY, [listing(), tomorrow]))
    assert [r.player for r in rows] == ["Test Guard"]
    assert rows[0].season == "2025-26"


def test_exact_repeats_collapse_but_conflicts_stop_the_day():
    assert len(build_rows(ParsedReport(DAY, [listing(), listing()]))) == 1
    with pytest.raises(ValueError, match="listed twice"):
        build_rows(ParsedReport(DAY, [listing(), listing(status="Available")]))


def test_nothing_is_ever_blank():
    [row] = build_rows(ParsedReport(DAY, [listing(status="", reason="")]))
    assert all(row.values())
    assert (row.status, row.reason) == ("NA", "NA")
