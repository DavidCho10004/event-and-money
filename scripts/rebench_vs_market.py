"""
수급 백테스트 벤치마크 교정 — 전 셀을 '시장지수(시장프록시)' 기준으로 재집계

왜 필요한가
-----------
기존 백테스트의 랜덤 벤치마크는 "같은 시점·같은 개수의 전 종목 균등가중(EW) 추출"이다.
코스닥은 초소형주 비중이 커서 EW 랜덤이 시총가중 시장프록시보다 체계적으로 높다(소형주 프리미엄).
따라서 "랜덤 대비 음수"인 코스닥 셀 중 일부는 전략이 해로운 게 아니라 벤치마크가 높은 탓일 수 있다.
이 스크립트는 월별 원장 5종을 읽어 (수익률 − 랜덤평균)과 (수익률 − 시장프록시)를 셀별로 나란히 집계한다.

실행법
------
    python3 scripts/rebench_vs_market.py

입력 (data/processed/backtest/)
    backtest_monthly.csv, backtest_hyp_monthly.csv, backtest_event_monthly.csv,
    backtest_cond_monthly.csv, backtest_factor_monthly.csv
    ('#'로 시작하는 주석 줄은 건너뜀. 필요한 열: 시장, 전략, 보유, 진입월, 수익률, 시장프록시, 랜덤평균)

출력 (data/processed/backtest/)
    rebench_cells.csv    — 셀(원장, 시장, 전략, 보유; n>=10)별 vs랜덤 / vs시장 평균%p·t·판정
    rebench_premium.csv  — (시장, 보유)별 EW 랜덤 − 시장프록시 프리미엄 (진입월 중복 제거)

판정 기준
    유의: |t| >= 2.0 (양측 약 5%)
    강건: |t| >= 3.61 (Bonferroni, m=108 셀, 양측 0.05 → 셀당 0.05/108 ≈ 4.6e-4)
    착시: 랜덤 기준 유의이지만 시장 기준 비유의
    t = 평균 / (표본표준편차 / sqrt(n)), 월별 관측을 독립으로 간주(중첩 보유 기간이라 실제 자유도는 더 작음)

의존성: 표준 라이브러리만.
"""
import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BT_DIR = ROOT / "data" / "processed" / "backtest"

# 원장 파일 약칭 → 파일명
LEDGERS = {
    "base": "backtest_monthly.csv",         # 전략 a~d′
    "hyp": "backtest_hyp_monthly.csv",      # H1~H3
    "event": "backtest_event_monthly.csv",  # E1/E2 (사건ID 열 추가)
    "cond": "backtest_cond_monthly.csv",    # 베이스·C1~C3
    "factor": "backtest_factor_monthly.csv",  # F1~F3
}
MIN_N = 10          # 셀 최소 관측 수
SIG_T = 2.0         # 유의 임계
M_CELLS = 108       # Bonferroni 가족 크기(사전 고정: n>=10 셀 수)
BONF_T = 3.61  # 양측 0.05/108 Bonferroni 임계 — t분포(df≈110) 분위수. 정규 근사는 3.50이나 보수적으로 t분포 값 사용 (셀별 df 적용해도 강건 집합 동일)
DATE = "2026-12-24"

OUT_CELLS = BT_DIR / "rebench_cells.csv"
OUT_PREMIUM = BT_DIR / "rebench_premium.csv"


def read_ledger(path):
    """'#' 주석 줄을 건너뛰고 CSV를 dict 리스트로 읽는다 (BOM 허용)."""
    rows, header = [], None
    with open(path, encoding="utf-8-sig") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            if header is None:
                header = next(csv.reader([line]))
                continue
            rows.append(dict(zip(header, next(csv.reader([line])))))
    return rows


def fnum(v):
    """문자열 → float, 실패 시 None."""
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def mean_t(xs):
    """평균과 1표본 t (표본표준편차 기준). n<2 또는 분산 0이면 t=None."""
    n = len(xs)
    if n == 0:
        return None, None
    m = sum(xs) / n
    if n < 2:
        return m, None
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    sd = math.sqrt(var)
    return m, (m / (sd / math.sqrt(n)) if sd > 0 else None)


def load_all():
    """원장 5종을 합쳐 [(약칭, row), ...]로 반환. 없는 파일은 건너뛰고 이름을 돌려준다."""
    out, missing = [], []
    for tag, name in LEDGERS.items():
        p = BT_DIR / name
        if not p.exists():
            missing.append(name)
            continue
        for r in read_ledger(p):
            out.append((tag, r))
    return out, missing


def build_cells(rows):
    """셀(원장, 시장, 전략, 보유)별 vs랜덤·vs시장 집계. n>=MIN_N만 반환."""
    groups = {}
    for tag, r in rows:
        ret, mkt, rnd = fnum(r.get("수익률")), fnum(r.get("시장프록시")), fnum(r.get("랜덤평균"))
        if ret is None or mkt is None or rnd is None:
            continue
        key = (tag, r["시장"], r["전략"], r["보유"])
        g = groups.setdefault(key, {"vs_rand": [], "vs_mkt": []})
        g["vs_rand"].append(ret - rnd)
        g["vs_mkt"].append(ret - mkt)

    cells = []
    for (tag, market, strat, hold), g in groups.items():
        n = len(g["vs_rand"])
        if n < MIN_N:
            continue
        mr, tr = mean_t(g["vs_rand"])
        mm, tm = mean_t(g["vs_mkt"])
        sig_r = tr is not None and abs(tr) >= SIG_T
        sig_m = tm is not None and abs(tm) >= SIG_T
        robust_m = tm is not None and abs(tm) >= BONF_T
        cells.append({
            "원장": tag, "시장": market, "전략": strat, "보유": hold, "n": n,
            "vs랜덤_평균%p": round(mr * 100, 2), "vs랜덤_t": round(tr, 2) if tr is not None else "",
            "vs시장_평균%p": round(mm * 100, 2), "vs시장_t": round(tm, 2) if tm is not None else "",
            "유의_랜덤": sig_r, "유의_시장": sig_m, "강건_시장": robust_m,
            "착시": sig_r and not sig_m,
            "방향_시장": "양수" if mm > 0 else ("음수" if mm < 0 else "0"),
        })
    cells.sort(key=lambda c: (c["원장"], c["시장"], c["전략"], int(c["보유"])))
    return cells


def build_premium(rows):
    """(시장, 보유)별 EW 랜덤 − 시장프록시 프리미엄.

    같은 (시장, 보유, 진입월)에 전략별 행이 여럿(랜덤 개수가 달라 랜덤평균이 조금씩 다름)이므로
    진입월 키 안에서 먼저 평균해 '월당 1관측'으로 만든 뒤 평균·t를 낸다 (중복 제거).
    """
    by_key = {}
    for _, r in rows:
        mkt, rnd = fnum(r.get("시장프록시")), fnum(r.get("랜덤평균"))
        if mkt is None or rnd is None:
            continue
        by_key.setdefault((r["시장"], r["보유"], r["진입월"]), []).append(rnd - mkt)

    agg = {}
    for (market, hold, month), vs in by_key.items():
        agg.setdefault((market, hold), []).append(sum(vs) / len(vs))

    out = []
    for (market, hold), vals in agg.items():
        m, t = mean_t(vals)
        out.append({
            "시장": market, "보유": hold, "n_월": len(vals),
            "랜덤-시장_평균%p": round(m * 100, 2), "t": round(t, 2) if t is not None else "",
            "양수비율": round(sum(1 for v in vals if v > 0) / len(vals), 3),
        })
    out.sort(key=lambda r: (r["시장"] != "KOSPI", int(r["보유"])))
    return out


def write_csv(path, rows, comment):
    """첫 줄 '# ' 주석 + 헤더 + 행. (화면 리더 _read()가 '#' 줄을 건너뛴다.)"""
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("# " + comment + "\n")
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def main():
    rows, missing = load_all()
    if missing:
        print("경고: 없는 원장 파일 →", ", ".join(missing))
    if not rows:
        print("원장이 없어 중단합니다.")
        return

    cells = build_cells(rows)
    premium = build_premium(rows)

    comment_cells = (
        f"벤치마크 교정 {DATE}. 셀=(원장,시장,전략,보유) n>={MIN_N}. "
        f"vs랜덤=수익률-랜덤평균, vs시장=수익률-시장프록시 (평균 %p, 1표본 t, 월 관측 독립 가정). "
        f"유의 |t|>={SIG_T}, 강건 |t|>={BONF_T} (Bonferroni m={M_CELLS}, 양측 0.05), "
        f"착시=유의_랜덤 and not 유의_시장. 원장 5종 pooled."
    )
    comment_prem = (
        f"벤치마크 교정 {DATE}. (시장,보유)별 EW 랜덤평균-시장프록시 프리미엄. "
        f"(시장,보유,진입월) 키로 중복 제거(키 내 평균 → 월당 1관측) 후 평균 %p·1표본 t·양수비율. 원장 5종 pooled."
    )
    write_csv(OUT_CELLS, cells, comment_cells)
    write_csv(OUT_PREMIUM, premium, comment_prem)

    n_sig_r = sum(1 for c in cells if c["유의_랜덤"])
    n_sig_m = sum(1 for c in cells if c["유의_시장"])
    n_art = sum(1 for c in cells if c["착시"])
    robust = [c for c in cells if c["강건_시장"]]

    print(f"[셀] 총 {len(cells)}개 (n>={MIN_N}) · 랜덤 기준 유의 {n_sig_r} · 시장 기준 유의 {n_sig_m} · 착시 {n_art}")
    print(f"[프리미엄] EW 랜덤 − 시장프록시 (%p, t, 양수비율)")
    for p in premium:
        print(f"  {p['시장']:6s} {p['보유']}m  {p['랜덤-시장_평균%p']:+6.2f}  t={p['t']:>5}  n={p['n_월']}  양수 {p['양수비율']:.1%}")
    print(f"[강건 (시장 기준 |t|>={BONF_T})]")
    for c in sorted(robust, key=lambda c: c["vs시장_t"]):
        print(f"  {c['원장']:6s} {c['시장']:6s} {c['전략']:10s} {c['보유']}m  {c['vs시장_평균%p']:+6.2f}%p  t={c['vs시장_t']:+.2f}  n={c['n']}")
    print(f"[유의 (시장 기준 2<=|t|<{BONF_T})]")
    for c in sorted((c for c in cells if c["유의_시장"] and not c["강건_시장"]), key=lambda c: c["vs시장_t"]):
        print(f"  {c['원장']:6s} {c['시장']:6s} {c['전략']:10s} {c['보유']}m  {c['vs시장_평균%p']:+6.2f}%p  t={c['vs시장_t']:+.2f}  n={c['n']}")
    print(f"[착시 (랜덤 유의 → 시장 비유의)]")
    for c in sorted((c for c in cells if c["착시"]), key=lambda c: c["vs랜덤_t"]):
        print(f"  {c['원장']:6s} {c['시장']:6s} {c['전략']:10s} {c['보유']}m  랜덤 {c['vs랜덤_평균%p']:+6.2f}(t {c['vs랜덤_t']:+.2f}) → 시장 {c['vs시장_평균%p']:+6.2f}(t {c['vs시장_t']:+.2f})  n={c['n']}")
    print(f"→ {OUT_CELLS.relative_to(ROOT)} / {OUT_PREMIUM.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
