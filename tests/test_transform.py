from datetime import date

import pytest

from baseline_sports.parse import Listing, ParsedReport
from baseline_sports.terms import sort_terms, split_side
from baseline_sports.transform import build_rows, first_last, split_reason

DAY = date(2026, 3, 17)


def listing(day=DAY, player="Guard, Test", status="Out", reason="Rest"):
    return Listing(day, "07:00", "DET@WAS", "DET", player, status, reason)


@pytest.mark.parametrize(("text", "expected"), [
    # The examples from the handoff document.
    ("Injury/Illness - Left Calf; Strain", ("Injury", "Calf", "Strain", "Left")),
    ("Injury/Illness - Low Back; Pain; Right Quad Contusion",
     ("Injury", "Low Back", "Pain; Right Quad Contusion", "NA")),
    ("Injury/Illness - N/A; Illness", ("Illness", "NA", "Illness", "NA")),
    ("G League - Two-Way", ("G League", "Two-Way", "NA", "NA")),
    ("Rest", ("Rest", "NA", "NA", "NA")),
    # Only Injury/Illness is sorted. Another reason stays, whatever its text says.
    ("Rest - Left Knee; Injury Management", ("Rest", "Knee", "Injury Management", "Left")),
    # Other spellings of a missing value.
    ("Injury/Illness - N/a; Illness", ("Illness", "NA", "Illness", "NA")),
    ("-", ("NA", "NA", "NA", "NA")),
    ("", ("NA", "NA", "NA", "NA")),
    ("Injury/Illness - Left Knee;", ("Injury", "Knee", "NA", "Left")),
    ("Injury/Illness - \" \"; Flu-like symptoms", ("Illness", "NA", "Flu-like symptoms", "NA")),
    ("Injury/Illness - Not Available; Migraine", ("Illness", "NA", "Migraine", "NA")),
    # Only the side is given.
    ("Injury/Illness - Left N/a; Foot contusion", ("Injury", "NA", "Foot contusion", "Left")),
    # A kind of injury or a treatment printed in the wrong half moves to type.
    ("Injury/Illness - Right ACL Repair / Surgery",
     ("Injury", "ACL", "Repair / Surgery", "Right")),
])
def test_split_reason(text, expected):
    assert split_reason(text) == expected


# Each of these is printed this way in a real report.
@pytest.mark.parametrize(("injury", "type_", "expected"), [
    ("Left Knee", "Soreness", ("Left Knee", "Soreness")),
    ("Right Knee/ Surgery", "", ("Right Knee", "Surgery")),
    ("Left Thumb Surgery", "Injury Recovery", ("Left Thumb", "Surgery; Injury Recovery")),
    ("Right Achilles Tendon Rupture / Tear", "", ("Right Achilles Tendon", "Rupture / Tear")),
    ("Left Knee/ Torn ACL/ MCL", "", ("Left Knee/ ACL/ MCL", "Torn")),
    ("Right Partially Torn Hamstring", "", ("Right Hamstring", "Partially Torn")),
    ("Low Back Contusion/ Neck Strain", "", ("Low Back/ Neck", "Contusion, Strain")),
    ("Right Knee Contusion / Bone Bruise", "", ("Right Knee", "Contusion / Bone Bruise")),
    ("Right Surgery", "", ("Right", "Surgery")),
    ("Face Mask", "", ("", "Face Mask")),
    # A slash between two body parts stays.
    ("Right Knee ACL/MCL", "Sprain", ("Right Knee ACL/MCL", "Sprain")),
    ("Low Back/Sciatica Management", "", ("Low Back/Sciatica", "Management")),
    # Parts of the body that only look like a term, and illnesses, stay.
    ("Left Tibial Plateau", "Fracture", ("Left Tibial Plateau", "Fracture")),
    ("Illness", "", ("Illness", "")),
])
def test_sort_terms(injury, type_, expected):
    assert sort_terms(injury, type_) == expected
    assert sort_terms(*expected) == expected  # a second pass changes nothing


# Each of these is printed this way in a real report.
@pytest.mark.parametrize(("injury", "type_", "expected"), [
    ("Left Calf", "Strain", ("Calf", "Left")),
    ("Bilateral Knee", "Soreness", ("Knee", "Bilateral")),
    ("Lower Left Leg", "Contusion", ("Lower Leg", "Left")),
    ("Left Left Knee", "Soreness", ("Knee", "Left")),
    ("Groin", "Strain", ("Groin", "")),
    # With two sides, the second stays in the text.
    ("Right Hamstring , Left Ankle", "Soreness", ("Hamstring , Left Ankle", "Right")),
    # type is only read when there is no injury.
    ("Low Back", "Pain; Right Quad Contusion", ("Low Back", "")),
    ("", "Influenza; Left Knee Injury Management", ("", "Left")),
    # One letter is a side only in front of a body part. This 'l' is a typing mistake.
    ("L Ankle", "R Wrist; Soreness", ("Ankle", "Left")),
    ("l", "Non Covid-19 Illness", ("l", "")),
])
def test_split_side(injury, type_, expected):
    assert split_side(injury, type_) == expected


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
