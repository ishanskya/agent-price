"""Public HTTPS only. Pin the checked address while preserving TLS hostname checks."""

import re
import socket
from ipaddress import ip_address
from time import monotonic
from urllib.parse import parse_qsl, urljoin, urlsplit

import httpx

MAX_BYTES = 512_000


def public_url(raw: str) -> str:
    if len(raw) > 1500 or re.search(r"[\s\\\x00-\x1f\x7f]", raw):
        raise ValueError("Invalid URL")
    parts = urlsplit(raw)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.port not in (443, None)
        or "@" in parts.netloc
        or "%" in parts.netloc
        or parts.fragment
    ):
        raise ValueError("Expected a public HTTPS URL without credentials")
    for key, _ in parse_qsl(parts.query, keep_blank_values=True):
        if re.search("token|secret|password|signature|key|auth|credential", key, re.IGNORECASE):
            raise ValueError("Credential parameters are not allowed")
    url = httpx.URL(raw)
    if (
        not url.host
        or url.host == "localhost"
        or url.host.endswith(".")
        or url.host.lower().endswith((".localhost", ".local", ".internal"))
    ):
        raise ValueError("Invalid destination")
    return str(url)


def resolve(raw: str):
    url = httpx.URL(public_url(raw))
    addresses = [
        ip_address(addr[0])
        for *_, addr in socket.getaddrinfo(url.raw_host.decode(), 443, type=socket.SOCK_STREAM)
    ]
    if not addresses or any(
        not ip.is_global
        or ip.is_multicast
        or ip.is_link_local
        or ip.is_loopback
        or ip.is_unspecified
        or ip.is_reserved
        or getattr(ip, "ipv4_mapped", None)
        or getattr(ip, "sixtofour", None)
        for ip in addresses
    ):
        raise ValueError("Nonpublic destination")
    return url, str(addresses[0])


def fetch(raw: str, *, head=False, transport=None):
    deadline = monotonic() + 10
    for _ in range(4):
        url, address = resolve(raw)
        host = url.raw_host.decode()
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise TimeoutError
        with (
            httpx.Client(transport=transport, trust_env=False, timeout=min(remaining, 5)) as client,
            client.stream(
                "HEAD" if head else "GET",
                url.copy_with(host=address),
                headers={
                    "Host": host,
                    "Accept-Encoding": "identity",
                    "User-Agent": "CapStoneRSS/1.0",
                },
                extensions={"sni_hostname": host},
            ) as response,
        ):
            if response.is_redirect:
                raw = urljoin(str(url), response.headers["location"])
                continue
            response.raise_for_status()
            if head:
                return b""
            if response.headers.get("content-encoding", "identity") != "identity":
                raise ValueError("Unexpected encoding")
            body = bytearray()
            for chunk in response.iter_bytes(chunk_size=16384):
                if len(body) + len(chunk) > MAX_BYTES or monotonic() > deadline:
                    raise ValueError("Feed exceeds budget")
                body.extend(chunk)
            return bytes(body)
    raise ValueError("Too many redirects")
