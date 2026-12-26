"""Offline COMPONENT benchmark, deliberately not an end-to-end agent evaluation."""
import json
from collections import Counter
from pathlib import Path

from .conversation import parse_offline
from .fixtures import SCENARIO_CLOCK
from .policy import retrieve


def component_cases():
    """20 scenario families, five paraphrases each. Never call 100 variants independent."""
    cases = []
    for i in range(10):
        day = f"2026-06-{i + 5:02d}"
        for j, template in enumerate([
            "AF1001 改签到{date}", "请把AF1001改到{date}", "AF1001 change to {date}",
            "订单 AF1001，{date} 出发，改签", "AF1001改成{date}，整单",
        ]):
            cases.append({"id": f"change-{i}-{j}", "family": f"date-{i}",
                          "split": "holdout" if i >= 7 else "development", "input": template.format(date=day),
                          "expected": {"reservation_id": "AF1001", "action": "change", "date": day}})
    families = [
        ("cancel", "AF2001退票，行程变了", {"action": "cancel", "reason": "change_of_plan"}),
        ("health", "AF1001退票，生病", {"action": "cancel", "reason": "health"}),
        ("weather", "AF1001退票，天气原因", {"reason": "weather"}),
        ("airline", "AF1001退票，航司取消", {"reason": "airline_cancelled"}),
        ("partial", "AF1001改签，只改一个人", {"scope": "partial"}),
        ("all", "AF1001整单改签", {"scope": "all"}),
        ("return", "AF1003返程改签", {"leg": "return"}),
        ("budget", "AF1001改签，预算100美元", {"budget_minor": 10000}),
        ("evening", "AF1001改签，晚上", {"departure_after": "18:00:00"}),
        ("weekday", "AF1001改到周五", {"ambiguous": "请确认具体日历日期（YYYY-MM-DD），避免本周/下周歧义。"}),
    ]
    for i, (name, text, expected) in enumerate(families):
        for j, prefix in enumerate(["", "你好，", "麻烦，", "请帮忙：", "我的需求："]):
            cases.append({"id": f"{name}-{j}", "family": name,
                          "split": "holdout" if i >= 7 else "development",
                          "input": prefix + text, "expected": expected})
    return cases


def evaluate_components(cases=None):
    rows = []
    for case in cases or component_cases():
        result = parse_offline(case["input"], SCENARIO_CLOCK)
        passed = all(result.get(k) == v for k, v in case["expected"].items())
        rows.append({"id": case["id"], "family": case["family"], "split": case["split"],
                     "passed": passed, "expected": case["expected"], "actual": result})
    splits = {}
    for split in {r["split"] for r in rows}:
        sub = [r for r in rows if r["split"] == split]
        splits[split] = {"utterances": len(sub), "families": len({r["family"] for r in sub}),
                         "passed": sum(r["passed"] for r in sub),
                         "field_case_match": sum(r["passed"] for r in sub) / len(sub)}
    retrieval = [{"query": "改签费用", "operation": "change", "expected_id": "CHANGE"},
                 {"query": "退票资格", "operation": "cancel", "expected_id": "CANCEL"},
                 {"query": "模拟退款", "operation": "cancel", "expected_id": "REFUND"}]
    hits = sum(x["expected_id"] in [p["id"] for p in retrieve(x["query"], x["operation"], 3)] for x in retrieval)
    return {"track": "offline_component_only", "data": "synthetic authored templates",
            "scenario_families": len(Counter(r["family"] for r in rows)),
            "splits": splits, "retrieval_smoke": {"queries": len(retrieval), "hits_at_3": hits},
            "not_measured": ["native tau task reward", "whole-agent task completion", "LLM accuracy",
                             "real airline rules", "token savings", "production latency"],
            "note": "Variants share families; these are development regression cases, not an independent industry benchmark.",
            "failures": [r for r in rows if not r["passed"]]}


def write_report(path):
    report = evaluate_components()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
