from __future__ import annotations

import httpx
import pytest

from dz_news_radar import feed_checker


RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>Test Algeria</title><link>https://tsa-algerie.com/</link><item><title>Headline not stored</title><link>https://tsa-algerie.com/a</link><pubDate>Thu, 03 Dec 2026 10:00:00 GMT</pubDate></item><item><title>Second</title><link>https://tsa-algerie.com/b</link></item></channel></rss>"""
ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Atom test</title><link href="https://ennaharonline.com/"/><entry><title>Entry</title><id>urn:entry:1</id><updated>2026-12-03T10:15:00Z</updated></entry></feed>"""


class StreamContext:
    def __init__(self, response):
        self.response = response

    def __enter__(self):
        return self.response

    def __exit__(self, *args):
        self.response.close()
        return False


class FakeClient:
    responses = {}

    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def stream(self, method, url):
        assert method == "GET"
        value = self.responses[url]
        if isinstance(value, Exception):
            raise value
        return StreamContext(value)


def response(url, body=b"", status=200, content_type="application/rss+xml"):
    return httpx.Response(
        status,
        headers={"content-type": content_type},
        content=body,
        request=httpx.Request("GET", url),
    )


def run(url, mapping):
    FakeClient.responses = mapping
    return feed_checker.check_feed(url, client_factory=FakeClient)


def test_valid_rss_returns_metadata_only():
    url = "https://tsa-algerie.com/feed/"
    result = run(url, {url: response(url, RSS)})
    assert result["ok"] is True
    assert result["feed_type"] == "rss"
    assert result["title"] == "Test Algeria"
    assert result["item_count"] == 2
    assert result["latest_published_at"] == "2026-12-03T10:00:00+00:00"
    assert "Headline not stored" not in str(result)


def test_valid_atom_is_accepted():
    url = "https://ennaharonline.com/feed/"
    result = run(url, {url: response(url, ATOM, content_type="application/atom+xml")})
    assert result["ok"] is True
    assert result["feed_type"] == "atom"
    assert result["item_count"] == 1


@pytest.mark.parametrize("status", [403, 429, 503])
def test_http_errors_are_reported(status):
    url = "https://tsa-algerie.com/feed/"
    result = run(url, {url: response(url, status=status)})
    assert result["ok"] is False
    assert result["reason"] == f"HTTP {status}"


def test_timeout_is_reported():
    url = "https://tsa-algerie.com/feed/"
    error = httpx.ReadTimeout("slow", request=httpx.Request("GET", url))
    result = run(url, {url: error})
    assert result["ok"] is False
    assert result["reason"] == "Request timed out"


def test_html_is_not_mistaken_for_a_feed():
    url = "https://tsa-algerie.com/feed/"
    result = run(url, {url: response(url, b"<!doctype html><html><title>News</title></html>", content_type="text/html")})
    assert result["ok"] is False
    assert result["reason"].startswith("Invalid XML")


def test_valid_xml_with_unexpected_content_type_is_still_accepted():
    url = "https://tsa-algerie.com/feed/"
    result = run(url, {url: response(url, RSS, content_type="text/plain")})
    assert result["ok"] is True
    assert "non-standard Content-Type" in result["reason"]


def test_oversized_feed_is_rejected_before_xml_parsing():
    url = "https://tsa-algerie.com/feed/"
    result = run(url, {url: response(url, RSS + (b" " * (feed_checker.MAX_RESPONSE_BYTES + 1)))})
    assert result["ok"] is False
    assert result["reason"] == f"Response exceeds {feed_checker.MAX_RESPONSE_BYTES} bytes"


def test_malformed_xml_is_reported():
    url = "https://tsa-algerie.com/feed/"
    result = run(url, {url: response(url, b"<rss><channel>")})
    assert result["ok"] is False
    assert result["reason"].startswith("Invalid XML")


def test_redirects_are_limited_and_each_target_is_validated():
    start = "https://tsa-algerie.com/feed/"
    one = "https://www.tsa-algerie.com/feed/"
    two = "https://tsa-algerie.com/final/"
    FakeClient.responses = {
        start: httpx.Response(302, headers={"location": one}, request=httpx.Request("GET", start)),
        one: httpx.Response(301, headers={"location": two}, request=httpx.Request("GET", one)),
        two: response(two, RSS),
    }
    result = feed_checker.check_feed(start, client_factory=FakeClient)
    assert result["ok"] is True
    assert result["final_url"] == two

    FakeClient.responses = {
        start: httpx.Response(302, headers={"location": one}, request=httpx.Request("GET", start)),
        one: httpx.Response(302, headers={"location": two}, request=httpx.Request("GET", one)),
        two: httpx.Response(302, headers={"location": one}, request=httpx.Request("GET", two)),
    }
    result = feed_checker.check_feed(start, client_factory=FakeClient)
    assert result["ok"] is False
    assert result["reason"] == "Redirect limit exceeded (3)"


def test_redirect_to_unapproved_host_is_blocked():
    start = "https://tsa-algerie.com/feed/"
    FakeClient.responses = {
        start: httpx.Response(302, headers={"location": "http://127.0.0.1/admin"}, request=httpx.Request("GET", start)),
    }
    result = feed_checker.check_feed(start, client_factory=FakeClient)
    assert result["ok"] is False
    assert "allowlist" in result["reason"]


def test_unapproved_hosts_and_credentials_are_rejected_before_network():
    assert "allowlist" in feed_checker.check_feed("https://example.com/feed")["reason"]
    assert "credentials" in feed_checker.check_feed("https://user:pass@tsa-algerie.com/feed")["reason"]
