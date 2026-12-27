"""Manual deal scans and one-shot delivery for the local application."""

from agents.messaging_agent import MessagingAgent
from agents.scanner_agent import ScannerAgent
from deals.rss import collect
from deals.store import BATCH, Conflict, Store


def scan(store: Store, agent: ScannerAgent, categories: list[str], offset: int):
    feeds = [f for f in store.feeds(enabled=True) if not categories or f.category in categories]
    batch = feeds[offset : offset + BATCH]
    if not batch:
        raise Conflict("No enabled feeds in this batch. Refresh the categories.")
    store.reserve_scan()
    candidates, failed = collect(batch)
    offers, skipped = agent.scan(candidates)
    return {
        "scan_id": store.remember(offers),
        "deals": offers,
        "failed_feeds": failed,
        "skipped_links": skipped,
        "feeds_checked": len(batch),
        "feeds_total": len(feeds),
        "next_offset": offset + BATCH if len(feeds) > offset + BATCH else None,
    }


def notify(store: Store, agent: MessagingAgent, scan_id: str, source_id: str):
    offer = store.claim(scan_id, source_id)
    try:
        agent.notify(offer)
    except Exception:
        store.finish(offer, "unconfirmed")
        raise
    store.finish(offer, "accepted")
