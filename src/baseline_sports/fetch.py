"""Download the last official injury report of a day."""

import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import requests

BASE_URL = "https://ak-static.cms.nba.com/referee/injury"
# From this day the address carries minutes, and reports come every 15 minutes, not every hour.
NEW_ADDRESS_FROM = date(2025, 12, 22)
OLD_TIMES = ["11PM", "10PM", "09PM", "08PM"]
NEW_TIMES = [f"{hour}_{minute}PM" for hour in (11, 10) for minute in ("45", "30", "15", "00")]
MAX_ATTEMPTS = 4


class FetchError(RuntimeError):
    """The server failed, which is different from a report that does not exist."""


@dataclass(frozen=True)
class Report:
    day: date
    url: str
    path: Path


def report_names(day):
    """File names to try, latest report first."""
    times = OLD_TIMES if day < NEW_ADDRESS_FROM else NEW_TIMES
    return [f"Injury-Report_{day}_{time_}.pdf" for time_ in times]


def get_with_retries(session, url, sleep=time.sleep, valid=lambda response: True):
    """Return the response, or None if the server says there is no such file (403 or 404)."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = session.get(url, timeout=30)
        except (requests.ConnectionError, requests.Timeout) as error:
            problem = type(error).__name__
        else:
            if response.status_code in (403, 404):
                return None
            if response.status_code == 200 and valid(response):
                return response
            problem = f"HTTP {response.status_code}"
        if attempt < MAX_ATTEMPTS:
            sleep(2**attempt)
    raise FetchError(f"{url}: gave up after {MAX_ATTEMPTS} attempts, last problem: {problem}")


def _is_pdf(response):
    return response.content.startswith(b"%PDF")


def fetch_last_report(day, folder, session, sleep=time.sleep, pause=0.3):
    """Return the day's last report, or None. A PDF already in the folder is not fetched again."""
    folder.mkdir(parents=True, exist_ok=True)
    for name in report_names(day):
        path, url = folder / name, f"{BASE_URL}/{name}"
        if path.exists():
            return Report(day, url, path)
        response = get_with_retries(session, url, sleep, _is_pdf)
        sleep(pause)
        if response:
            partial = path.with_suffix(".part")
            partial.write_bytes(response.content)
            partial.replace(path)
            return Report(day, url, path)
    return None
