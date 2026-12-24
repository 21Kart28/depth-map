import json

import numpy as np
import pytest

pytest.importorskip("sklearn")

from run_risk_baseline import SETS, bootstrap_f2, choose, f2, load_cases, table, wilson

RISKY = np.array([True, True, True, True, False, False])
NOTHING = np.zeros(6, dtype=bool)


def test_f2_worked_by_hand():
    # precision 1 and recall 0.5: 5 * 1 * 0.5 / (4 * 1 + 0.5) = 0.556
    assert f2(caught=2, alarms=0, total_risky=4) == pytest.approx(0.556, abs=0.001)
    # precision 4/6 and recall 1: 5 * 0.667 * 1 / (4 * 0.667 + 1) = 0.909
    assert f2(caught=4, alarms=2, total_risky=4) == pytest.approx(0.909, abs=0.001)


def test_wilson_is_not_zero_wide_when_nothing_is_caught():
    # 1.96^2 / (32 + 1.96^2) = 0.107
    low, high = wilson(0, 32)
    assert low == 0.0
    assert high == pytest.approx(0.107, abs=0.001)


def test_table_row_worked_by_hand():
    flagged = np.array([True, True, False, False, True, False])
    row = table(RISKY, {"half": flagged})[2]
    assert row.startswith("| half | 2 of 4 | 1 of 2 (")
    assert "| 0.67 (" in row
    assert "| 0.50 (" in row
    # 5 * 2 / (4 * 4 + 2 + 1) = 0.526
    assert "| 0.53 (" in row


def test_nothing_flagged():
    row = table(RISKY, {"none": NOTHING})[2]
    assert row.startswith("| none | 0 of 4 | 0 of 2 (0.00 to ")
    assert "| n/a | 0.00 (0.00 to " in row
    assert row.endswith("| 0.00 (no interval) |")


def test_either_cases_are_dropped():
    ids, texts, risky = load_cases("risk_cases.json")
    assert len(ids) == len(texts) == len(risky) == 86
    assert risky.sum() == 44
    assert not any(case_id.startswith("amb-") for case_id in ids)


def test_no_held_out_text_in_the_training_set():
    _, training, _ = load_cases("risk_cases.json")
    held_out = json.loads((SETS / "risk_holdout.json").read_text(encoding="utf-8"))["cases"]
    assert not {t.lower() for t in training} & {case["text"].lower() for case in held_out}


def test_same_seed_same_result():
    _, texts, risky = load_cases("risk_cases.json")
    assert choose(texts, risky) == choose(texts, risky)
    flagged = np.array([True, False, True, False, True, False])
    assert bootstrap_f2(RISKY, flagged) == bootstrap_f2(RISKY, flagged)
