from datetime import date

import pytest
import requests

from baseline_sports.fetch import FetchError, fetch_last_report, report_names

OLD, NEW = date(2025, 12, 21), date(2025, 12, 22)


class Reply:
    def __init__(self, status=200, content=b"%PDF-1.4"):
        self.status_code, self.content = status, content


class FakeSession:
    def __init__(self, *replies):
        self.replies, self.urls = list(replies), []

    def get(self, url, timeout):
        self.urls.append(url)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def fetch(tmp_path, *replies, day=OLD):
    session = FakeSession(*replies)
    return fetch_last_report(day, tmp_path, session, sleep=lambda _: None), session


def test_address_changes_on_22_december_2025():
    assert report_names(OLD)[0] == "Injury-Report_2025-12-21_11PM.pdf"
    assert report_names(NEW)[0] == "Injury-Report_2025-12-22_11_45PM.pdf"


def test_missing_time_falls_back_to_an_earlier_one(tmp_path):
    report, _ = fetch(tmp_path, Reply(403), Reply())
    assert report.path.name == "Injury-Report_2025-12-21_10PM.pdf"


def test_day_without_a_report(tmp_path):
    report, _ = fetch(tmp_path, *[Reply(403)] * 4)
    assert report is None


@pytest.mark.parametrize("failure", [Reply(500), Reply(200, b"<html>"), requests.Timeout()])
def test_server_trouble_never_falls_back_to_an_earlier_report(tmp_path, failure):
    with pytest.raises(FetchError):
        fetch(tmp_path, *[failure] * 4)
    report, session = fetch(tmp_path, failure, Reply())
    assert report.path.name.endswith("_11PM.pdf")
    assert len(set(session.urls)) == 1


def test_saved_report_is_not_downloaded_again(tmp_path):
    fetch(tmp_path, Reply())
    report, session = fetch(tmp_path)
    assert report and session.urls == []
