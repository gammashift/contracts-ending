"""Shared by the tests: the saved API answer, and stand-ins for the network and the clock."""
import copy
import datetime
import email.message
import io
import json
import os
import urllib.error

from contracts_ending.ted import API_URL, TedClient

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "ted_search_response.json")
TODAY = datetime.date(2026, 12, 23)   # the tests always run "on" this day


def load_answer():
    """One real answer of the TED search API (see fixtures/README.md)."""
    with open(FIXTURE, encoding="utf-8") as fh:
        return json.load(fh)


def notices():
    return load_answer()["notices"]


def notice(publication_number):
    """A copy of one notice from the saved answer, free to change."""
    for item in notices():
        if item["publication-number"] == publication_number:
            return copy.deepcopy(item)
    raise KeyError(publication_number)


def pages(items, size):
    """The answers the API would give when asked for these notices page by page."""
    answers = []
    for start in range(0, len(items), size):
        answers.append({"notices": items[start:start + size], "totalNoticeCount": len(items),
                        "iterationNextToken": "page-%d" % (start // size + 2), "timedOut": False})
    return answers


def http_error(code, body=b"", headers=None):
    message = email.message.Message()
    for key, value in (headers or {}).items():
        message[key] = value
    return urllib.error.HTTPError(API_URL, code, "error", message, io.BytesIO(body))


class FakeTime:
    """A clock that only moves when somebody sleeps."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """Stands in for urllib.request.urlopen: gives the prepared answers in turn and notes every request."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.requests = []

    def __call__(self, request, timeout=None):
        self.requests.append({"url": request.full_url, "method": request.get_method(),
                              "headers": dict(request.header_items()), "body": json.loads(request.data.decode("utf-8")),
                              "timeout": timeout})
        if not self.answers:
            raise AssertionError("more requests than prepared answers")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, bytes):
            return FakeResponse(answer)
        return FakeResponse(json.dumps(answer).encode("utf-8"))


def offline_client(answers, **options):
    """A TedClient that never touches the network and never really waits. Returns (client, opener, time)."""
    fake_time = FakeTime()
    opener = FakeOpener(answers)
    client = TedClient(opener=opener, sleep=fake_time.sleep, clock=fake_time.clock, **options)
    return client, opener, fake_time
