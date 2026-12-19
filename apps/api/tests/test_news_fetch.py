"""Downloading a news page safely: only public web pages, small, quick, and HTML.

A pretend resolver says which addresses each name points to, and a pretend
server (httpx's MockTransport) answers, so nothing here touches the internet.
"""

import asyncio
from collections.abc import AsyncIterator, Callable

import httpx
import pytest

from embr_api.news.fetch import (
    JSON_TYPES,
    MAX_BYTES,
    XML_TYPES,
    DownloadRefusedError,
    Resolve,
    download,
)

PAGE = "<html><body><p>A new jar opener.</p></body></html>"
PUBLIC = "93.184.215.14"


def _resolver(addresses: dict[str, list[str]]) -> Resolve:
    """Every name points to a public address unless `addresses` says otherwise."""

    async def resolve(host: str) -> list[str]:
        return addresses.get(host, [PUBLIC])

    return resolve


def _client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _html(body: str = PAGE) -> httpx.Response:
    return httpx.Response(200, text=body, headers={"content-type": "text/html; charset=utf-8"})


def _get(
    url: str,
    handler: Callable[[httpx.Request], httpx.Response] = lambda request: _html(),
    addresses: dict[str, list[str]] | None = None,
    kinds: frozenset[str] | None = None,
) -> str:
    async def run() -> str:
        async with _client(handler) as client:
            if kinds is None:
                return await download(client, url, resolve=_resolver(addresses or {}))
            return await download(client, url, resolve=_resolver(addresses or {}), kinds=kinds)

    return asyncio.run(run())


def test_downloads_a_normal_page() -> None:
    assert _get("https://www.arthritis.org/news/opener") == PAGE


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://example.org/page"])
def test_refuses_anything_but_web_addresses(url: str) -> None:
    with pytest.raises(DownloadRefusedError):
        _get(url)


@pytest.mark.parametrize(
    "address", ["127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1", "fd00::1"]
)
def test_refuses_a_name_that_points_inside(address: str) -> None:
    with pytest.raises(DownloadRefusedError):
        _get("https://sneaky.example/page", addresses={"sneaky.example": [address]})


def test_refuses_a_name_when_any_of_its_addresses_points_inside() -> None:
    with pytest.raises(DownloadRefusedError):
        _get("https://sneaky.example/page", addresses={"sneaky.example": [PUBLIC, "10.0.0.5"]})


def test_refuses_an_inside_address_written_out() -> None:
    with pytest.raises(DownloadRefusedError):
        _get("http://169.254.169.254/computeMetadata/v1/")


def test_refuses_google_cloud_metadata_by_name() -> None:
    with pytest.raises(DownloadRefusedError):
        _get("http://metadata.google.internal/computeMetadata/v1/")


def test_refuses_a_public_page_that_redirects_inside() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "www.arthritis.org":
            return httpx.Response(302, headers={"location": "http://sneaky.example/admin"})
        return _html()

    with pytest.raises(DownloadRefusedError):
        _get(
            "https://www.arthritis.org/news",
            handler,
            addresses={"sneaky.example": ["10.0.0.5"]},
        )


def test_follows_up_to_3_redirects() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        hop = int(request.url.params.get("hop", "0"))
        if hop < 3:
            return httpx.Response(302, headers={"location": f"/news?hop={hop + 1}"})
        return _html()

    assert _get("https://www.arthritis.org/news", handler) == PAGE


def test_refuses_a_4th_redirect() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        hop = int(request.url.params.get("hop", "0"))
        return httpx.Response(302, headers={"location": f"/news?hop={hop + 1}"})

    with pytest.raises(DownloadRefusedError):
        _get("https://www.arthritis.org/news", handler)


def test_stops_reading_a_body_over_2_mb() -> None:
    chunk = b"a" * (1024 * 1024)
    sent: list[int] = []

    async def body() -> AsyncIterator[bytes]:
        for number in range(10):
            sent.append(number)
            yield chunk

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body(), headers={"content-type": "text/html"})

    with pytest.raises(DownloadRefusedError):
        _get("https://www.arthritis.org/big", handler)

    # Stopped as soon as it went past 2 MB, not after reading all 10 MB
    assert len(sent) == MAX_BYTES // len(chunk) + 1


def test_refuses_a_body_that_says_it_is_over_2_mb() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"small",
            headers={"content-type": "text/html", "content-length": str(MAX_BYTES + 1)},
        )

    with pytest.raises(DownloadRefusedError):
        _get("https://www.arthritis.org/big", handler)


def test_refuses_anything_but_html() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"%PDF-1.7", headers={"content-type": "application/pdf"})

    with pytest.raises(DownloadRefusedError):
        _get("https://www.arthritis.org/report.pdf", handler)


FEED = "<rss><channel><item><title>A new jar opener</title></item></channel></rss>"


def _typed(body: str, content_type: str) -> Callable[[httpx.Request], httpx.Response]:
    return lambda request: httpx.Response(200, text=body, headers={"content-type": content_type})


def test_refuses_a_feed_when_a_page_is_expected() -> None:
    with pytest.raises(DownloadRefusedError, match="not HTML"):
        _get("https://www.sciencedaily.com/rss/a.xml", _typed(FEED, "application/rss+xml"))


@pytest.mark.parametrize(
    "content_type", ["application/rss+xml", "application/xml", "text/xml; charset=UTF-8"]
)
def test_downloads_a_feed_when_asked_for_one(content_type: str) -> None:
    got = _get(
        "https://www.sciencedaily.com/rss/a.xml", _typed(FEED, content_type), kinds=XML_TYPES
    )
    assert got == FEED


def test_downloads_json_when_asked_for_it() -> None:
    body = '{"esearchresult": {"idlist": ["1"]}}'
    handler = _typed(body, "application/json; charset=UTF-8")
    assert _get("https://eutils.ncbi.nlm.nih.gov/x", handler, kinds=JSON_TYPES) == body


def test_refuses_a_page_when_a_feed_is_expected() -> None:
    with pytest.raises(DownloadRefusedError, match="not a feed"):
        _get("https://www.sciencedaily.com/rss/a.xml", kinds=XML_TYPES)


def test_a_feed_still_cannot_redirect_inside() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest"})

    with pytest.raises(DownloadRefusedError):
        _get("https://www.sciencedaily.com/rss/a.xml", handler, kinds=XML_TYPES)


def test_refuses_an_error_page() -> None:
    with pytest.raises(DownloadRefusedError):
        _get("https://www.arthritis.org/gone", lambda request: httpx.Response(404))


def test_gives_up_after_10_seconds() -> None:
    timeouts: list[dict[str, float]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts.append(request.extensions["timeout"])
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(DownloadRefusedError):
        _get("https://www.arthritis.org/slow", handler)

    assert timeouts == [{"connect": 10, "read": 10, "write": 10, "pool": 10}]


def test_refuses_a_name_that_cannot_be_found() -> None:
    async def resolve(host: str) -> list[str]:
        raise OSError("no such name")

    async def run() -> str:
        async with _client(lambda request: _html()) as client:
            return await download(client, "https://nowhere.example/", resolve=resolve)

    with pytest.raises(DownloadRefusedError):
        asyncio.run(run())
