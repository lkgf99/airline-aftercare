"""Versioned, explicit simulated business rules, not real airline fare rules."""
import math
import os
import re
from collections import Counter
from datetime import datetime

POLICIES = [
    {"id": "AUTH", "version": "sim-v1", "title": "订单与确认", "operation": "all",
     "text": "只能处理当前模拟用户自己的订单。整单全部乘机人办理。明确确认具体方案后才执行；报价变更或过期须重新确认。"},
    {"id": "CHANGE", "version": "sim-v1", "title": "自愿改签", "operation": "change",
     "text": "基础经济舱不可改航班；经济舱允许同起终点改签，模拟手续费每人30美元；商务舱免手续费。保留航段按原价，变更航段补退票价差。"},
    {"id": "CANCEL", "version": "sim-v1", "title": "退票资格", "operation": "cancel",
     "text": "未飞订单在出票24小时内、航司取消、商务舱、或保险覆盖健康及天气原因时可整单退款。其他情况拒绝并可转人工复核。不得以用户坚持为由豁免。"},
    {"id": "REFUND", "version": "sim-v1", "title": "模拟退款", "operation": "cancel",
     "text": "本模拟仅支持单一礼品卡原路退款，退回尚未退还的支付余额；不收取消费。未支持的多支付方式、部分票券、已飞航段转人工。"},
    {"id": "INVENTORY", "version": "sim-v1", "title": "库存与有效期", "operation": "all",
     "text": "模拟报价有效期5分钟。执行前复查订单及库存版本和价格，成功时原子释放旧座位并占用新座位；结果未知需核对，不重复扣款。"},
]


class DomainError(Exception):
    def __init__(self, code, message, status=409):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def tokenize(s):
    # Deterministic bilingual sparse search: English terms + Chinese bigrams.
    words = re.findall(r"[a-z0-9_]+", s.lower())
    for run in re.findall(r"[\u4e00-\u9fff]+", s):
        words += [run[i:i + 2] for i in range(max(1, len(run) - 1))]
    return words


def retrieve(query: str, operation: str | None = None, limit=5):
    """Applicability filter followed by a BM25-style sparse score; no invented dense RAG."""
    docs = [p for p in POLICIES if p["operation"] in ("all", operation) or operation is None]
    tokens = [tokenize(p["title"] + p["text"]) for p in docs]
    avg = sum(map(len, tokens)) / max(1, len(tokens))
    scores = []
    for p, ts in zip(docs, tokens):
        counts = Counter(ts)
        score = 0.0
        for term in set(tokenize(query)):
            df = sum(term in t for t in tokens)
            tf = counts[term]
            idf = math.log(1 + (len(docs) - df + 0.5) / (df + 0.5))
            score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * len(ts) / max(1, avg)))
        scores.append({**p, "score": round(score, 4), "source": f"simulated-policy:{p['id']}@{p['version']}"})
    ordered = sorted(scores, key=lambda p: -p["score"])
    if os.getenv("AFTERCARE_EMBEDDING_ENABLED") == "1":
        from .retrieval import CompatibleEmbeddings, hybrid_rank

        return hybrid_rank(query, ordered, CompatibleEmbeddings(), limit)
    return [{**p, "retrieval": "sparse"} for p in ordered[:limit]]


def eligibility(world, reservation, action, reason):
    now = datetime.fromisoformat(world["clock"])
    if reservation.status == "cancelled":
        raise DomainError("CANCELLED", "该订单已经取消。")
    for f in reservation.flights:
        if f.date <= now.date().isoformat():
            raise DomainError("FLOWN_OR_TODAY", "当日或已飞航段不在自动办理范围，请转人工。")
    if action == "change":
        if reservation.cabin == "basic_economy":
            raise DomainError("BASIC_RESTRICTED", "基础经济舱不能自动改航班。", 422)
        return 3000 * len(reservation.passengers) if reservation.cabin == "economy" else 0
    created = datetime.fromisoformat(reservation.created_at).replace(tzinfo=now.tzinfo)
    hours = (now - created).total_seconds() / 3600
    airline_cancelled = any(world["db"]["flights"][f.flight_number]["dates"][f.date]["status"] == "cancelled"
                            for f in reservation.flights)
    if reason == "airline_cancelled" and not airline_cancelled:
        raise DomainError("UNVERIFIED_CANCELLATION", "航司取消需以模拟航班状态为依据，不能仅按用户描述办理。", 422)
    if not (0 <= hours <= 24 or airline_cancelled or reservation.cabin == "business"
            or (reservation.insurance == "yes" and reason in {"health", "weather"})):
        raise DomainError("REFUND_RESTRICTED", "当前模拟规则不允许退票，可创建人工复核工单。", 422)
    return 0
