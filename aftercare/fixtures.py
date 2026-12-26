"""Explicitly synthetic data conforming to the original FlightDB schema."""
from datetime import date, timedelta

from .upstream import FlightDB

SCENARIO_CLOCK = "2026-06-01T12:00:00+00:00"


def demo_world() -> dict:
    flights = {}
    for number, depart, arrive, base in [
        ("SIM101", "08:00:00", "12:00:00", 180),
        ("SIM202", "18:00:00", "22:00:00", 220),
        ("SIM303", "20:00:00", "23:00:00", 260),
    ]:
        dates = {}
        for offset in range(4, 15):
            day = (date(2026, 6, 1) + timedelta(days=offset)).isoformat()
            dates[day] = {"status": "available", "available_seats": {
                "basic_economy": 8, "economy": 8, "business": 4},
                "prices": {"basic_economy": base, "economy": base + 50,
                           "business": base + 300}}
        flights[number] = {"flight_number": number, "origin": "SFO", "destination": "JFK",
                           "scheduled_departure_time_est": depart,
                           "scheduled_arrival_time_est": arrive, "dates": dates}
    users, reservations = {}, {}
    for uid, rid, cabin in [("alice", "AF1001", "economy"),
                            ("alice", "AF1002", "basic_economy"),
                            ("bob", "AF2001", "business")]:
        passenger = {"first_name": uid.title(), "last_name": "Example", "dob": "1995-01-01"}
        if uid not in users:
            users[uid] = {"user_id": uid, "name": {"first_name": uid.title(), "last_name": "Example"},
                          "address": {"address1": "Synthetic", "city": "Example", "country": "US",
                                      "state": "CA", "zip": "00000"},
                          "email": f"{uid}@example.test", "dob": "1995-01-01",
                          "payment_methods": {"gift_demo": {"source": "gift_card", "id": "gift_demo", "amount": 1000}},
                          "saved_passengers": [passenger], "membership": "regular", "reservations": []}
        price = flights["SIM101"]["dates"]["2026-06-05"]["prices"][cabin]
        reservations[rid] = {"reservation_id": rid, "user_id": uid, "origin": "SFO",
                             "destination": "JFK", "flight_type": "one_way", "cabin": cabin,
                             "flights": [{"flight_number": "SIM101", "date": "2026-06-05",
                                          "price": price, "origin": "SFO", "destination": "JFK"}],
                             "passengers": [passenger],
                             "payment_history": [{"payment_id": "gift_demo", "amount": price}],
                             "created_at": "2026-05-28T12:00:00", "total_baggages": 0,
                             "nonfree_baggages": 0, "insurance": "no", "status": None}
        flights["SIM101"]["dates"]["2026-06-05"]["available_seats"][cabin] -= 1
        users[uid]["reservations"].append(rid)
    # More involved fixture: round trip with a preserved return leg, plus a one-stop option.
    import copy

    for number, origin, destination, depart, arrive, economy in [
        ("SIM404", "JFK", "SFO", "14:00:00", "18:00:00", 250),
        ("SIM501", "SFO", "ORD", "09:00:00", "11:00:00", 120),
        ("SIM502", "ORD", "JFK", "13:00:00", "16:00:00", 130),
    ]:
        flights[number] = copy.deepcopy(flights["SIM101"])
        flights[number].update(flight_number=number, origin=origin, destination=destination,
                              scheduled_departure_time_est=depart,
                              scheduled_arrival_time_est=arrive)
        for instance in flights[number]["dates"].values():
            instance["available_seats"] = {"basic_economy": 8, "economy": 8, "business": 4}
            instance["prices"] = {"basic_economy": economy - 50, "economy": economy,
                                  "business": economy + 250}
    roundtrip = copy.deepcopy(reservations["AF1001"])
    roundtrip.update(reservation_id="AF1003", flight_type="round_trip")
    roundtrip["flights"].append({"flight_number": "SIM404", "date": "2026-06-12", "price": 250,
                                "origin": "JFK", "destination": "SFO"})
    roundtrip["payment_history"] = [{"payment_id": "gift_demo", "amount": 480}]
    reservations["AF1003"] = roundtrip
    users["alice"]["reservations"].append("AF1003")
    flights["SIM101"]["dates"]["2026-06-05"]["available_seats"]["economy"] -= 1
    flights["SIM404"]["dates"]["2026-06-12"]["available_seats"]["economy"] -= 1
    db = FlightDB.model_validate({"flights": flights, "users": users, "reservations": reservations})
    return {"db": db.model_dump(), "versions": {r: 1 for r in reservations},
            "clock": SCENARIO_CLOCK, "inventory_version": 1, "policy_version": "sim-v1"}
