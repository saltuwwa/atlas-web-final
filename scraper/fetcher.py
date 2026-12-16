import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from .normalizer import canonical

AGENT = "T11Planner"


class Fetcher:
    def __init__(self, client, start, stats):
        self.client = client
        self.host = urlsplit(start).hostname
        self.stats = stats
        self.delay = 2
        self.next_request = 0
        self.rules = RobotFileParser()
        response = self.request(f"https://{self.host}/robots.txt")
        if response.status_code != 404:
            response.raise_for_status()
            if "<html" in response.text.lower():
                raise ValueError("unexpected robots page")
            self.rules.parse(response.text.splitlines())
            self.delay = max(self.delay, self.rules.crawl_delay(AGENT) or 0)
        else:
            self.rules.allow_all = True

    def request(self, url):
        attempts = getattr(self.client, "scout_attempts", 3)
        for attempt in range(attempts):
            if time.monotonic() >= getattr(self.client, "scout_end", float("inf")):
                raise RuntimeError("time limit")
            wait = self.next_request - time.monotonic()
            if wait > 60 or time.monotonic()+wait > getattr(self.client, "scout_end", float("inf")):
                raise RuntimeError("domain cooling down")
            time.sleep(max(0, wait))
            delay = 2 ** (attempt + 1)
            try:
                response = self.client.get(url, headers={"User-Agent": AGENT})
                if response.status_code not in (429, 500, 502, 503, 504):
                    return response
                retry = response.headers.get("Retry-After", "")
                if retry:
                    try:
                        seconds = int(retry) if retry.isdecimal() else (
                            parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()
                        delay = max(delay, seconds)
                    except (TypeError, ValueError, OverflowError):
                        pass
                if attempt == attempts - 1:
                    response.raise_for_status()
            except (httpx.TimeoutException, httpx.NetworkError):
                if attempt == attempts - 1:
                    raise
            finally:
                self.next_request = time.monotonic() + self.delay
            self.next_request += delay
        raise RuntimeError("retry limit")

    def page(self, url):
        for _ in range(4):
            url = canonical(url)
            if urlsplit(url).hostname != self.host or not self.rules.can_fetch(AGENT, url):
                raise ValueError("disallowed URL")
            response = self.request(url)
            self.stats["pages_visited"] += 1
            if response.is_redirect:
                url = canonical(response.headers["location"], url)
                continue
            response.raise_for_status()
            if "text/html" not in response.headers.get("content-type", ""):
                raise ValueError("expected HTML")
            return BeautifulSoup(response.text, "html.parser")
        raise ValueError("redirect limit")
