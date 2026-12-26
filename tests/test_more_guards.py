from datetime import timedelta

import pytest

from aftercare.models import QuoteInput
from aftercare.policy import DomainError
from aftercare.service import Aftercare
from aftercare.store import Store


@pytest.fixture
def service(tmp_path):
    return Aftercare(Store(tmp_path / "guards.sqlite3"))


def mutate(service, f):
    with service.store.transaction() as c:
        w = service.store.world(c)
        f(w)
        service.store.save_world(c, w)


def test_within_24_hour_refund(service):
    mutate(service, lambda w: w["db"]["reservations"]["AF1001"].update(created_at="2026-06-01T00:00:00"))
    o = service.quote("alice", QuoteInput(reservation_id="AF1001", action="cancel", reason="change_of_plan"))["offers"][0]
    assert o["delta_minor"] == -23000


def test_insured_health_reason(service):
    mutate(service, lambda w: w["db"]["reservations"]["AF1001"].update(insurance="yes"))
    assert service.quote("alice", QuoteInput(reservation_id="AF1001", action="cancel", reason="health"))["offers"]
    with pytest.raises(DomainError):
        service.quote("alice", QuoteInput(reservation_id="AF1001", action="cancel", reason="change_of_plan"))


def test_flown_or_same_day_requires_review(service):
    mutate(service, lambda w: w.update(clock="2026-06-05T00:00:00+00:00"))
    with pytest.raises(DomainError) as e:
        service.quote("alice", QuoteInput(reservation_id="AF1001", action="change", date="2026-06-06"))
    assert e.value.code == "FLOWN_OR_TODAY"


def test_confirmation_expires_before_execution(service):
    o = service.quote("alice", QuoteInput(reservation_id="AF1001", action="change", date="2026-06-06"))["offers"][0]
    cid = service.confirm("alice", o["id"], o["fingerprint"])["id"]
    old_now = service.now()
    service.now = lambda: old_now + timedelta(minutes=6)
    with pytest.raises(DomainError) as e:
        service.execute("alice", o["id"], cid, "expired-confirm")
    assert e.value.code == "EXPIRED"


def test_reuse_operation_key_for_other_offer_is_rejected(service):
    offers = service.quote("alice", QuoteInput(reservation_id="AF1001", action="change", date="2026-06-06"))["offers"]
    c1 = service.confirm("alice", offers[0]["id"], offers[0]["fingerprint"])["id"]
    c2 = service.confirm("alice", offers[1]["id"], offers[1]["fingerprint"])["id"]
    service.execute("alice", offers[0]["id"], c1, "same-operation-key")
    with pytest.raises(DomainError) as e:
        service.execute("alice", offers[1]["id"], c2, "same-operation-key")
    assert e.value.code == "KEY_REUSED"


def test_other_confirmed_option_is_stale_after_execution(service):
    offers = service.quote("alice", QuoteInput(reservation_id="AF1001", action="change", date="2026-06-06"))["offers"]
    c1 = service.confirm("alice", offers[0]["id"], offers[0]["fingerprint"])["id"]
    c2 = service.confirm("alice", offers[1]["id"], offers[1]["fingerprint"])["id"]
    service.execute("alice", offers[0]["id"], c1, "first-operation")
    with pytest.raises(DomainError) as e:
        service.execute("alice", offers[1]["id"], c2, "second-operation")
    assert e.value.code == "STALE_ORDER"


def test_balance_failure_keeps_inventory_and_order_unchanged(service):
    mutate(service, lambda w: w["db"]["users"]["alice"]["payment_methods"]["gift_demo"].update(amount=0))
    o = service.quote("alice", QuoteInput(reservation_id="AF1001", action="change", date="2026-06-06"))["offers"][0]
    cid = service.confirm("alice", o["id"], o["fingerprint"])["id"]
    before = service.snapshot("alice")["reservations"]
    with pytest.raises(DomainError) as e:
        service.execute("alice", o["id"], cid, "insufficient-balance")
    assert e.value.code == "BALANCE"
    assert service.snapshot("alice")["reservations"] == before
