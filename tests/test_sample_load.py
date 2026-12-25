"""Run all five commands in order, as a user would, on made-up reports, and check the result."""

import os
import subprocess
import sys

import pytest
import sample


@pytest.fixture
def load_sample(conn, tmp_path, monkeypatch):
    """Return a function that loads the sample, with this reason for Alex on the second day."""
    # The test database, never the one in .env.
    monkeypatch.setenv("DATABASE_URL", os.environ["TEST_DATABASE_URL"])
    return lambda reason: sample.load_sample(tmp_path, reason)


@pytest.mark.db
def test_a_good_sample_passes_every_check(conn, load_sample, capsys):
    load_sample(sample.STRAIN)
    assert sample.run("check") == 0
    assert "FAIL" not in capsys.readouterr().out
    assert conn.execute("""SELECT player, reason, injury, type, side, injury_id FROM injury_report
                           WHERE game_date = '2025-11-03' ORDER BY player""").fetchall() == [
        ("Alex Sample", "Injury", "Calf", "Strain", "Left", "1-20251101"),
        ("Bo Sample", "Illness", "NA", "Flu-Like Symptoms", "NA", "2-20251101"),
        ("Cy Sample", "Rest", "NA", "NA", "NA", "NA"),
        ("Dee Sample", "Injury", "Ankle", "Sprain", "Right", "4-20251103")]


@pytest.mark.db
def test_a_reason_nobody_has_seen_before_fails_the_check(load_sample, capsys):
    load_sample("Injury/Illness - NA; Something New")
    assert sample.run("check") == 1
    assert "FAIL  every Injury/Illness row is sorted" in capsys.readouterr().out


def test_the_sample_refuses_a_database_that_is_not_for_tests():
    result = subprocess.run(
        [sys.executable, sample.__file__], capture_output=True, text=True,
        env={**os.environ, "DATABASE_URL": "postgresql://localhost/baseline"})
    assert result.returncode == 1
    assert "ending in _test" in result.stderr
