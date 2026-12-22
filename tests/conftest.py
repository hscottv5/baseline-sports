import os

import psycopg
import pytest

from baseline_sports.db import migrate


@pytest.fixture
def conn():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        if os.environ.get("CI"):
            pytest.fail("TEST_DATABASE_URL must be set in CI")
        pytest.skip("set TEST_DATABASE_URL to run database tests")
    with psycopg.connect(url, autocommit=True) as connection:
        # These tests drop tables, so refuse any database not named as a test one.
        if not connection.info.dbname.endswith("_test"):
            pytest.fail("TEST_DATABASE_URL must name a database ending in _test")
        connection.execute(
            "DROP TABLE IF EXISTS injury_report, source_report, team_not_submitted, game, "
            "injury, player")
        migrate(connection)
        yield connection
