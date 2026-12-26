import pytest

from aftercare.models import QuoteInput
from aftercare.policy import DomainError
from aftercare.service import Aftercare
from aftercare.store import Store


@pytest.fixture
def service(tmp_path):
    return Aftercare(Store(tmp_path / "trip.sqlite3"))


def test_roundtrip_outbound_preserves_return_price(service):
    result = service.quote("alice", QuoteInput(reservation_id="AF1003", action="change", date="2026-06-06"))
    for o in result["offers"]:
        assert o["flights"][-1]["flight_number"] == "SIM404"
        assert o["flights"][-1]["date"] == "2026-06-12"
        assert o["flights"][-1]["price"] == 250


def test_roundtrip_return_only_preserves_outbound(service):
    result = service.quote("alice", QuoteInput(reservation_id="AF1003", action="change",
                          date="2026-06-13", leg="return"))
    o = result["offers"][0]
    assert o["flights"][0]["flight_number"] == "SIM101"
    assert o["flights"][0]["date"] == "2026-06-05"
    assert o["flights"][-1]["date"] == "2026-06-13"


def test_one_stop_option_has_valid_connection_and_fee(service):
    result = service.quote("alice", QuoteInput(reservation_id="AF1001", action="change", date="2026-06-06"))
    stop = next(o for o in result["offers"] if o["stops"] == 1)
    assert [f["flight_number"] for f in stop["flights"]] == ["SIM501", "SIM502"]
    assert stop["delta_minor"] == 5000  # (120 + 130 - 230) + 30
    conf = service.confirm("alice", stop["id"], stop["fingerprint"])
    service.execute("alice", stop["id"], conf["id"], "isolated-connection")
    r = next(r for r in service.snapshot("alice")["reservations"] if r["reservation_id"] == "AF1001")
    assert len(r["flights"]) == 2


@pytest.mark.parametrize("rid,date,leg", [("AF1001", "2026-06-06", "return"),
                                             ("AF1003", "2026-06-13", "outbound"),
                                             ("AF1003", "2026-06-04", "return")])
def test_invalid_trip_leg_constraints(service, rid, date, leg):
    with pytest.raises(DomainError):
        service.quote("alice", QuoteInput(reservation_id=rid, action="change", date=date, leg=leg))
