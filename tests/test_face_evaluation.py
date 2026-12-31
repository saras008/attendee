import pytest

from app.biometrics.evaluation import METRICS, evaluate


def test_synthetic_error_rates_are_not_release_approval():
    counts = {name: [0, 100] for name in METRICS}
    counts["frr"] = [2, 100]
    report = evaluate(counts)
    assert report["frr"]["rate"] == 0.02
    assert report["far"]["ci95"][1] == pytest.approx(0.0369935, abs=1e-6)
    assert "within_limit" not in report["far"]
    limits = dict.fromkeys(METRICS, 0.04)
    report = evaluate(counts, limits)
    assert report["far"]["within_limit"]
    assert not report["frr"]["within_limit"]


@pytest.mark.parametrize("bad", [[0, 0], [-1, 10], [11, 10], [False, 10], [1.5, 3]])
def test_invalid_or_missing_trials_fail_closed(bad):
    counts = {name: [0, 100] for name in METRICS}
    with pytest.raises(ValueError):
        evaluate({**counts, "apcer_screen": bad})
    with pytest.raises(ValueError):
        evaluate(counts, {"far": 0.01})
    with pytest.raises(ValueError):
        evaluate({**counts, "employee_id": "forbidden"})
