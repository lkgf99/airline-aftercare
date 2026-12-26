"""Isolated domain/service tests. No HTTP server, browser or end-to-end runner."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest

from aftercare.models import QuoteInput
from aftercare.policy import DomainError, retrieve
from aftercare.service import Aftercare
from aftercare.store import Store
from aftercare.upstream import AirlineTools, FlightDB


@pytest.fixture
def service(tmp_path):
    return Aftercare(Store(tmp_path / "isolated.sqlite3"))


def offer(service, actor="alice", rid="AF1001", action="change"):
    return service.quote(actor, QuoteInput(reservation_id=rid, action=action,
                        date="2026-06-06", reason="change_of_plan"))["offers"][0]


def confirmed(service, o, actor="alice"):
    return service.confirm(actor, o["id"], o["fingerprint"])["id"]


def world(service):
    with service.store.transaction() as c:
        return service.store.world(c)


def mutate(service, f):
    with service.store.transaction() as c:
        w = service.store.world(c)
        f(w)
        service.store.save_world(c, w)


def test_original_models_and_queries_are_actually_used(service):
    w = world(service)
    tools = AirlineTools(FlightDB.model_validate(w["db"]))
    assert len(tools.search_direct_flight("SFO", "JFK", "2026-06-06")) == 3


def test_quote_read_only_and_original_delta_plus_fee(service):
    before = world(service)
    o = offer(service)
    assert o["delta_minor"] == 3000  # same-price morning flight + explicit simulated fee
    assert o["lines"][0]["amount_minor"] == 0
    assert world(service) == before
    assert len(o["fingerprint"]) == 64


def test_owned_orders_only(service):
    with pytest.raises(DomainError, match="不存在"):
        offer(service, "alice", "AF2001")


def test_basic_change_denied(service):
    with pytest.raises(DomainError) as e:
        offer(service, rid="AF1002")
    assert e.value.code == "BASIC_RESTRICTED"


def test_economy_refund_not_allowed_after_24_hours(service):
    with pytest.raises(DomainError) as e:
        offer(service, action="cancel")
    assert e.value.code == "REFUND_RESTRICTED"


def test_airline_cancelled_must_be_verified(service):
    with pytest.raises(DomainError) as e:
        service.quote("alice", QuoteInput(reservation_id="AF1001", action="cancel", reason="airline_cancelled"))
    assert e.value.code == "UNVERIFIED_CANCELLATION"


def test_cancellation_reason_required(service):
    with pytest.raises(DomainError) as e:
        service.quote("bob", QuoteInput(reservation_id="AF2001", action="cancel"))
    assert e.value.code == "MISSING_REASON"


def test_budget_and_departure_filter(service):
    result = service.quote("alice", QuoteInput(reservation_id="AF1001", action="change",
                          date="2026-06-06", budget_minor=8000, departure_after="18:00:00"))
    assert len(result["offers"]) == 1
    assert result["offers"][0]["delta_minor"] == 7000


@pytest.mark.parametrize("value", ["2026-99-01", "not-a-date", "2026-01-01"])
def test_bad_dates(service, value):
    with pytest.raises(DomainError):
        service.quote("alice", QuoteInput(reservation_id="AF1001", action="change", date=value))


def test_no_offer_for_unavailable_day(service):
    assert not service.quote("alice", QuoteInput(reservation_id="AF1001", action="change",
                             date="2027-01-01"))["offers"]


def test_no_execute_without_confirmation(service):
    o = offer(service)
    before = world(service)
    with pytest.raises(DomainError) as e:
        service.execute("alice", o["id"], "invented", "test-no-confirm")
    assert e.value.code == "CONFIRMATION"
    assert world(service) == before


def test_fingerprint_mismatch_denied(service):
    o = offer(service)
    with pytest.raises(DomainError) as e:
        service.confirm("alice", o["id"], "different")
    assert e.value.code == "CHANGED_OFFER"


def test_cross_user_confirmation_denied(service):
    o = offer(service)
    with pytest.raises(DomainError):
        service.confirm("bob", o["id"], o["fingerprint"])


def test_confirmation_idempotent(service):
    o = offer(service)
    assert confirmed(service, o) == confirmed(service, o)


def test_expiry_denied_at_boundary(service):
    clock = datetime(2026, 12, 26, tzinfo=timezone.utc)
    service.now = lambda: clock
    o = offer(service)
    service.now = lambda: clock + timedelta(minutes=5)
    with pytest.raises(DomainError) as e:
        confirmed(service, o)
    assert e.value.code == "EXPIRED"


def test_transaction_updates_inventory_and_balance(service):
    o = offer(service)
    before = world(service)
    result = service.execute("alice", o["id"], confirmed(service, o), "isolated-once")
    after = world(service)
    assert result["status"] == "SUCCEEDED"
    assert after["db"]["flights"]["SIM101"]["dates"]["2026-06-05"]["available_seats"]["economy"] == before["db"]["flights"]["SIM101"]["dates"]["2026-06-05"]["available_seats"]["economy"] + 1
    assert after["db"]["flights"]["SIM101"]["dates"]["2026-06-06"]["available_seats"]["economy"] == 7
    assert after["db"]["users"]["alice"]["payment_methods"]["gift_demo"]["amount"] == 970
    assert after["versions"]["AF1001"] == 2


def test_duplicate_request_and_new_key_same_offer_do_not_charge_twice(service):
    o = offer(service)
    cid = confirmed(service, o)
    first = service.execute("alice", o["id"], cid, "repeat-one")
    second = service.execute("alice", o["id"], cid, "repeat-one")
    third = service.execute("alice", o["id"], cid, "repeat-two")
    assert first["id"] == second["id"] == third["id"]
    assert second["idempotent"] and third["idempotent"]
    assert world(service)["db"]["users"]["alice"]["payment_methods"]["gift_demo"]["amount"] == 970


def test_concurrent_same_offer_one_side_effect(service):
    o = offer(service)
    cid = confirmed(service, o)
    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(lambda i: service.execute("alice", o["id"], cid, f"parallel-{i}"), range(8)))
    assert len({r["id"] for r in results}) == 1
    assert sum(not r["idempotent"] for r in results) == 1


def test_business_refund_once_and_releases_seat(service):
    o = offer(service, "bob", "AF2001", "cancel")
    assert o["delta_minor"] == -48000
    cid = confirmed(service, o, "bob")
    service.execute("bob", o["id"], cid, "refund-one")
    service.execute("bob", o["id"], cid, "refund-again")
    w = world(service)
    assert w["db"]["users"]["bob"]["payment_methods"]["gift_demo"]["amount"] == 1480
    assert sum(p["amount"] for p in w["db"]["reservations"]["AF2001"]["payment_history"]) == 0
    assert w["db"]["flights"]["SIM101"]["dates"]["2026-06-05"]["available_seats"]["business"] == 4


@pytest.mark.parametrize("field", ["inventory_version", "policy_version"])
def test_changed_world_requires_requote(service, field):
    o = offer(service)
    cid = confirmed(service, o)
    mutate(service, lambda w: w.update({field: 99 if field == "inventory_version" else "sim-v2"}))
    with pytest.raises(DomainError) as e:
        service.execute("alice", o["id"], cid, "stale-data")
    assert e.value.code == "REQUOTE"


def test_direct_price_change_without_version_still_detected(service):
    o = offer(service)
    cid = confirmed(service, o)
    mutate(service, lambda w: w["db"]["flights"]["SIM101"]["dates"]["2026-06-06"]["prices"].update(economy=999))
    with pytest.raises(DomainError) as e:
        service.execute("alice", o["id"], cid, "price-change")
    assert e.value.code == "PRICE_CHANGED"


def test_seat_shortage_without_version_still_detected(service):
    o = offer(service)
    cid = confirmed(service, o)
    mutate(service, lambda w: w["db"]["flights"]["SIM101"]["dates"]["2026-06-06"]["available_seats"].update(economy=0))
    with pytest.raises(DomainError) as e:
        service.execute("alice", o["id"], cid, "seat-change")
    assert e.value.code == "INVENTORY"


def test_database_failure_rolls_back_all_mutations(service):
    o = offer(service)
    cid = confirmed(service, o)
    before = world(service)
    with pytest.raises(RuntimeError, match="injected"):
        service.execute("alice", o["id"], cid, "rollback-key", fault="after_world")
    assert world(service) == before
    assert service.execute("alice", o["id"], cid, "rollback-key")["status"] == "SUCCEEDED"


def test_old_request_invalidates_confirmed_offer(service):
    o = offer(service)
    cid = confirmed(service, o)
    service.invalidate("alice", "AF1001", "客户改变日期")
    with pytest.raises(DomainError) as e:
        service.execute("alice", o["id"], cid, "superseded")
    assert e.value.code == "OFFER_STATE"


def test_review_case_is_real_local_record(service):
    case = service.review_case("alice", "AF1002", "申请复核")
    assert case["status"] == "NEEDS_REVIEW"
    assert service.snapshot("alice")["cases"][0]["id"] == case["id"]


def test_policy_applicability_filter():
    assert all(p["operation"] in {"all", "change"} for p in retrieve("退票", "change"))


def test_state_survives_new_service_instance(service):
    o = offer(service)
    restored = Aftercare(Store(service.store.path))
    assert any(x["id"] == o["id"] for x in restored.snapshot("alice")["offers"])
