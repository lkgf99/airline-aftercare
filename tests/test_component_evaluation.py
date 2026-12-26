from aftercare.evaluation import component_cases, evaluate_components


def test_families_do_not_leak_across_splits():
    cases = component_cases()
    dev = {c["family"] for c in cases if c["split"] == "development"}
    holdout = {c["family"] for c in cases if c["split"] == "holdout"}
    assert not dev.intersection(holdout)
    assert len(cases) == 100 and len(dev | holdout) == 20


def test_offline_component_regressions():
    report = evaluate_components()
    assert not report["failures"]
    assert report["retrieval_smoke"]["hits_at_3"] == 3
