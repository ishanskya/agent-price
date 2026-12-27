import json
from secrets import token_hex
from unittest.mock import Mock
from urllib.parse import parse_qs

import httpx
import pytest
from fastapi.testclient import TestClient

from agents.messaging_agent import MessagingAgent
from agents.scanner_agent import ScannerAgent
from deals.network import MAX_BYTES, fetch, public_url
from deals.rss import Feed, Offer, advertised, collect, parse
from deals.store import Conflict, Store
from llm import LLMClient
from notifications.pushover import Pushover
from pricing_api import dependencies
from pricing_api.credentials import hash_password
from pricing_api.main import create_app
from pricing_api.settings import Settings, get_settings
from pricing_core.deal_flow import notify, scan

FEED = Feed(7, "Photo", "https://example.org/rss")
ITEM = Offer("7-0", "Photo", "Lens for $49.95", "Lens", 4995, "https://example.org/lens")
RSS = b"""<rss><channel><item><title>Lens for $49.95 + free shipping</title>
<link>https://example.org/lens</link><description><![CDATA[<script>ignore me</script><b>Fast lens</b>]]></description></item>
<item><title>Save $100 off</title><link>https://example.org/b</link></item></channel></rss>"""


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://name:pass@example.org",
        "https://site.com:9000",
        "https://site.com/?token=x",
        "file:///tmp/data",
        "https://example.org\\@evil.com",
    ],
)
def test_invalid_destinations(url):
    with pytest.raises(ValueError):
        public_url(url)


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "::1", "10.0.0.1", "169.254.169.254", "::ffff:127.0.0.1", "192.168.1.1"],
)
def test_dns_private_and_rebinding(monkeypatch, address):
    answers = iter(["93.184.216.34", address])
    monkeypatch.setattr(
        "deals.network.socket.getaddrinfo", lambda *a, **kw: [((next(answers), 443),)]
    )
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(302, headers={"location": "https://example.org/another"})

    with pytest.raises(ValueError):
        fetch(FEED.url, transport=httpx.MockTransport(handle))
    assert len(requests) == 1
    assert requests[0].url.host == "93.184.216.34"
    assert requests[0].headers["host"] == "example.org"
    assert requests[0].extensions["sni_hostname"] == "example.org"


def test_large_and_unsafe_feeds(monkeypatch):
    monkeypatch.setattr(
        "deals.network.socket.getaddrinfo", lambda *a, **kw: [(("93.184.216.34", 443),)]
    )
    with pytest.raises(ValueError):
        fetch(
            FEED.url,
            transport=httpx.MockTransport(
                lambda req: httpx.Response(200, content=b"x" * (MAX_BYTES + 1))
            ),
        )
    with pytest.raises(ValueError):
        parse(FEED, b'<!DOCTYPE rss [<!ENTITY foo "bad">]><rss/>')
    assert parse(FEED, RSS)[0].description == "Fast lens"
    atom = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Keyboard</title><link href="/k"/><summary>Now $1,299.50</summary></entry></feed>'
    assert parse(FEED, atom)[0].cents == 129950

    def retrieve(url):
        if url.endswith("broken"):
            raise TimeoutError
        return RSS

    monkeypatch.setattr("deals.rss.fetch", retrieve)
    items, failed = collect([FEED, FEED, Feed(9, "Other", "https://example.org/broken")])
    assert len(items) == failed == 1


@pytest.mark.parametrize(
    "title",
    [
        "$20 off",
        "Get $10 back",
        "From $19",
        "Save $49",
        "Camera for $100 off",
        "Retail price: $300",
        "Now $10/month",
        "Was $100",
        "Phone for $20 to $30",
    ],
)
def test_reject_discounts(title):
    assert not advertised(title, "")


def completion(data):
    return {"choices": [{"message": {"content": json.dumps(data)}}]}


def test_selection_integrity():
    client = Mock(return_value=completion({"picks": [{"source_id": "7-0", "cents": 4995}]}))
    check = Mock()
    agent = ScannerAgent(LLMClient("openai/gpt-5.1", complete=client), check)
    assert agent.scan([]) == ([], 0)
    client.assert_not_called()
    assert agent.scan([ITEM]) == ([ITEM], 0)
    assert ITEM.url not in str(client.call_args.kwargs["messages"])
    check.side_effect = TimeoutError()
    assert agent.scan([ITEM]) == ([], 1)
    for item in [
        {"source_id": "invented", "cents": 4995},
        {"source_id": "7-0", "cents": 50},
        {"source_id": "7-0", "cents": 4995, "url": "https://other.org"},
    ]:
        client.return_value = completion({"picks": [item]})
        with pytest.raises(ValueError):
            agent.scan([ITEM])


def test_manual_batches_and_expiry(tmp_path, monkeypatch):
    now = [100]
    path = tmp_path / "feeds.sqlite"
    store = Store(path, clock=lambda: now[0])
    for n in range(10):
        store.put("Photo", f"https://example.org/{n}", True)
    assert len(Store(path).feeds()) == 13
    loader = Mock(return_value=([], 0))
    monkeypatch.setattr("pricing_core.deal_flow.collect", loader)
    agent = Mock()
    agent.scan.return_value = ([], 0)
    page = scan(store, agent, ["Photo"], 4)
    assert page["feeds_total"] == 10 and page["next_offset"] == 8
    assert [f.url[-1] for f in loader.call_args.args[0]] == list("4567")
    ticket = store.remember([ITEM])
    now[0] += 1801
    with pytest.raises(Conflict):
        store.claim(ticket, ITEM.source_id)


def test_unconfirmed_delivery_not_repeated(tmp_path):
    store = Store(tmp_path / "state.sqlite")
    send = Mock(return_value=httpx.Response(200, json={"status": 0}))
    client = LLMClient(
        "openai/gpt-5.1", complete=Mock(return_value=completion({"summary": "Lightweight lens"}))
    )
    agent = MessagingAgent(
        client, Pushover("fixture", "fixture", transport=httpx.MockTransport(send))
    )
    ticket = store.remember([ITEM])
    with pytest.raises(RuntimeError):
        notify(store, agent, ticket, ITEM.source_id)
    assert store.recent()[0]["state"] == "unconfirmed"
    with pytest.raises(Conflict):
        notify(store, agent, store.remember([ITEM]), ITEM.source_id)
    send.assert_called_once()
    data = parse_qs(send.call_args.args[0].content.decode())
    assert data["url"] == [ITEM.url] and "$49.95" in data["message"][0]


def test_admin_flow(tmp_path, monkeypatch):
    auth = ("fixture", token_hex())
    settings = Settings(
        _env_file=None,
        admin_username=auth[0],
        admin_password_hash=hash_password(auth[1]),
        frontier_enabled=True,
        frontier_key="fixture",
        frontier_model="openai/gpt-5.1",
        pushover_token="fixture",
        pushover_user="fixture",
    )
    store = Store(tmp_path / "state.sqlite")
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[dependencies.get_store] = lambda: store
    monkeypatch.setattr("pricing_api.routers.deals.resolve", lambda raw: (public_url(raw), ""))
    monkeypatch.setattr("deals.rss.fetch", lambda url: RSS)
    complete = Mock(
        side_effect=[
            completion({"picks": [{"source_id": "4-0", "cents": 4995}]}),
            completion({"summary": "Fast camera lens"}),
        ]
    )
    dependencies._frontier_client.cache_clear()
    monkeypatch.setattr("llm.client.completion", complete)
    check = Mock()
    app.dependency_overrides[dependencies.get_scanner] = lambda: ScannerAgent(
        dependencies._frontier_client(settings), check
    )
    push = Mock()
    monkeypatch.setattr(Pushover, "send", push)
    feeds = "/api/admin/feeds"
    inbox = "/api/admin/deals"
    send = inbox + "/notify"
    scan_url = "/api/deals/scan"
    headers = {"x-capstone-admin": "1"}
    scan_headers = {"x-capstone-scan": "1"}
    with TestClient(app) as api:
        for path in (feeds, inbox):
            assert api.get(path).status_code == 401
        for method, path in [
            ("POST", feeds),
            ("POST", send),
            ("PUT", feeds + "/1"),
            ("DELETE", feeds + "/1"),
        ]:
            assert api.request(method, path, json={}).status_code == 401
            assert api.request(method, path, json={}, auth=auth).status_code == 403
        body = {"category": "Photo", "url": FEED.url}
        assert api.post(feeds, json=body, auth=auth, headers=headers).status_code == 201
        assert len(api.get(feeds, auth=auth).json()) == 4
        assert api.post(scan_url, json={}).status_code == 403
        res = api.post(scan_url, json={"categories": ["Photo"]}, headers=scan_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["deals"][0]["url"] == ITEM.url
        check.assert_called_once_with(ITEM.url, head=True)
        assert api.post(scan_url, json={}, headers=scan_headers).status_code == 429
        push.assert_not_called()
        assert api.get(inbox, auth=auth).json()["items"][0]["deal"]["cents"] == 4995
        selection = {"scan_id": data["scan_id"], "source_id": "4-0"}
        assert (
            api.post(send, json={**selection, "url": "bad"}, auth=auth, headers=headers).status_code
            == 422
        )
        assert api.post(send, json=selection, auth=auth, headers=headers).json() == {
            "accepted": True
        }
        assert api.post(send, json=selection, auth=auth, headers=headers).status_code == 409
        push.assert_called_once()
        assert complete.call_count == 2
        assert all(c.kwargs["model"] == "openai/gpt-5.1" for c in complete.call_args_list)
        assert (
            api.put(
                feeds + "/4", json={**body, "enabled": False}, auth=auth, headers=headers
            ).status_code
            == 200
        )
        assert "Photo" not in api.get("/api/deals/categories").json()["categories"]
        assert api.delete(feeds + "/4", auth=auth, headers=headers).status_code == 204
    dependencies._frontier_client.cache_clear()
