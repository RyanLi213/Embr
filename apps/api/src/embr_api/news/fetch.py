"""Downloads a news page found by search, without letting a page trick the job.

The job runs inside Google Cloud, where some addresses lead to private things
(the metadata server that hands out the job's login, other services). A found
link, or a page it redirects to, could point there. So every address, and every
redirect, is checked before it's opened: web addresses only (http and https),
and the name must point only to public internet addresses. Pages are also kept
small (2 MB), quick (10 seconds) and HTML only, unless the caller asks for a
feed or JSON (the news feeds and PubMed's search API).

Known, accepted gap at this size: the name is looked up once to check it, and
again by httpx to connect. A site whose answer changes in between (DNS
rebinding) could slip through. The job only follows links from a short list of
trusted sites and a few fixed feed addresses, and it reads nothing but HTML,
feeds and JSON, so this is left for later.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import httpx

MAX_REDIRECTS = 3
MAX_BYTES = 2 * 1024 * 1024
TIMEOUT_SECONDS = 10
HTML_TYPES = frozenset({"text/html", "application/xhtml+xml"})
# News feeds (RSS) and PubMed's replies, for the callers that ask for them
XML_TYPES = frozenset(
    {"application/rss+xml", "application/atom+xml", "application/xml", "text/xml"}
)
JSON_TYPES = frozenset({"application/json"})
# How a refusal names what was expected
_KIND_NAMES = {HTML_TYPES: "HTML", XML_TYPES: "a feed", JSON_TYPES: "JSON"}
# Names that lead somewhere private whatever they point to
BLOCKED_NAMES = frozenset({"metadata.google.internal", "metadata", "localhost"})

# A name, e.g. "www.arthritis.org", to the addresses it points to
Resolve = Callable[[str], Awaitable[list[str]]]
# An address to its page's HTML. The job fixes the client with functools.partial
Download = Callable[[str], Awaitable[str]]


class Fetch(Protocol):
    """An address to its body, of one of the given kinds: `download` with the client fixed."""

    async def __call__(self, url: str, *, kinds: frozenset[str] = HTML_TYPES) -> str: ...


class DownloadRefusedError(Exception):
    """The page wasn't downloaded: refused for safety, too big, the wrong kind, or it failed."""


async def system_resolve(host: str) -> list[str]:
    """Looks a name up the usual way (DNS) and returns every address it points to."""
    found = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in found]


async def download(
    client: httpx.AsyncClient,
    url: str,
    resolve: Resolve = system_resolve,
    *,
    kinds: frozenset[str] = HTML_TYPES,
) -> str:
    """Returns the page's HTML (or a feed or JSON, when `kinds` asks for it), following
    at most 3 redirects, each one checked first."""
    for _ in range(MAX_REDIRECTS + 1):
        await _check_address(url, resolve)
        try:
            async with client.stream(
                "GET", url, timeout=TIMEOUT_SECONDS, follow_redirects=False
            ) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                return await _read_body(response, kinds)
        except httpx.HTTPError as error:
            raise DownloadRefusedError(f"download failed: {type(error).__name__}") from error
    raise DownloadRefusedError(f"more than {MAX_REDIRECTS} redirects")


async def _check_address(url: str, resolve: Resolve) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise DownloadRefusedError(f"not a web address: {parts.scheme or 'none'}")
    host = (parts.hostname or "").rstrip(".").lower()
    if not host or host in BLOCKED_NAMES:
        raise DownloadRefusedError("a private name")
    try:
        addresses = [str(ipaddress.ip_address(host))]
    except ValueError:
        try:
            addresses = await resolve(host)
        except OSError as error:
            raise DownloadRefusedError("the name couldn't be found") from error
    if not addresses or not all(_is_public(address) for address in addresses):
        raise DownloadRefusedError("points to a private address")


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    # is_global alone lets multicast through, so each kind is refused by name too
    return ip.is_global and not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


async def _read_body(response: httpx.Response, kinds: frozenset[str]) -> str:
    if response.is_error:
        raise DownloadRefusedError(f"the site answered {response.status_code}")
    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in kinds:
        expected = _KIND_NAMES.get(kinds, "the expected kind")
        raise DownloadRefusedError(f"not {expected}: {content_type or 'no type'}")
    declared = response.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BYTES:
        raise DownloadRefusedError("bigger than 2 MB")
    body = bytearray()
    async for chunk in response.aiter_bytes():
        body.extend(chunk)
        if len(body) > MAX_BYTES:
            raise DownloadRefusedError("bigger than 2 MB")
    try:
        return body.decode(response.charset_encoding or "utf-8", errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")
