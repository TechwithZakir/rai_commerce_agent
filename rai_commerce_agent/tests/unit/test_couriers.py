import json

import pytest

from rai_commerce_agent.commerce_agent_fulfilment.couriers.base import moves_forward
from rai_commerce_agent.commerce_agent_fulfilment.couriers.factory import courier_from_text
from rai_commerce_agent.commerce_agent_fulfilment.couriers.redx import RedXAdapter
from rai_commerce_agent.commerce_agent_fulfilment.couriers.steadfast import SteadfastAdapter
from rai_commerce_agent.commerce_agent_shop.stores.http import StoreError


def routes(table):
    calls = []

    def transport(url, headers, params, auth):
        calls.append((url, headers))
        for suffix, answer in table.items():
            if url.endswith(suffix):
                return answer
        return 404, None, {}

    transport.calls = calls
    return transport


def test_redx_track_maps_documented_statuses_and_keeps_events():
    t = routes(
        {
            "/parcel/info/21A": (
                200,
                {"parcel": {"tracking_id": "21A", "status": "delivery-in-progress"}},
                {},
            ),
            "/parcel/track/21A": (
                200,
                {
                    "tracking": [
                        {"message_en": "Package is created", "time": "2020-02-04T21:19:41.000Z"},
                        {"message_en": "Package is picked up", "time": "2020-02-05T11:41:03.000Z"},
                    ]
                },
                {},
            ),
        }
    )
    r = RedXAdapter("tok", "sandbox", transport=t).track("21A")
    assert (r.raw_status, r.status) == ("delivery-in-progress", "out_for_delivery")
    assert r.events[-1].text == "Package is picked up"
    url, headers = t.calls[0]
    assert (
        url.startswith("https://sandbox.redx.com.bd/v1.0.0-beta/")
        and headers["API-ACCESS-TOKEN"] == "Bearer tok"
    )


def test_redx_unmapped_words_stay_unmapped():
    a = RedXAdapter("t", transport=routes({}))
    for word in ("agent-hold", "agent-area-change", "paid", "something-new", None):
        assert a.normalise(word) is None
    assert a.normalise("ready-for-delivery") == "picked_up" and a.normalise("returned") == "returned"


def test_redx_webhook_payload():
    body = json.dumps(
        {
            "tracking_number": "21A",
            "timestamp": "t",
            "status": "delivered",
            "message_en": "ok",
            "invoice_number": "I",
            "delivery_type": "regular",
        }
    )
    (e,) = RedXAdapter("t", transport=routes({})).parse_webhook({}, body)
    assert (e.reference, e.status) == ("21A", "delivered")
    assert RedXAdapter("t", transport=routes({})).parse_webhook({}, "{}") == []


def test_redx_refuses_odd_reference_and_bad_environment():
    a = RedXAdapter("t", transport=routes({}))
    with pytest.raises(StoreError):
        a.track("../x?y")
    with pytest.raises(StoreError):
        RedXAdapter("t", "staging")


def test_steadfast_keeps_raw_status_and_maps_nothing():
    t = routes(
        {
            "/status_by_cid/98339475": (200, {"status": 200, "delivery_status": "partial_delivered"}, {}),
            "/trackings_by_invoice/INV1": (
                200,
                {
                    "status": 200,
                    "tracking": [
                        {
                            "text": "Consignment created by Sender(API).",
                            "status": 1,
                            "created_at": "2025-09-04T09:46:19.000000Z",
                        }
                    ],
                },
                {},
            ),
        }
    )
    a = SteadfastAdapter("k", "s", transport=t)
    r = a.track("98339475", "cid")
    assert (r.raw_status, r.status) == ("partial_delivered", None)
    assert t.calls[0][1]["api-key"] == "k" and t.calls[0][1]["secret-key"] == "s"
    assert a.track("INV1", "invoice").events[0].text.startswith("Consignment created")
    assert a.parse_webhook({}, "{}") == []
    with pytest.raises(StoreError):
        a.track("a/b")


def test_status_only_moves_forward():
    assert moves_forward(None, "booked") and moves_forward("picked_up", "delivered")
    assert not moves_forward("delivered", "in_transit") and not moves_forward("picked_up", None)
    assert not moves_forward("returned", "delivered") and moves_forward("in_transit", "cancelled")


def test_courier_from_text_is_plain_matching():
    assert (
        courier_from_text("RedX Delivery") == "redx" and courier_from_text("Steadfast Courier") == "steadfast"
    )
    assert courier_from_text("fedex") is None and courier_from_text(None) is None


def test_pathao_issues_a_password_grant_token_then_keeps_the_answer_as_text_only():
    from rai_commerce_agent.commerce_agent_fulfilment.couriers.pathao import PathaoAdapter

    posts, gets = [], []

    def post(url, headers, body, form):
        posts.append((url, body))
        return 200, {"access_token": "tkn", "refresh_token": "r", "expires_in": 100}, {}

    def get(url, headers, params, auth):
        gets.append((url, headers))
        return 200, {"code": 200, "data": {"data": {"consignment_id": "ABC123", "anything": "x"}}}, {}

    a = PathaoAdapter("cid", "sec", "me@example.com", "pw", transport=get, post_transport=post)
    r = a.track("ABC123")
    assert posts[0][0] == "https://api-hermes.pathao.com/aladdin/api/v1/issue-token"
    assert posts[0][1] == {
        "client_id": "cid",
        "client_secret": "sec",
        "username": "me@example.com",
        "password": "pw",
        "grant_type": "password",
    }
    assert (
        gets[0][0].endswith("/aladdin/api/v1/orders/ABC123") and gets[0][1]["Authorization"] == "Bearer tkn"
    )
    assert r.status is None and r.raw_status is None and "ABC123" in r.events[0].text
    assert a.parse_webhook({}, "{}") == [] and a.normalise("delivered") is None
    with pytest.raises(StoreError):
        a.track("a/b")
    with pytest.raises(StoreError):
        PathaoAdapter("cid", "sec", "", "pw")


def test_pathao_refused_login_never_echoes_the_password():
    from rai_commerce_agent.commerce_agent_fulfilment.couriers.pathao import PathaoAdapter

    a = PathaoAdapter("cid", "sec", "me@example.com", "PW-SECRET", post_transport=lambda *x: (401, None, {}))
    with pytest.raises(StoreError) as e:
        a.test_connection()
    assert "PW-SECRET" not in str(e.value) and "me@example.com" not in str(e.value)


def test_redx_parse_payload_is_pure_and_tolerant():
    from rai_commerce_agent.commerce_agent_fulfilment.couriers.redx import parse_payload

    (e,) = parse_payload({"tracking_number": 21, "status": "Delivery-In-Progress", "message_en": "out"})
    assert (e.reference, e.status, e.raw_status) == ("21", "out_for_delivery", "Delivery-In-Progress")
    (agent,) = parse_payload({"tracking_number": "9", "status": "agent-hold"})
    assert agent.status is None and agent.raw_status == "agent-hold"
    for bad in (None, [], "x", {}, {"status": "delivered"}):
        assert parse_payload(bad) == []


def test_redx_webhook_token_is_hashed_and_url_has_no_extra_data():
    from rai_commerce_agent.commerce_agent_fulfilment import redx_webhook as w

    token = w.new_token()
    assert len(token) >= 40 and w.new_token() != token
    assert w.hash_token(token) != token and len(w.hash_token(token)) == 64
    assert w.hash_token(token) == w.hash_token(token) and w.hash_token("") == w.hash_token(None)
