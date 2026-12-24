"""
함정 점검(trap_checks) 단위 테스트 + get_buy_review 구조 검증

검증 항목:
  1. 시장별 등급 — ① KOSDAQ A / KOSPI C, ② KOSDAQ A / KOSPI C,
     ③ KOSPI B / KOSDAQ C, ④ C, ⑤ C
  2. 비히트 케이스 (모든 조건 미충족 → hit 0)
  3. 결측값 안전성 (None 이면 비히트, 예외 없음)
  4. 백분위 경계 (80.0 → 히트, 79.99 → 비히트) + pct_ranks_6m 계산
  5. get_buy_review: 매수 게이트(delta>0) 제거 확인 — delta<=0 종목 포함,
     정렬이 n_traps 내림차순

실행: pytest tests/test_trap_checks.py -v
"""
from pathlib import Path

import pytest

from backend.services.buy_review import (
    trap_checks, pct_ranks_6m, get_buy_review, PROCESSED_DIR,
    TOP_PCT_CUT, STRENGTH_RANK_CUT, DRAWDOWN_CUT, RANK_1W_CUT, GRADE_ORDER,
)


def _row(**kw):
    """테스트용 최소 행 — 기본값은 어떤 함정에도 걸리지 않는 '깨끗한' 종목"""
    base = {
        "code": "000000", "name": "테스트",
        "price_chg_6m": 5.0,        # 상승도 낙폭도 아님
        "strength_rank_1m": 500,    # 강도 상위 30 아님
        "rank_1w": 500,             # 1주 변화폭 상위 30 아님
        "indiv_crowd_3m": False, "indiv_crowd_1m": False,
        "indiv_crowd_rank_3m": None, "indiv_crowd_rank_1m": None,
    }
    base.update(kw)
    return base


def _by_key(traps):
    return {t["key"]: t for t in traps}


# ── 1. 시장별 등급 ─────────────────────────────────────────────
def test_trap1_kosdaq_chase_grade_by_market():
    """① 6개월 상승 상위 20%: KOSDAQ A, KOSPI C (둘 다 hit)"""
    row = _row(price_chg_6m=150.0)
    kq = _by_key(trap_checks(row, "KOSDAQ", 95.0))["f2_kosdaq_chase"]
    kp = _by_key(trap_checks(row, "KOSPI", 95.0))["f2_kosdaq_chase"]
    assert kq["hit"] and kq["grade"] == "A"
    assert "−11.2%p" in kq["basis"] and "t=−6.4" in kq["basis"]
    assert kp["hit"] and kp["grade"] == "C"


def test_trap2_frgn_spike_grade_by_market():
    """② 1개월 외인 강도순위 ≤ 30: KOSDAQ A, KOSPI C"""
    row = _row(strength_rank_1m=STRENGTH_RANK_CUT)
    kq = _by_key(trap_checks(row, "KOSDAQ", 50.0))["frgn_spike_1m"]
    kp = _by_key(trap_checks(row, "KOSPI", 50.0))["frgn_spike_1m"]
    assert kq["hit"] and kq["grade"] == "A" and "−2.4%p" in kq["basis"]
    assert kp["hit"] and kp["grade"] == "C"
    # 31위는 비히트
    assert not _by_key(trap_checks(_row(strength_rank_1m=31), "KOSDAQ", 50.0))["frgn_spike_1m"]["hit"]


def test_trap3_indiv_crowd_grade_by_market():
    """③ 개인 몰림 3m 또는 1m: KOSPI B, KOSDAQ C"""
    for kw in ({"indiv_crowd_3m": True}, {"indiv_crowd_1m": True}):
        kp = _by_key(trap_checks(_row(**kw), "KOSPI", 50.0))["indiv_crowd_h3"]
        kq = _by_key(trap_checks(_row(**kw), "KOSDAQ", 50.0))["indiv_crowd_h3"]
        assert kp["hit"] and kp["grade"] == "B" and "−3.8%p" in kp["basis"]
        assert kq["hit"] and kq["grade"] == "C"
    # E1 '사건 국면 −9.7%p' 문구는 교정으로 강등 — 어디에도 없어야 함
    for m in ("KOSPI", "KOSDAQ"):
        for t in trap_checks(_row(indiv_crowd_3m=True), m, 50.0):
            assert "9.7" not in t["basis"] and "9.7" not in t["advice"]


def test_trap4_drawdown_grade_c_both_markets():
    """④ 6개월 ≤ −20%: 양 시장 C"""
    for m in ("KOSPI", "KOSDAQ"):
        t = _by_key(trap_checks(_row(price_chg_6m=DRAWDOWN_CUT), m, 10.0))["drawdown_c2"]
        assert t["hit"] and t["grade"] == "C"
    assert not _by_key(trap_checks(_row(price_chg_6m=-19.9), "KOSPI", 10.0))["drawdown_c2"]["hit"]


def test_trap5_gap_chase_grade_c_both_markets():
    """⑤ 1주 외인 변화폭 순위 ≤ 30: 양 시장 C"""
    for m in ("KOSPI", "KOSDAQ"):
        t = _by_key(trap_checks(_row(rank_1w=RANK_1W_CUT), m, 50.0))["gap_chase_a"]
        assert t["hit"] and t["grade"] == "C" and "시가" in t["basis"]
    assert not _by_key(trap_checks(_row(rank_1w=31), "KOSPI", 50.0))["gap_chase_a"]["hit"]


# ── 2. 비히트 ──────────────────────────────────────────────────
def test_clean_row_has_no_hits_and_full_structure():
    traps = trap_checks(_row(), "KOSPI", 50.0)
    assert len(traps) == 5
    assert sum(t["hit"] for t in traps) == 0
    for t in traps:
        assert set(t) >= {"key", "name", "hit", "grade", "evidence", "basis", "advice"}
        assert t["grade"] in GRADE_ORDER


# ── 3. 결측값 안전성 ──────────────────────────────────────────
def test_missing_values_are_safe_non_hits():
    row = _row(price_chg_6m=None, strength_rank_1m=None, rank_1w=None,
               indiv_crowd_3m=False, indiv_crowd_1m=False)
    traps = trap_checks(row, "KOSDAQ", None)
    assert sum(t["hit"] for t in traps) == 0
    assert "없음" in _by_key(traps)["f2_kosdaq_chase"]["evidence"]
    # 키 자체가 빠진 행도 예외 없이 처리
    traps2 = trap_checks({"code": "x", "name": "y"}, "KOSPI", None)
    assert len(traps2) == 5 and sum(t["hit"] for t in traps2) == 0


def test_unknown_market_falls_back_to_kospi():
    t = _by_key(trap_checks(_row(indiv_crowd_1m=True), "NASDAQ", 50.0))["indiv_crowd_h3"]
    assert t["grade"] == "B"   # KOSPI 등급


# ── 4. 백분위 경계 ────────────────────────────────────────────
def test_percentile_boundary():
    row = _row(price_chg_6m=30.0)
    assert _by_key(trap_checks(row, "KOSDAQ", TOP_PCT_CUT))["f2_kosdaq_chase"]["hit"]
    assert not _by_key(trap_checks(row, "KOSDAQ", TOP_PCT_CUT - 0.01))["f2_kosdaq_chase"]["hit"]


def test_pct_ranks_6m_computation():
    rows = [{"code": f"{i:06d}", "price_chg_6m": v}
            for i, v in enumerate([-30, -10, 0, 10, 20, 30, 40, 50, 60, 70])]
    rows.append({"code": "999999", "price_chg_6m": None})
    pr = pct_ranks_6m(rows)
    assert pr["000000"] == 10.0      # 최저값: 1/10
    assert pr["000007"] == 80.0      # 8번째(50): 8/10 → 경계 히트
    assert pr["000009"] == 100.0
    assert pr["999999"] is None
    hits = [trap_checks(r, "KOSDAQ", pr[r["code"]])[0]["hit"] for r in rows]
    assert hits.count(True) == 3     # 50, 60, 70 → 상위 20%(+경계)


# ── 5. get_buy_review 구조 ───────────────────────────────────
_HAS_DATA = (PROCESSED_DIR / "buy_review_KOSPI.csv").exists()


@pytest.mark.skipif(not _HAS_DATA, reason="buy_review_KOSPI.csv 없음")
def test_get_buy_review_no_delta_gate_and_sorted():
    d = get_buy_review("KOSPI")
    assert not d["is_empty"]
    assert len(d["checks_legend"]) == 5
    assert all("traps" in x and "n_traps" in x and "top_grade" in x for x in d["rows"])
    # 매수 후보 게이트(delta>0) 제거 — 외인 지분율 감소 종목도 점검 표에 들어온다
    assert any(x["delta"] is not None and x["delta"] <= 0 for x in d["rows"]), \
        "delta<=0 종목이 하나도 없음 — 매수 게이트가 남아 있는지 확인"
    # 표에는 경고 1개 이상만, 경고 수 내림차순
    assert all(x["n_traps"] >= 1 for x in d["rows"])
    ns = [x["n_traps"] for x in d["rows"]]
    assert ns == sorted(ns, reverse=True)
    # 옛 파라미터는 무시되고 예외 없음
    d2 = get_buy_review("KOSPI", sort="accel", tri=True, f5=True, p="1w")
    assert d2["matched"] == d["matched"]


@pytest.mark.skipif(not _HAS_DATA, reason="buy_review_KOSPI.csv 없음")
def test_get_buy_review_search():
    d = get_buy_review("KOSPI", q="005930")
    assert len(d["matches"]) == 1 and d["matches"][0]["code"] == "005930"
    d = get_buy_review("KOSDAQ", q="삼성")
    assert len(d["matches"]) > 1
    assert {x["market"] for x in d["matches"]} >= {"KOSPI"}   # 양 시장 검색
