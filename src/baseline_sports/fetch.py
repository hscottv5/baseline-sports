"""Download the last official injury report of a day.

Used by `baseline load`. get_with_retries is shared by every command that downloads something.
"""

import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import requests

# Where the NBA publishes the PDFs.
BASE_URL = "https://ak-static.cms.nba.com/referee/injury"
# From this day the address carries minutes, and reports come every 15 minutes, not every hour.
NEW_ADDRESS_FROM = date(2025, 12, 22)
# The times to try for a day's last report, latest first, in each address style.
OLD_TIMES = ["11PM", "10PM", "09PM", "08PM"]
NEW_TIMES = [f"{hour}_{minute}PM" for hour in (11, 10) for minute in ("45", "30", "15", "00")]
# How many times to ask before giving up on a file.
MAX_ATTEMPTS = 4


# The error for a download that failed, so a server problem is never taken for "no report".
class FetchError(RuntimeError):
    """The server failed, which is different from a report that does not exist."""


# One downloaded report: its day, where it came from, and where the PDF is saved.
@dataclass(frozen=True)
class Report:
    day: date
    url: str
    path: Path


# Build the file names a day's last report could have.
def report_names(day):
    """File names to try, latest report first."""
    times = OLD_TIMES if day < NEW_ADDRESS_FROM else NEW_TIMES
    return [f"Injury-Report_{day}_{time_}.pdf" for time_ in times]


# Download one address, and try again if the server or the connection has a problem.
def get_with_retries(session, url, sleep=time.sleep, valid=lambda response: True):
    """Return the response, or None if the server says there is no such file (403 or 404)."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            # Ask for the file. A dropped connection counts as a failed attempt.
            response = session.get(url, timeout=30)
        except (requests.ConnectionError, requests.Timeout) as error:
            problem = type(error).__name__
        else:
            # No such file. That is an answer, not a failure, so do not try again.
            if response.status_code in (403, 404):
                return None
            # A good answer. valid() lets the caller check the content too.
            if response.status_code == 200 and valid(response):
                return response
            problem = f"HTTP {response.status_code}"
        # Wait 2, 4, then 8 seconds, to give the server time to recover.
        if attempt < MAX_ATTEMPTS:
            sleep(2**attempt)
    # Every attempt failed.
    raise FetchError(f"{url}: gave up after {MAX_ATTEMPTS} attempts, last problem: {problem}")


# Every PDF starts with these four characters. An error page does not.
def _is_pdf(response):
    return response.content.startswith(b"%PDF")


# Find and save the last report of one day. This is the function `baseline load` calls.
def fetch_last_report(day, folder, session, sleep=time.sleep, pause=0.3):
    """Return the day's last report, or None. A PDF already in the folder is not fetched again."""
    folder.mkdir(parents=True, exist_ok=True)
    # Latest first, so the first file found is the last report of the day.
    for name in report_names(day):
        path, url = folder / name, f"{BASE_URL}/{name}"
        # Already downloaded on an earlier run, so use the saved copy.
        if path.exists():
            return Report(day, url, path)
        response = get_with_retries(session, url, sleep, _is_pdf)
        # Go easy on the server.
        sleep(pause)
        if response:
            # Write under another name first, so a run that is cut off cannot leave half a PDF that
            # looks finished.
            partial = path.with_suffix(".part")
            partial.write_bytes(response.content)
            partial.replace(path)
            return Report(day, url, path)
    return None
