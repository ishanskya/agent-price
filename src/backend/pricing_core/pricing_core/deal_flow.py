"""Manual deal scans and one-shot delivery for the local application."""

from agents.messaging_agent import MessagingAgent
from agents.scanner_agent import ScannerAgent
from deals.rss import collect
from deals.store import BATCH, Conflict, Store


def scan(
    store: Store,
    agent: ScannerAgent,
    categories: list[str],
    offset: int,
    *,
    owner=None,
    unseen=False,
    source_ids=None,
):
    feeds = [f for f in store.feeds(enabled=True) if not categories or f.category in categories]
    if source_ids is not None:
        feeds = [f for f in feeds if f.id in source_ids]
        if len(feeds) != len(source_ids):
            raise Conflict("Refresh your selected sources.")
    batch = feeds[offset : offset + BATCH]
    if not batch:
        raise Conflict("No enabled feeds in this batch. Refresh the categories.")
    store.reserve_scan(owner)
    candidates, failed = collect(batch)
    if unseen:
        candidates = store.unseen(candidates)
    offers, skipped = agent.scan(candidates) if candidates else ([], 0)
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
