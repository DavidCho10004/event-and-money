"""통계 함수(stats.py)와 경로 지표(event_metrics.py) 단위 테스트 — 합성 데이터, 손계산 값과 대조"""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.services import stats
from backend.services.event_metrics import path_metrics, summarize


def test_sign_test_known_values():
    assert stats.sign_test_p(12, 24) == 1.0
    assert stats.sign_test_p(6, 6) == pytest.approx(2 / 64)
    assert stats.sign_test_p(5, 6) == pytest.approx(14 / 64)
    assert stats.sign_test_p(0, 0) is None


def test_perm_test_exact_and_undefined():
    # {1,2,3} vs {4,5,6}: 20개 분할 중 차이가 최대인 것은 2개
    assert stats.perm_test_p([1, 2, 3], [4, 5, 6]) == pytest.approx(2 / 20)
    assert stats.perm_test_p([1, 2], [1, 2]) == 1.0
    assert stats.perm_test_p([1], [2, 3]) is None


def test_boot_ci_contains_center_and_is_reproducible():
    xs = [1, 2, 3, 4, 5, 6, 7, 8, 9]
    lo, hi = stats.boot_ci(xs)
    assert lo <= 5 <= hi and (lo, hi) == stats.boot_ci(xs)
    assert stats.boot_ci([1, 2]) is None


def test_spearman_monotone_and_ties():
    rho, p = stats.spearman([1, 2, 3, 4, 5, 6], [1, 4, 9, 16, 25, 36])
    assert rho == pytest.approx(1.0) and p < 0.01
    assert stats.spearman([1, 1, 1, 1], [1, 2, 3, 4]) == (None, None)


ANCHOR = date(2020, 3, 2)


def _path(values, start=ANCHOR - timedelta(days=1)):
    return tuple(start + timedelta(days=i) for i in range(len(values))), tuple(float(v) for v in values)


def test_path_drop_and_recovery():
    d, c = _path([100, 95, 80, 90, 101, 110])
    m = path_metrics(d, c, ANCHOR, window=4)
    assert m["low_pct"] == pytest.approx(-20) and m["days_to_low"] == 1
    assert m["status"] == "recovered" and m["days_to_recover"] == 3 and m["complete"]


def test_path_no_loss_and_not_recovered():
    d, c = _path([100, 101, 102, 103])
    assert path_metrics(d, c, ANCHOR, window=2)["status"] == "no_loss"
    d, c = _path([100, 90, 85, 88])
    m = path_metrics(d, c, ANCHOR, window=30)
    assert m["status"] == "not_recovered" and m["recover_date"] is None and not m["complete"]


def test_path_without_prior_close_is_none_unless_new_listing():
    d, c = _path([100, 90, 120], start=ANCHOR)
    assert path_metrics(d, c, ANCHOR, window=2) is None
    m = path_metrics(d, c, ANCHOR, window=2, asset_class="stock_kr")
    assert m["base_kind"] == "listing_close" and m["low_pct"] == pytest.approx(-10)


def test_recovery_found_beyond_window():
    d, c = _path([100, 90, 91, 92, 93, 100])
    m = path_metrics(d, c, ANCHOR, window=2)
    assert m["status"] == "recovered" and m["days_to_recover"] == 4


def test_summarize():
    s = summarize([1, -2, 4, None])
    assert (s["n"], s["median"], s["up"], s["min"], s["max"]) == (3, 1, 2, -2, 4)
    assert summarize([None]) is None
