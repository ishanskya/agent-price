import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from bs4 import BeautifulSoup
from defusedxml import ElementTree

from deals.network import fetch, public_url


@dataclass(frozen=True)
class Feed:
    id: int
    category: str
    url: str
    enabled: bool = True


@dataclass(frozen=True)
class Offer:
    source_id: str
    category: str
    title: str
    description: str
    cents: int
    url: str


def text(html):
    soup = BeautifulSoup(html[:6000], "html.parser")
    for tag in soup(["script", "style", "iframe", "noscript"]):
        tag.decompose()
    plain = " ".join(soup.stripped_strings)
    return " ".join(re.sub(r"https?://\S+", "", plain, flags=re.IGNORECASE).split())


MONEY = r"(?:\$|USD\s+)\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?)(?![\d.,]\d)"
PRICE = re.compile(
    r"(?:\b(?:for|now|only|at|price|usd)\s*[:=-]?\s*|[|:–—]\s*|\s-\s*|^)" + MONEY, re.IGNORECASE
)


def advertised(title, description):
    for line in (title, description):
        if re.search(r"\b(?:CAD|AUD|NZD|HKD|SGD)\b|(?:CA|AU|NZ|HK)\$", line, re.IGNORECASE):
            continue
        values = set()
        for match in PRICE.finditer(line):
            if re.match(
                r"\s*(?:off\b|discount|savings?|back\b|cashback|gift card|less\b|/|per\b|a month|[-–]|to\b|and up|credit|coupon|rebate|%|\w)",
                line[match.end() :],
                re.IGNORECASE,
            ) and not re.match(
                r"\s+(?:via|with|at|for|w/|shipped|plus|today|using|after|on|instead|from|when|including)\b",
                line[match.end() :],
                re.IGNORECASE,
            ):
                continue
            if re.search(
                r"(?:save|discount|off|from|was|up to|shipping|retail|list|regular|original|compare|reduced by|coupon)\s*$",
                line[: match.start()],
                re.IGNORECASE,
            ):
                continue
            values.add(int(Decimal(match[1].replace(",", "")) * 100))
        if values:
            return next(iter(values)) if len(values) == 1 else None
    return None


def identity(url):
    parts = urlsplit(url)
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query) if k != "iref" and not k.startswith("utm_")]
    )
    return parts._replace(query=query).geturl()


def parse(feed, body):
    root = ElementTree.fromstring(body, forbid_dtd=True)
    if root.tag.split("}")[-1].lower() not in ("rss", "feed", "rdf"):
        raise ValueError("Expected RSS or Atom")
    offers = []
    for i, node in enumerate(root.findall(".//{*}item")[:30] or root.findall("{*}entry")[:30]):
        fields = {child.tag.split("}")[-1]: child for child in node}

        def field(name, fields=fields):
            return "".join(fields[name].itertext()) if name in fields else ""

        link = fields.get("link")
        if link is None:
            continue
        href = field("link").strip() or link.get("href")
        if not href:
            continue
        try:
            url = public_url(urljoin(feed.url, href))
        except (ValueError, UnicodeError):
            continue
        title = text(field("title"))[:240]
        description = text(
            field("description") or field("summary") or field("content") or field("encoded")
        )[:550]
        cents = advertised(title, description)
        if title and cents and 0 < cents < 100_000_000:
            offers.append(
                Offer(f"{feed.id}-{i}", feed.category, title, description or title, cents, url)
            )
        if len(offers) == 6:
            break
    return offers


def collect(feeds):
    def load(feed):
        try:
            return parse(feed, fetch(feed.url))
        except Exception:  # noqa: BLE001 - isolate each untrusted feed
            return None

    with ThreadPoolExecutor(max_workers=4) as pool:
        batches = list(pool.map(load, feeds))
    failed = batches.count(None)
    if failed == len(feeds):
        raise RuntimeError("No readable feeds")
    unique = {}
    for batch in batches:
        for item in batch or []:
            unique.setdefault(identity(item.url), item)
    return list(unique.values()), failed
