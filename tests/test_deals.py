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
    planner = Mock()
    planner.plan.return_value = {
        "deal": None,
        "count": 0,
        "estimated": None,
        "savings": None,
        "notification": "not sent",
        "failed": 0,
        "more": False,
    }
    app.dependency_overrides[dependencies.get_planner] = lambda: planner
    with TestClient(app) as api:
        assert api.get("/api/admin/planner/latest").status_code == 401
        assert (
            api.post("/api/admin/planner/start", auth=auth, json={"source_ids": [1]}).status_code
            == 403
        )
        path = "/api/admin/planner/run"
        assert api.post(path, json={}).status_code == 401
        assert api.post(path, json={}, auth=auth).status_code == 403
        planner.plan.assert_not_called()
        assert api.post(path, json={}, auth=auth, headers=headers).status_code == 200
        planner.plan.assert_called_once_with(None, offset=0)
        assert api.post(path, json={"batch": 0}, auth=auth, headers=headers).status_code == 422
        assert api.post(path, json={"batch": 2}, auth=auth, headers=headers).status_code == 409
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


def test_failed_batch_can_advance(tmp_path, monkeypatch):
    store = Store(tmp_path / "feeds.sqlite")
    for n in range(2):
        store.put("Other", f"https://example.org/rss{n}", True)
    monkeypatch.setattr("deals.rss.fetch", Mock(side_effect=TimeoutError))
    agent = Mock()
    result = scan(store, agent, [], 0)
    assert result["failed_feeds"] == result["next_offset"] == 4
    agent.scan.assert_not_called()


def test_planner(tmp_path):
    from dataclasses import replace

    from agents.planning_agent import AutonomousPlanningAgent

    store = Store(tmp_path / "plan.sqlite")
    other = replace(ITEM, source_id="7-1", url="https://example.org/b")
    scanner = Mock(
        return_value={
            "scan_id": "id",
            "deals": [ITEM, other],
            "feeds_checked": 1,
            "failed_feeds": 0,
            "next_offset": None,
        }
    )

    def call(name, key=None):
        return {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "tool_calls": [
                            {
                                "id": token_hex(),
                                "function": {
                                    "name": name,
                                    "arguments": json.dumps({"source_id": key} if key else {}),
                                },
                            }
                        ],
                    }
                }
            ]
        }

    complete = Mock()
    ensemble = Mock()
    planner = AutonomousPlanningAgent(
        LLMClient("openai/gpt-5.1", complete=complete), scanner, ensemble, store
    )
    send = Mock()
    steps = [
        call("scan_the_internet_for_bargains"),
        call("estimate_true_value", "7-0"),
        call("estimate_true_value", "7-1"),
    ]
    ensemble.price.return_value = 50
    complete.side_effect = steps
    assert planner.plan(send)["deal"] is None
    complete.side_effect = steps[:2] + [call("estimate_true_value", "7-0")]
    with pytest.raises(ValueError):
        planner.plan(send)
    send.assert_not_called()
    ensemble.price.side_effect = [60, 90]
    complete.side_effect = steps + [call("notify_user_of_deal", "7-1")]
    result = planner.plan(send)
    assert result["notification"] == "accepted" and result["savings"] == 4005
    send.assert_called_once_with("id", "7-1")
    assert Store(store.path).unseen([ITEM, other]) == [ITEM]
    complete.side_effect = steps + [call("notify_user_of_deal", "7-1")]
    ensemble.price.side_effect = [60, 90]
    with pytest.raises(Conflict):
        planner.plan(send)
    send.assert_called_once()
    complete.side_effect = steps + [call("notify_user_of_deal", "7-0")]
    ensemble.price.side_effect = [90, 60]
    send.side_effect = RuntimeError
    assert planner.plan(send)["notification"] == "unconfirmed"
    scanner.return_value["deals"] = []
    complete.side_effect = [call("scan_the_internet_for_bargains")]
    assert planner.plan()["count"] == 0


def test_planner_fifth_feed(tmp_path, monkeypatch):
    from functools import partial

    from agents.planning_agent import AutonomousPlanningAgent

    store = Store(tmp_path / "batch.sqlite")
    for i in range(2):
        store.put("Other", f"https://example.org/{i}", True)
    loader = Mock(return_value=([], 1))
    monkeypatch.setattr("pricing_core.deal_flow.collect", loader)
    client = Mock()
    client.tools.return_value = {
        "tool_calls": [
            {"id": "one", "function": {"name": "scan_the_internet_for_bargains", "arguments": "{}"}}
        ]
    }
    planner = AutonomousPlanningAgent(
        client, partial(scan, store, Mock(), [], unseen=True), Mock(), store
    )
    with pytest.raises(Conflict, match="All selected"):
        planner.plan(offset=4)
    assert [feed.id for feed in loader.call_args.args[0]] == [5]


@pytest.mark.parametrize("mode", ["preview", "send", "unauthorized", "duplicate"])
def test_planner_transcript(tmp_path, monkeypatch, mode):
    from dataclasses import replace
    from functools import partial

    from agents.ensemble_agent import EnsembleAgent
    from agents.planning_agent import AutonomousPlanningAgent

    other = replace(ITEM, source_id="7-1", url="https://example.org/b")
    monkeypatch.setattr("pricing_core.deal_flow.collect", lambda feeds: ([ITEM, other], 0))
    store = Store(tmp_path / "transcript.sqlite")
    scanner = ScannerAgent(
        LLMClient(
            "gpt-5.1",
            complete=Mock(
                return_value=completion(
                    {"picks": [{"source_id": o.source_id, "cents": o.cents} for o in [ITEM, other]]}
                )
            ),
        ),
        Mock(),
    )
    specialist = Mock(side_effect=[70, 100])
    from agents.frontier_agent import FrontierAgent
    from retrieval.search import Comparable

    retrieve = Mock(return_value=[Comparable(f"Lens {i}", 50, "Photo") for i in range(5)])
    frontier = FrontierAgent(
        LLMClient("gpt-5.1", complete=Mock(return_value=completion(50))), retrieve
    )
    ensemble = EnsembleAgent(specialist, frontier)
    destination = Mock()
    messenger = MessagingAgent(
        LLMClient("gpt-5.1", complete=Mock(return_value=completion({"summary": "Camera lens"}))),
        destination,
    )

    def request(uid, name, key=None):
        return {
            "id": uid,
            "type": "function",
            "function": {"name": name, "arguments": json.dumps({"source_id": key} if key else {})},
        }

    selection = "preview_deal" if mode == "preview" else "notify_user_of_deal"
    last = [request("d", selection, "7-1")]
    if mode == "duplicate":
        last.append(request("e", selection, "7-1"))
    turns = iter(
        [
            [request("a", "scan_the_internet_for_bargains")],
            [
                request("b", "estimate_true_value", "7-0"),
                request("c", "estimate_true_value", "7-1"),
            ],
            last,
            [],
        ]
    )

    def respond(**kwargs):
        calls = next(turns)
        message = (
            {"role": "assistant", "tool_calls": calls}
            if calls
            else {"role": "assistant", "content": "OK"}
        )
        return {"choices": [{"message": message}]}

    complete = Mock(side_effect=respond)
    planner = AutonomousPlanningAgent(
        LLMClient("openai/gpt-5.1", complete=complete),
        partial(scan, store, scanner, [], unseen=True),
        ensemble,
        store,
    )
    send = partial(notify, store, messenger) if mode in ("send", "duplicate") else None
    if mode in ("unauthorized", "duplicate"):
        with pytest.raises(ValueError):
            planner.plan(send)
        destination.send.assert_not_called()
        assert store.unseen([other]) == [other]
        return
    from agents.progress import observer

    events = []
    token = observer.set(lambda agent, detail, state: events.append((agent, state)))
    try:
        result = planner.plan(send)
    finally:
        observer.reset(token)
    completed = [a for a, state in events if state == "completed" and a != "Planning"]
    assert completed == ["Scanner"] + ["Frontier", "Specialist", "Ensemble"] * 2 + (
        ["Messaging"] if send else []
    )
    assert ("Messaging", "completed" if send else "skipped") in events
    assert result["estimated"] == 9000 and result["deal"] == other
    assert specialist.call_count == retrieve.call_count == 2
    assert destination.send.call_count == int(mode == "send")
    assert complete.call_count == 4
    history = complete.call_args.kwargs["messages"]
    assert [m["role"] for m in history[2:]] == [
        "assistant",
        "tool",
        "assistant",
        "tool",
        "tool",
        "assistant",
        "tool",
    ]
    assert [m["tool_call_id"] for m in history if m["role"] == "tool"] == list("abcd")
    assert json.loads(history[-1]["content"])["notification"] == result["notification"]
    assert "tools" not in complete.call_args.kwargs


def test_live_progress(tmp_path):
    from threading import Event
    from time import sleep

    from fastapi import HTTPException

    from agents.progress import report
    from pricing_api.services.planner import latest, start

    store = Store(tmp_path / "live.sqlite")
    release = Event()
    entered = Event()

    def action():
        report("Scanner", "Checking sources")
        entered.set()
        release.wait(3)
        raise RuntimeError("private provider payload")

    start(store, action, ["Photo"], False)
    assert entered.wait(2)
    assert latest(store)["events"][-1]["agent"] == "Scanner"
    with pytest.raises(HTTPException):
        start(store, action, ["Photo"], False)
    release.set()
    for _ in range(100):
        if latest(store)["state"] == "failed":
            break
        sleep(0.01)
    assert latest(store)["state"] == "failed"
    assert "private provider" not in str(latest(store))
