"""Read/quote/confirm/execute boundary around reused Sierra airline tools."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timedelta, timezone

from .models import QuoteInput
from .policy import DomainError, eligibility, retrieve
from .store import Store, uid
from .upstream import AirlineTools, FlightDB


def utcnow():
    return datetime.now(timezone.utc)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class Aftercare:
    def __init__(self, store: Store, now=utcnow):
        self.store, self.now = store, now

    @staticmethod
    def owned(world, actor, rid):
        r = world["db"]["reservations"].get(rid)
        if not r or r["user_id"] != actor:
            raise DomainError("NOT_FOUND", "当前用户下不存在此订单。", 404)
        return FlightDB.model_validate(world["db"]).reservations[rid]

    def snapshot(self, actor):
        with self.store.transaction() as c:
            w = self.store.world(c)
            db = FlightDB.model_validate(w["db"])
            if actor not in db.users:
                raise DomainError("NOT_FOUND", "模拟用户不存在。", 404)
            return {"simulation": True, "clock": w["clock"], "currency": "USD",
                    "user": {"id": actor, "name": db.users[actor].name.model_dump(),
                             "gift_balance_minor": round(db.users[actor].payment_methods["gift_demo"].amount * 100)},
                    "reservations": [{**r.model_dump(), "version": w["versions"][r.reservation_id]}
                                     for r in db.reservations.values() if r.user_id == actor],
                    "offers": self.store.list(c, "offer", actor),
                    "cases": self.store.list(c, "case", actor),
                    "events": self.store.events(c, actor)}

    def quote(self, actor, req: QuoteInput):
        with self.store.transaction() as c:
            w = self.store.world(c)
            r = self.owned(w, actor, req.reservation_id)
            if {p.payment_id for p in r.payment_history} != {"gift_demo"}:
                raise DomainError("PAYMENT_REVIEW", "当前扩展域只支持单一模拟礼品卡原路办理，多支付方式请转人工。", 422)
            if req.action == "cancel" and not req.reason:
                raise DomainError("MISSING_REASON", "请先说明退票原因。", 422)
            fee_minor = eligibility(w, r, req.action, req.reason)
            if req.cabin and req.cabin != r.cabin:
                raise DomainError("CABIN_SCOPE", "第一版保留原舱位办理；升降舱请转人工。", 422)
            candidates = []
            if req.action == "cancel":
                net = sum(p.amount for p in r.payment_history) * 100
                candidates.append({"flights": [], "cabin": r.cabin, "delta_minor": -net,
                                   "lines": [{"code": "REFUND", "label": "原支付净额退回", "amount_minor": -net}]})
            else:
                if not req.date:
                    raise DomainError("MISSING_DATE", "请说明目标出发日期。", 422)
                try:
                    target = datetime.strptime(req.date, "%Y-%m-%d").date()
                except ValueError as e:
                    raise DomainError("INVALID_DATE", "日期格式必须为 YYYY-MM-DD。", 422) from e
                if target.isoformat() <= datetime.fromisoformat(w["clock"]).date().isoformat():
                    raise DomainError("PAST_DATE", "目标日期必须晚于模拟业务日期。", 422)
                return self._quote_segments(c, w, actor, req, r, fee_minor)
            return self._save_offers(c, w, actor, req, r, candidates)

    def _quote_segments(self, c, w, actor, req, r, fee):
        """Replace one trip leg, preserving the other leg and all its historical prices."""
        if req.leg == "return" and r.flight_type != "round_trip":
            raise DomainError("NO_RETURN", "该订单没有返程。", 422)
        split = next((i + 1 for i, f in enumerate(r.flights) if f.destination == r.destination), None)
        if split is None:
            raise DomainError("ROUTE_REVIEW", "行程结构不明确，请人工复核。", 422)
        outbound, returning = r.flights[:split], r.flights[split:]
        if req.leg == "return":
            origin, dest = r.destination, r.origin
            if req.date <= outbound[-1].date:
                raise DomainError("RETURN_ORDER", "返程日期必须晚于保留去程。", 422)
        else:
            origin, dest = r.origin, r.destination
            if returning and req.date >= returning[0].date:
                raise DomainError("RETURN_ORDER", "去程日期必须早于保留返程。", 422)
        candidates = []
        query = AirlineTools(FlightDB.model_validate(w["db"]))
        routes = [[f] for f in query.search_direct_flight(origin, dest, req.date)]
        # Reuse original one-stop search only when it avoids its hard-coded overnight branch.
        # Extended fixture dates/times below are same-day, fixed benchmark local units.
        intermediates = {f.destination for f in query.db.flights.values() if f.origin == origin} - {origin, dest}
        for middle in sorted(intermediates):
            for first in query.search_direct_flight(origin, middle, req.date):
                for second in query.search_direct_flight(middle, dest, req.date):
                    if "+" in first.scheduled_arrival_time_est or "+" in second.scheduled_departure_time_est:
                        continue  # cross-midnight/date-zone paths need a richer provider; never guess
                    arrival = datetime.fromisoformat(req.date + "T" + first.scheduled_arrival_time_est)
                    departure = datetime.fromisoformat(req.date + "T" + second.scheduled_departure_time_est)
                    if timedelta(hours=1) <= departure - arrival <= timedelta(hours=6):
                        routes.append([first, second])
        for route in routes:
            f = route[0]
            if any(x.available_seats[r.cabin] < len(r.passengers) for x in route):
                continue
            if req.departure_after and f.scheduled_departure_time_est < req.departure_after:
                continue
            clone = AirlineTools(FlightDB.model_validate(w["db"]))
            # Quote is read-only: the upstream method combines price calculation with
            # simulated charging. Give ONLY the detached clone a pricing balance; the
            # stored account is checked again and charged atomically at execution.
            clone.db.users[actor].payment_methods["gift_demo"].amount = 1_000_000_000
            old = len(r.payment_history)
            replacement = [{"flight_number": x.flight_number, "date": req.date} for x in route]
            old_out = [{"flight_number": p.flight_number, "date": p.date} for p in outbound]
            old_return = [{"flight_number": p.flight_number, "date": p.date} for p in returning]
            new_flights = old_out + replacement if req.leg == "return" else replacement + old_return
            if new_flights == [{"flight_number": p.flight_number, "date": p.date} for p in r.flights]:
                continue
            updated = clone.update_reservation_flights(r.reservation_id, r.cabin,
                                                        new_flights, "gift_demo")
            delta = sum(p.amount for p in updated.payment_history[old:]) * 100
            candidates.append({"flights": [x.model_dump() for x in updated.flights], "cabin": r.cabin,
                               "delta_minor": delta + fee, "departure": f.scheduled_departure_time_est,
                               "stops": len(route) - 1,
                               "lines": [{"code": "FARE_DIFFERENCE", "label": "完整行程票价差", "amount_minor": delta},
                                         {"code": "CHANGE_FEE", "label": "模拟改签费", "amount_minor": fee}]})
        return self._save_offers(c, w, actor, req, r, candidates)

    def _save_offers(self, c, w, actor, req, r, candidates):
        if req.budget_minor is not None:
            candidates = [x for x in candidates if x["delta_minor"] <= req.budget_minor]
        candidates.sort(key=lambda x: (x["delta_minor"], x.get("departure", "")))
        evidence = retrieve("退票退款" if req.action == "cancel" else "改签费用", req.action)
        offers = []
        for x in candidates[:5]:
            body = {**x, "id": uid("offer"), "actor": actor, "reservation_id": r.reservation_id,
                    "reservation_version": w["versions"][r.reservation_id],
                    "inventory_version": w["inventory_version"], "policy_version": w["policy_version"],
                    "request_version": req.request_version, "action": req.action, "reason": req.reason,
                    "currency": "USD", "created_at": self.now().isoformat(),
                    "expires_at": (self.now() + timedelta(minutes=5)).isoformat(),
                    "status": "QUOTED", "payment_id": "gift_demo", "evidence": evidence}
            body["fingerprint"] = fingerprint(body)
            self.store.put(c, "offer", body["id"], actor, body)
            offers.append(body)
        self.store.event(c, actor, "offers.quoted", {"reservation_id": r.reservation_id,
                         "offer_ids": [o["id"] for o in offers], "request_version": req.request_version})
        return {"offers": offers, "evidence": evidence,
                "message": "请比较方案，确认前不会更改订单。" if offers else "没有满足日期、预算、时间与库存约束的方案，请调整条件。"}

    def _valid_offer(self, c, actor, oid):
        offer = self.store.get(c, "offer", oid, actor)
        if not offer:
            raise DomainError("NOT_FOUND", "方案不存在。", 404)
        if offer["status"] not in {"QUOTED", "CONFIRMED"}:
            raise DomainError("OFFER_STATE", "方案已失效或已经办理，请重新查看订单。")
        if self.now() >= datetime.fromisoformat(offer["expires_at"]):
            raise DomainError("EXPIRED", "报价已超过5分钟，请重新报价和确认。")
        w = self.store.world(c)
        r = self.owned(w, actor, offer["reservation_id"])
        if w["versions"][r.reservation_id] != offer["reservation_version"]:
            raise DomainError("STALE_ORDER", "订单版本已经变化，请重新报价。")
        if w["policy_version"] != offer["policy_version"] or w["inventory_version"] != offer["inventory_version"]:
            raise DomainError("REQUOTE", "规则、价格或库存版本已经变化，请重新报价和确认。")
        eligibility(w, r, offer["action"], offer["reason"])
        return offer, w, r

    def confirm(self, actor, oid, expected_fingerprint):
        with self.store.transaction() as c:
            o, _, _ = self._valid_offer(c, actor, oid)
            if expected_fingerprint != o["fingerprint"]:
                raise DomainError("CHANGED_OFFER", "确认内容与展示方案不一致。")
            if o.get("confirmation_id"):
                return self.store.get(c, "confirmation", o["confirmation_id"], actor)
            confirmation = {"id": uid("confirmation"), "offer_id": oid,
                            "fingerprint": o["fingerprint"], "confirmed_at": self.now().isoformat()}
            o.update(status="CONFIRMED", confirmation_id=confirmation["id"])
            self.store.put(c, "confirmation", confirmation["id"], actor, confirmation)
            self.store.put(c, "offer", oid, actor, o)
            self.store.event(c, actor, "offer.confirmed", confirmation)
            return confirmation

    def execute(self, actor, oid, confirmation_id, key, fault=None):
        """One local simulation transaction. fault is test-only and never exposed by API."""
        with self.store.transaction() as c:
            prior = self.store.get(c, "operation", actor + ":" + key, actor)
            if prior:
                if prior["offer_id"] != oid or prior["confirmation_id"] != confirmation_id:
                    raise DomainError("KEY_REUSED", "同一幂等键不能绑定不同方案或确认。")
                return {**prior, "idempotent": True}
            existing = self.store.get(c, "completed_offer", oid, actor)
            if existing:
                if existing["confirmation_id"] != confirmation_id:
                    raise DomainError("CONFIRMATION", "确认凭据不匹配。", 403)
                return {**existing, "idempotent": True}
            o, w, r = self._valid_offer(c, actor, oid)
            conf = self.store.get(c, "confirmation", confirmation_id, actor)
            if not conf or conf["offer_id"] != oid or conf["fingerprint"] != o["fingerprint"] or o["status"] != "CONFIRMED":
                raise DomainError("CONFIRMATION", "尚未明确确认当前方案。", 403)
            raw = w["db"]["reservations"][r.reservation_id]
            n = len(r.passengers)
            if o["action"] == "change":
                # Re-derive the reviewed line items before any mutation.
                fee = eligibility(w, r, "change", o["reason"])
                old_keys = Counter((f.flight_number, f.date, r.cabin) for f in r.flights)
                new_keys = Counter((f["flight_number"], f["date"], o["cabin"]) for f in o["flights"])
                recomputed = 0
                for f in o["flights"]:
                    kept = next((p for p in r.flights if p.flight_number == f["flight_number"] and p.date == f["date"] and r.cabin == o["cabin"]), None)
                    instance = w["db"]["flights"][f["flight_number"]]["dates"][f["date"]]
                    if not kept and instance["status"] != "available":
                        raise DomainError("INVENTORY", "航班不再可订，请重新报价。")
                    price = kept.price if kept else instance["prices"][o["cabin"]]
                    if f["price"] != price:
                        raise DomainError("PRICE_CHANGED", "票价已经变化，需重新确认。")
                    recomputed += price * n * 100
                expected = recomputed - sum(f.price for f in r.flights) * n * 100 + fee
                if expected != o["delta_minor"]:
                    raise DomainError("AMOUNT", "费用复核失败。")
                for (number, day, cabin), count in (new_keys - old_keys).items():
                    instance = w["db"]["flights"][number]["dates"][day]
                    if instance["available_seats"][cabin] < n * count:
                        raise DomainError("INVENTORY", "剩余座位不足。")
                    instance["available_seats"][cabin] -= n * count
                for (number, day, cabin), count in (old_keys - new_keys).items():
                    instance = w["db"]["flights"][number]["dates"][day]
                    if "available_seats" in instance:
                        instance["available_seats"][cabin] += n * count
                raw["flights"], raw["cabin"] = o["flights"], o["cabin"]
            else:
                expected = -sum(p.amount for p in r.payment_history) * 100
                if expected != o["delta_minor"]:
                    raise DomainError("AMOUNT", "退款余额与确认方案不一致。")
                raw["status"] = "cancelled"
                for f in r.flights:
                    instance = w["db"]["flights"][f.flight_number]["dates"][f.date]
                    if "available_seats" in instance:
                        instance["available_seats"][r.cabin] += n
            payment = w["db"]["users"][actor]["payment_methods"][o["payment_id"]]
            balance_minor = round(payment["amount"] * 100)
            if balance_minor < o["delta_minor"]:
                raise DomainError("BALANCE", "模拟礼品卡余额不足。")
            # Upstream monetary schema is integral dollars; fixture/rules stay integral.
            if o["delta_minor"] % 100:
                raise DomainError("UNSUPPORTED_PRECISION", "上游模拟模型仅支持整数美元，请转人工。")
            payment["amount"] = (balance_minor - o["delta_minor"]) / 100
            if o["delta_minor"]:
                raw["payment_history"].append({"payment_id": o["payment_id"], "amount": o["delta_minor"] // 100})
            w["versions"][r.reservation_id] += 1
            w["inventory_version"] += 1
            FlightDB.model_validate(w["db"])
            self.store.save_world(c, w)
            if fault == "after_world":
                raise RuntimeError("injected isolated persistence failure")
            result = {"id": uid("operation"), "offer_id": oid, "confirmation_id": confirmation_id,
                      "status": "SUCCEEDED", "simulation": True, "amount_minor": o["delta_minor"],
                      "currency": o["currency"], "reservation_id": r.reservation_id,
                      "completed_at": self.now().isoformat(), "idempotent": False}
            o["status"] = "SUCCEEDED"
            self.store.put(c, "offer", oid, actor, o)
            self.store.put(c, "operation", actor + ":" + key, actor, result)
            self.store.put(c, "completed_offer", oid, actor, result)
            self.store.event(c, actor, "operation.succeeded", result)
            return result

    def invalidate(self, actor, rid, reason):
        """New unconfirmed user facts invalidate old quotes for this reservation."""
        with self.store.transaction() as c:
            for o in self.store.list(c, "offer", actor):
                if o["reservation_id"] == rid and o["status"] in {"QUOTED", "CONFIRMED"}:
                    o.update(status="SUPERSEDED", invalidation_reason=reason)
                    self.store.put(c, "offer", o["id"], actor, o)
            self.store.event(c, actor, "request.revised", {"reservation_id": rid, "reason": reason})

    def review_case(self, actor, rid, reason):
        with self.store.transaction() as c:
            self.owned(self.store.world(c), actor, rid)
            case = {"id": uid("case"), "reservation_id": rid, "reason": reason[:2000],
                    "status": "NEEDS_REVIEW", "created_at": self.now().isoformat(),
                    "notice": "本地模拟工单；没有发送给真实航司或客服。"}
            self.store.put(c, "case", case["id"], actor, case)
            self.store.event(c, actor, "case.opened", case)
            return case
