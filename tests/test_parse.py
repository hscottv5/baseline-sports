from datetime import date

import pytest
from make_report import make_report

from baseline_sports.parse import ParseError, parse_report

DAY = "12/20/2026"
FIRST = [DAY, "07:00 (ET)", "DET@WAS", "Detroit Pistons", "Guard, Test", "Out",
         "Injury/Illness - Left Calf; Strain"]


def row(player="", status="", reason="", team="", matchup="", time="", day=""):
    return [day, time, matchup, team, player, status, reason]


def read(tmp_path, *pages, **options):
    return parse_report(make_report(tmp_path / "report.pdf", pages, **options))


def test_reads_every_field(tmp_path):
    report = read(tmp_path, [FIRST])
    assert report.report_date == date(2026, 12, 20)
    [item] = report.listings
    assert (item.game_date, item.game_time, item.matchup, item.team) == (
        date(2026, 12, 20), "07:00", "DET@WAS", "DET")
    assert (item.player, item.status, item.reason) == (
        "Guard, Test", "Out", "Injury/Illness - Left Calf; Strain")


def test_game_and_team_carry_down_and_reset(tmp_path):
    report = read(tmp_path, [
        FIRST,
        row("Forward, Test", "Available", "Rest"),
        row("Center, Test", "Out", "Rest", team="Washington Wizards"),
        row("Wing, Test", "Out", "Rest", team="Miami Heat", matchup="MIA@CHA", time="07:30 (ET)"),
        row("Big, Test", "Out", "Rest", team="Utah Jazz", matchup="UTA@LAL", time="10:00 (ET)",
            day="12/21/2026"),
    ])
    assert [(i.game_date.day, i.game_time, i.matchup, i.team) for i in report.listings] == [
        (20, "07:00", "DET@WAS", "DET"), (20, "07:00", "DET@WAS", "DET"),
        (20, "07:00", "DET@WAS", "WAS"), (20, "07:30", "MIA@CHA", "MIA"),
        (21, "10:00", "UTA@LAL", "UTA"),
    ]


def test_wrapped_reasons_stay_with_their_own_player(tmp_path):
    report = read(tmp_path, [
        FIRST,
        row("One, Test", "Out", "Injury/Illness - Right Knee;\nBone Bruise"),
        row("Two, Test", "Out", "Injury/Illness - Left Hip;\nSoreness"),
    ])
    assert [i.reason for i in report.listings[1:]] == [
        "Injury/Illness - Right Knee; Bone Bruise", "Injury/Illness - Left Hip; Soreness"]


def test_word_broken_at_its_hyphen_is_joined_again(tmp_path):
    broken = row("One, Test", "Out", "Injury/Illness - Left Tibia; Non-\nDisplaced")
    report = read(tmp_path, [FIRST, broken])
    assert report.listings[1].reason == "Injury/Illness - Left Tibia; Non-Displaced"


def test_reason_that_runs_onto_the_next_page(tmp_path):
    report = read(tmp_path,
                  [FIRST, row("One, Test", "Out", "Injury/Illness - Right Knee;")],
                  [row(reason="Surgery"), row("Two, Test", "Out", "Rest")])
    assert [(i.player, i.reason) for i in report.listings[1:]] == [
        ("One, Test", "Injury/Illness - Right Knee; Surgery"), ("Two, Test", "Rest")]


def test_team_that_has_not_filed(tmp_path):
    report = read(tmp_path, [FIRST, row(team="Washington Wizards", reason="NOT YET SUBMITTED")])
    assert report.not_submitted == [(date(2026, 12, 20), "DET@WAS", "WAS")]
    assert len(report.listings) == 1


def test_all_star_game_is_left_out(tmp_path):
    all_star = row(team="Non-NBA Team", matchup="UNK@UNK", reason="NOT YET SUBMITTED")
    report = read(tmp_path, [FIRST, all_star])
    assert len(report.listings) == 1
    assert report.not_submitted == []


@pytest.mark.parametrize("bad", [
    row("Two, Test", "Sidelined", "Rest"),
    row("No Comma", "Out", "Rest"),
    row("Two, Test", "Out", "Rest", team="Seattle SuperSonics"),
    row("Two, Test", "Out", "Rest", team="Miami Heat"),  # not in this matchup
    row(reason="Reason with no player"),
])
def test_unexpected_content_stops_the_day(tmp_path, bad):
    with pytest.raises(ParseError):
        read(tmp_path, [FIRST, bad])
