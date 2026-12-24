"""
백테스트 결과 뷰어 — data/processed/backtest/*.csv 읽기 전용

파일 머리의 '#' 주석 줄(사전 예상 기록)은 건너뛰고 파싱한다.
의존성: 표준 라이브러리만.
"""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
BT_DIR = ROOT / "data" / "processed" / "backtest"

STRAT_NAME = {
    "a": "a 삼박자+3%p", "b": "b 강도 상위20", "c": "c 교집합",
    "d": "d 매집+미반응", "dp": "d′ 매집+기반응(대조군)",
    "H1": "H1 폭락 레짐", "H2i": "H2 지속형", "H2ii": "H2 스파이크형", "H3": "H3 개인 쏠림(역신호)",
    "E1": "E1 사건 월 개인 쏠림", "E2": "E2 사건 월 외인 쏠림(대조군)",
    "베이스": "베이스 (강도30 ∩ 지속형)",
    "C1_저PBR": "C1 저PBR (충족)", "C1_고PBR": "C1 고PBR (미충족)",
    "C2_고점근처": "C2 고점근처 (충족)", "C2_낙폭": "C2 낙폭 (미충족)",
    "C3_저변동": "C3 저변동 (충족)", "C3_고변동": "C3 고변동 (미충족)",
}
CURVE_COMBO = ("KOSPI", "b", "6")   # 누적 곡선 기본 조합


def _read(name):
    path = BT_DIR / name
    if not path.exists():
        return [], []
    comments, rows = [], []
    with open(path, encoding="utf-8-sig") as f:
        header = None
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("#"):
                comments.append(line.lstrip("# "))
                continue
            if header is None:
                header = next(csv.reader([line]))
                continue
            rows.append(dict(zip(header, next(csv.reader([line])))))
    return comments, rows


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _sweep_grid(name="inst_streak_sweep.csv"):
    """스윕 CSV(name) → 연속일(행) × 보유일(열) 격자. 파일이 없으면 None.

    name: inst_streak_sweep.csv (EW 랜덤 대조군) 또는 inst_streak_sweep_liq.csv (유동성 매칭 랜덤 — 별도 트랙 산출물, 없을 수 있음).
    각 셀: 평균초과%p(전략 평균 − 랜덤 평균), 승률%, N, shade(0~5, |초과| 상대 농도).
    """
    comments, rows = _read(name)
    if not rows:
        return None
    streaks = sorted({int(r["연속일"]) for r in rows})
    holds = sorted({int(r["보유일"]) for r in rows})
    cell = {(int(r["연속일"]), int(r["보유일"])): r for r in rows}
    vals = [v for v in (_num(r["평균초과%p"]) for r in rows) if v is not None]
    max_abs = max((abs(v) for v in vals), default=1.0) or 1.0
    grid = []
    for st in streaks:
        line = []
        for h in holds:
            r = cell.get((st, h))
            ex = _num(r["평균초과%p"]) if r else None
            shade = 0 if ex is None else min(5, max(1, int(round(abs(ex) / max_abs * 5))))
            line.append({**(r or {}), "excess": ex, "shade": shade, "neg": (ex or 0) < 0})
        grid.append({"streak": st, "cells": line})
    return {
        "comments": comments, "streaks": streaks, "holds": holds, "grid": grid,
        "n_cells": len(vals), "n_neg": sum(1 for x in vals if x < 0),
        "min_excess": round(min(vals), 2), "max_excess": round(max(vals), 2),
        "win_min": round(min(_num(r["승률%"]) for r in rows), 1),
        "win_max": round(max(_num(r["승률%"]) for r in rows), 1),
    }


# 2026-12-24 벤치마크 교정 — 생존자 등급 규칙 (시장지수 기준 t)
PRIOR_HEADLINE = {"E1", "H3"}   # 과거 '최강 발견'·'유일한 유의'로 헤드라인에 올랐던 전략
NATURE = {   # 전략 → 성격 한 줄 (등급과 별개의 해석 메모)
    "F2": "모멘텀 추격 금지 — 코스닥 6개월 상승 추격은 지수 대비 큰 손실",
    "d": "수급 급증 직후 코스닥 1개월 반전 — 매집+미반응 종목",
    "베이스": "수급 급증 직후 코스닥 1개월 반전 — 외인 강도 상위30 ∩ 지속형",
    "C3_고변동": "수급 급증 직후 코스닥 1개월 반전 — 고변동군에서 가장 강함",
    "C1_고PBR": "수급 급증 직후 코스닥 1개월 반전 — 고PBR군",
    "C2_낙폭": "수급 급증 직후 코스닥 1개월 반전 — 낙폭군",
    "C2_고점근처": "수급 급증 직후 코스닥 1개월 반전 — 고점근처군",
    "F3": "퀄리티 프록시(ROE≈PBR/PER) 음수 — 진짜 재무 데이터로 미검증",
    "H3": "개인 쏠림 회피 — 데이터 2026-07 정지, 사후검증(OOS) 필요",
    "E1": "사건 월 개인 쏠림 — 랜덤 기준만 유의, 시장 대비 미입증",
    "E2": "사건 월 외인 쏠림(대조군) 양수 — n=35~36, 수급 매수 신호 아님",
    "F1": "저PBR — 수급 아님. 코스닥은 유동성컷 붕괴 기확인(신기루), 코스피는 유동성컷 미적용",
}


def _grade(r):
    """교정 셀 하나의 등급(A강건/B유의/C미입증/신기루/주목)과 성격 문구를 돌려준다.

    A 강건  : 시장 기준 |t|≥3.61(Bonferroni m=108) 음수 — 회피 신호
    B 유의  : 2≤|t|<3.61 음수
    C 미입증: 랜덤 기준만 유의(착시) — 과거 헤드라인(E1·H3)이던 것
    신기루  : F1 코스닥 — 유동성컷 하나에 붕괴한 것이 기확인됨(양수여도 승격 불가)
    주목    : 양수 유의지만 수급 신호가 아니거나 검증 미완(F1 코스피, E2 코스닥)
    """
    nature = NATURE.get(r["전략"], "")
    if r["전략"] == "F1" and r["시장"] == "KOSDAQ":
        return "신기루", nature
    if r["sig_mkt"] and r["vs_mkt"] is not None and r["vs_mkt"] > 0:
        return "주목", nature
    if r["robust_mkt"] and r["vs_mkt"] is not None and r["vs_mkt"] < 0:
        return "A 강건", nature
    if r["sig_mkt"] and r["vs_mkt"] is not None and r["vs_mkt"] < 0:
        return "B 유의", nature
    if r["artifact"]:
        return "C 미입증", nature
    return "—", nature


def _rebench():
    """rebench_cells.csv / rebench_premium.csv(scripts/rebench_vs_market.py 산출) → 화면용 dict. 없으면 None.

    premium  : (시장,보유)별 EW 랜덤 − 시장프록시 프리미엄
    survivors: 시장지수 기준 |t|≥2 셀 (t 오름차순 — 가장 음수인 회피 신호가 먼저)
    artifacts: 랜덤 기준 유의였으나 시장 기준 비유의로 떨어진 '착시' 셀
    counts   : 셀 수·랜덤 유의·시장 유의·착시 수 / bonf: Bonferroni 임계 |t| (m=108)
    """
    cell_comments, cells = _read("rebench_cells.csv")
    prem_comments, premium = _read("rebench_premium.csv")
    if not cells or not premium:
        return None

    def flag(v):
        return v == "True"

    rows = []
    for c in cells:
        rows.append({
            **c,
            "전략명": STRAT_NAME.get(c["전략"], c["전략"]),
            "n": int(c["n"]),
            "vs_rand": _num(c["vs랜덤_평균%p"]), "t_rand": _num(c["vs랜덤_t"]),
            "vs_mkt": _num(c["vs시장_평균%p"]), "t_mkt": _num(c["vs시장_t"]),
            "sig_rand": flag(c["유의_랜덤"]), "sig_mkt": flag(c["유의_시장"]),
            "robust_mkt": flag(c["강건_시장"]), "artifact": flag(c["착시"]),
        })
    for r in rows:
        r["grade"], r["nature"] = _grade(r)
    survivors = sorted((r for r in rows if r["sig_mkt"]), key=lambda r: r["t_mkt"])
    artifacts = sorted((r for r in rows if r["artifact"]), key=lambda r: r["t_rand"])
    # 생존자 표 = 시장 기준 유의 셀 + 과거 헤드라인이었다가 미입증(C)으로 강등된 셀(E1·H3 착시)
    demoted = sorted((r for r in artifacts if r["전략"] in PRIOR_HEADLINE), key=lambda r: r["t_rand"])
    graded = survivors + demoted
    prem = [{**p, "excess": _num(p["랜덤-시장_평균%p"]), "t": _num(p["t"]),
             "pos_ratio": _num(p["양수비율"])} for p in premium]
    return {
        "comments": cell_comments + prem_comments,
        "premium": prem,
        "survivors": survivors,
        "graded": graded,
        "artifacts": artifacts,
        "counts": {
            "cells": len(rows),
            "sig_rand": sum(1 for r in rows if r["sig_rand"]),
            "sig_mkt": len(survivors),
            "artifact": len(artifacts),
            "robust_mkt": sum(1 for r in rows if r["robust_mkt"]),
        },
        "bonf": 3.61,
    }


def get_backtest_view() -> dict:
    _, summary = _read("backtest_summary.csv")
    _, robust = _read("backtest_robustness.csv")
    hyp_comments, hyp_summary = _read("backtest_hyp_summary.csv")
    _, hyp_robust = _read("backtest_hyp_robustness.csv")
    ev_comments, ev_summary = _read("backtest_event_summary.csv")
    _, ev_robust = _read("backtest_event_robustness.csv")
    cond_comments, cond_summary = _read("backtest_cond_summary.csv")
    _, cond_robust = _read("backtest_cond_robustness.csv")
    _, monthly = _read("backtest_monthly.csv")

    robust_map = {(r["시장"], r["전략"], r["보유개월"]): r
                  for r in robust + hyp_robust + ev_robust + cond_robust}

    def enrich(rows):
        out = []
        for r in rows:
            key = (r["시장"], r["전략"], r["보유개월"])
            rb = robust_map.get(key, {})
            out.append({
                **r,
                "전략명": STRAT_NAME.get(r["전략"], r["전략"]),
                "상위3제거": rb.get("초과랜덤_상위3제거%p"),
                "전구간_생존": rb.get("전구간_생존") == "True",
            })
        return out

    # 누적 곡선 (기본 조합) — 중첩 진입 단순 복리임을 화면에 명시
    mkt, strat, hold = CURVE_COMBO
    pts = [r for r in monthly
           if r["시장"] == mkt and r["전략"] == strat and r["보유"] == hold
           and _num(r["수익률"]) is not None and _num(r["랜덤평균"]) is not None]
    pts.sort(key=lambda r: r["진입월"])
    curve = {"labels": [], "strategy": [], "market": [], "random": []}
    cs = cm = cr = 1.0
    for r in pts:
        cs *= 1 + _num(r["수익률"])
        cm *= 1 + (_num(r["시장프록시"]) or 0)
        cr *= 1 + (_num(r["랜덤평균"]) or 0)
        curve["labels"].append(r["진입월"])
        curve["strategy"].append(round(cs, 3))
        curve["market"].append(round(cm, 3))
        curve["random"].append(round(cr, 3))

    return {
        "summary": enrich(summary),
        "hyp_summary": enrich(hyp_summary),
        "hyp_comments": hyp_comments,
        "ev_summary": enrich(ev_summary),
        "ev_comments": ev_comments,
        "cond_summary": enrich(cond_summary),
        "cond_comments": cond_comments,
        "curve": curve,
        "curve_label": f"{mkt} · {STRAT_NAME[strat]} · {hold}개월 보유",
        "sweep": _sweep_grid("inst_streak_sweep.csv"),
        "sweep_liq": _sweep_grid("inst_streak_sweep_liq.csv"),   # 유동성 매칭 랜덤 — 아직 없으면 None
        "rebench": _rebench(),
        "is_empty": not summary,
    }
