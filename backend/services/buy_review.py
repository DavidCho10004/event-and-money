"""
매수 전 함정 점검 (수급) — 사용자가 사려는 종목을 입력하면 함정 5가지를 점검

배경: 10년 백테스트(/backtest)에서 외인 변화폭·삼박자·강도·가속 등 '매수 신호'는
      전부 기각됐고, 공정 벤치마크 기준으로 살아남은 신호는 모두 **회피형**이다.
      그래서 이 모듈은 매수 후보를 순위 매기지 않는다. 종목을 받아 함정 여부만 알려준다.

데이터: data/processed/buy_review_{MARKET}.csv + buy_review_meta.json
       (수급/pipeline/analyze.py 산출물, 주간 갱신)

함정 5종 (공정 벤치마크 교정 후 등급):
  ① 코스닥 6개월 상승 추격 (F2)        — 6개월 주가등락 시장 내 상위 20%      KOSDAQ A / KOSPI C
  ② 직전 1개월 외인 수급 급증 후 반전   — 1개월 외인 강도순위 ≤ 30             KOSDAQ A / KOSPI C
  ③ 개인 쏠림 (H3)                      — 개인몰림 플래그 3m 또는 1m           KOSPI B / KOSDAQ C
  ④ 낙폭 구간 (C2)                      — 6개월 주가등락 ≤ −20%                C
  ⑤ 시초가 갭 추격 (A)                  — 1주 외인 변화폭 순위 ≤ 30             C

의존성: 표준 라이브러리만.
"""
import csv
import json
import re
from bisect import bisect_right
from datetime import date, timedelta
from pathlib import Path

# 데이터가 이 일수를 넘겨 오래되면 화면에 경고 배너 표시
STALE_WARN_DAYS = 14


def staleness(as_of: str | None):
    """as_of('YYYY-MM-DD') 기준 경과일과 경고 여부. 파싱 실패 시 (None, False)."""
    if not as_of:
        return None, False
    try:
        days = (date.today() - date.fromisoformat(str(as_of)[:10])).days
    except (ValueError, TypeError):
        return None, False
    return days, days > STALE_WARN_DAYS


ROOT = Path(__file__).resolve().parent.parent.parent
PROCESSED_DIR = ROOT / "data" / "processed"

MARKET_NAME = {"KOSPI": "코스피", "KOSDAQ": "코스닥"}
PERIOD_NAME = {"6m": "6개월", "3m": "3개월", "1m": "1개월", "1w": "1주일"}
DEFAULT_PERIOD = "3m"       # 상세 화면 상단 수치(변화폭·순매수)의 기준 기간
LIST_LIMIT = 100            # 하단 '경고 플래그 켜진 종목' 표 상한
MIN_NETBUY_EOK = 100        # minamt 필터: 외인 순매수 절대값 하한 (억원, DEFAULT_PERIOD 기준)

# ── 함정 판정 기준값 ────────────────────────────────────────────────
TOP_PCT_CUT = 80.0          # ① 6개월 주가등락 백분위(0~100) ≥ 80 → 시장 내 상위 20%
STRENGTH_RANK_CUT = 30      # ② 1개월 외인 강도순위 ≤ 30
DRAWDOWN_CUT = -20.0        # ④ 6개월 주가등락 ≤ −20%
RANK_1W_CUT = 30            # ⑤ 1주 외인 변화폭 순위 ≤ 30

GRADE_ORDER = {"A": 0, "B": 1, "C": 2}   # 정렬용: A가 가장 강한 근거

# 우선주 종목명 패턴: ...우 / ...우B / ...우C / ...N우B (한화3우B 등)
_PREF_RE = re.compile(r"(우|[0-9]우[BC]?|우[BC])$")


def _is_preferred(name: str, code: str = "") -> bool:
    """우선주 판정.

    종목명 패턴만 쓰면 '미래에셋대우'처럼 보통주인데 '우'로 끝나는 종목이
    오탐된다. 한국 우선주 종목코드는 끝자리가 0이 아님(보통주는 대개 0으로 끝남,
    우선주는 5/7/9 등)을 함께 요구해 오탐을 제거한다.
    """
    if not _PREF_RE.search(name or ""):
        return False
    # 종목코드 끝자리가 0이면 보통주로 간주 (미래에셋대우 006800 → 보통주)
    if code and str(code)[-1] == "0":
        return False
    return True


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _int(v):
    n = _num(v)
    return int(n) if n is not None else None


def _flag(v):
    return str(v).strip().lower() == "true"


def naver_chart_url(code: str) -> str:
    """네이버 금융 종목 페이지 링크 (상세의 '네이버 차트 ↗' 버튼용)."""
    return f"https://finance.naver.com/item/main.naver?code={code}"


def _load(market: str, p: str = DEFAULT_PERIOD):
    """시장 CSV 한 개를 행 dict 리스트로 적재.

    p 기준 필드(delta, netbuy_* 등)는 상세 화면 상단 수치용.
    함정 점검용 5개 필드(price_chg_6m, strength_rank_1m, rank_1w,
    indiv_crowd_3m, indiv_crowd_1m)는 p와 무관하게 항상 적재한다.
    """
    path = PROCESSED_DIR / f"buy_review_{market}.csv"
    if not path.exists():
        return None
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            code = str(r["코드"]).zfill(6)
            rows.append({
                "code": code,
                "naver_url": naver_chart_url(code),
                "name": r["회사명"],
                "market": market,
                "market_name": MARKET_NAME[market],
                # ── p 기준 (상세 상단 수치) ──
                "frgn_base": _num(r.get(f"지분율기준_{p}")),
                "frgn_now": _num(r.get("외인지분율_최근")),
                "delta": _num(r.get(f"변화폭_{p}")),
                "rank": _int(r.get(f"순위_{p}")),
                "netbuy_frgn": _num(r.get(f"순매수억_외국인_{p}")),
                "netbuy_inst": _num(r.get(f"순매수억_기관_{p}")),
                "netbuy_indiv": _num(r.get(f"순매수억_개인_{p}")),
                "pbr": _num(r.get("PBR_최근")),
                "price_chg": _num(r.get(f"주가등락pct_{p}")),
                "shares_chg": _num(r.get(f"주식수변동pct_{p}")),
                "offmkt": _num(r.get(f"장외변동pct_{p}")),
                "flag_shares": _flag(r.get(f"플래그_주식수변동_{p}")),
                "flag_offmkt": _flag(r.get(f"플래그_장외변동_{p}")),
                "cowalk": (r.get("수급동행") or "").strip(),
                "cowalk_r": _num(r.get("수급동행r")),
                # ── 함정 점검용 (항상 적재) ──
                "price_chg_6m": _num(r.get("주가등락pct_6m")),
                "strength_rank_1m": _int(r.get("강도순위_1m")),
                "rank_1w": _int(r.get("순위_1w")),
                "indiv_crowd_3m": _flag(r.get("플래그_개인몰림_3m")),
                "indiv_crowd_1m": _flag(r.get("플래그_개인몰림_1m")),
                "indiv_crowd_rank_3m": _int(r.get("개인강도순위_3m")),
                "indiv_crowd_rank_1m": _int(r.get("개인강도순위_1m")),
            })
    return rows


def pct_ranks_6m(rows: list[dict]) -> dict[str, float | None]:
    """같은 시장 행 전체의 price_chg_6m 백분위(0~100)를 코드별로 계산.

    백분위 = (값이 자기 이하인 행 수 / 유효 행 수) × 100.
    값이 없는 행은 None (→ ① 판정 불가).
    """
    vals = sorted(x["price_chg_6m"] for x in rows if x["price_chg_6m"] is not None)
    n = len(vals)
    out = {}
    for x in rows:
        v = x["price_chg_6m"]
        if v is None or n == 0:
            out[x["code"]] = None
        else:
            out[x["code"]] = round(100.0 * bisect_right(vals, v) / n, 2)
    return out


# ── 함정 5종 정의 (등급·근거 문구는 공정 벤치마크 교정 결과 그대로) ─────────
TRAP_DEFS = [
    {
        "num": "①", "key": "f2_kosdaq_chase", "name": "코스닥 6개월 상승 추격 (F2)",
        "rule": "6개월 주가등락이 시장 내 상위 20%",
        "grade": {"KOSDAQ": "A", "KOSPI": "C"},
        "basis": {
            "KOSDAQ": "10년 월별, 6개월 보유 시 시장지수 대비 −11.2%p (t=−6.4)",
            "KOSPI": "코스피는 방향성 수준 — 시장 대비 |t|<1.5 (유의하지 않음)",
        },
        "advice": "6개월 급등 코스닥주는 추격 매수를 피하고, 사려면 되돌림을 기다린다",
    },
    {
        "num": "②", "key": "frgn_spike_1m", "name": "직전 1개월 외인 수급 급증 후 반전",
        "rule": f"1개월 외인 강도순위 ≤ {STRENGTH_RANK_CUT}",
        "grade": {"KOSDAQ": "A", "KOSPI": "C"},
        "basis": {
            "KOSDAQ": "외인 강도 상위 30 코스닥 종목은 다음 1개월 시장 대비 −2.4%p (t=−3.6); 매집 미반응군 −2.8 (t=−3.6)",
            "KOSPI": "코스피는 유의하지 않음",
        },
        "advice": "'외인이 많이 샀다'는 이유만으로 사지 않는다 — 다음 달 되돌림 확률이 높다",
    },
    {
        "num": "③", "key": "indiv_crowd_h3", "name": "개인 쏠림 (H3)",
        "rule": "개인 몰림 플래그 3개월 또는 1개월 참",
        "grade": {"KOSPI": "B", "KOSDAQ": "C"},
        "basis": {
            "KOSPI": "코스피 3개월 시장 대비 −3.8%p (t=−2.8); 사후검증 필요",
            "KOSDAQ": "코스닥은 시장 대비 유의하지 않음",
        },
        "advice": "개인 순매수가 몰린 종목은 수개월 저성과 경향 — 군중과 같은 방향 진입을 재고한다",
    },
    {
        "num": "④", "key": "drawdown_c2", "name": "낙폭 구간 (C2)",
        "rule": f"6개월 주가등락 ≤ {DRAWDOWN_CUT:+.0f}%",
        "grade": {"KOSPI": "C", "KOSDAQ": "C"},
        "basis": {
            "KOSPI": "수급이 좋아도 52주 고점 대비 −20% 초과 낙폭군은 강건성 전 항목 음수(참고 지침, 표본 희박)",
            "KOSDAQ": "수급이 좋아도 52주 고점 대비 −20% 초과 낙폭군은 강건성 전 항목 음수(참고 지침, 표본 희박)",
        },
        "advice": "'싸졌다'를 매수 근거로 삼지 않는다 — 수급이 좋아 보여도 낙폭군은 열위였다",
    },
    {
        "num": "⑤", "key": "gap_chase_a", "name": "시초가 갭 추격 (A)",
        "rule": f"최근 1주 외인 변화폭 순위 ≤ {RANK_1W_CUT}",
        "grade": {"KOSPI": "C", "KOSDAQ": "C"},
        "basis": {
            "KOSPI": "외인 순매수 상위 공개 후 다음날 시가 진입은 시가→종가 유의 음수(t=−2.7~−3.1, 13개월) — 다음날 시가 추격 금지",
            "KOSDAQ": "외인 순매수 상위 공개 후 다음날 시가 진입은 시가→종가 유의 음수(t=−2.7~−3.1, 13개월) — 다음날 시가 추격 금지",
        },
        "advice": "수급 상위 공개 다음날 시가 진입 금지 — 사더라도 장중 되돌림 이후로 미룬다",
    },
]


def checks_legend() -> list[dict]:
    """범례용 5종 설명 (템플릿·API 공용)."""
    return [{k: d[k] for k in ("num", "key", "name", "rule", "grade", "basis", "advice")}
            for d in TRAP_DEFS]


def trap_checks(row: dict, market: str, pct_rank_6m: float | None) -> list[dict]:
    """한 종목에 대해 함정 5종을 판정.

    Args:
        row: _load()가 만든 행 dict (price_chg_6m, strength_rank_1m, rank_1w,
             indiv_crowd_3m, indiv_crowd_1m 사용). 결측(None)은 비히트로 처리.
        market: 'KOSPI' | 'KOSDAQ' (등급·근거 문구 선택)
        pct_rank_6m: 같은 시장 내 price_chg_6m 백분위(0~100). None이면 ① 판정 불가.

    Returns:
        5개 dict [{key, num, name, hit, grade, evidence, basis, advice}]
    """
    market = market if market in MARKET_NAME else "KOSPI"
    mname = MARKET_NAME[market]
    pc6 = row.get("price_chg_6m")
    sr1m = row.get("strength_rank_1m")
    r1w = row.get("rank_1w")
    ic3 = bool(row.get("indiv_crowd_3m"))
    ic1 = bool(row.get("indiv_crowd_1m"))

    # ① 6개월 상승 추격: 시장 내 백분위 ≥ 80
    hit1 = pct_rank_6m is not None and pct_rank_6m >= TOP_PCT_CUT
    if pc6 is None or pct_rank_6m is None:
        ev1 = "6개월 주가등락 데이터 없음"
    else:
        ev1 = f"6개월 주가 {pc6:+.1f}% ({mname} 내 상위 {max(100 - pct_rank_6m, 0):.0f}%)"

    # ② 1개월 외인 강도순위 ≤ 30
    hit2 = sr1m is not None and sr1m <= STRENGTH_RANK_CUT
    ev2 = f"1개월 외인 강도 {sr1m}위" if sr1m is not None else "1개월 외인 강도순위 없음"

    # ③ 개인 몰림 플래그
    hit3 = ic3 or ic1
    parts = []
    if ic3:
        rk = row.get("indiv_crowd_rank_3m")
        parts.append(f"3개월 개인몰림{f' {rk}위' if rk is not None else ''}")
    if ic1:
        rk = row.get("indiv_crowd_rank_1m")
        parts.append(f"1개월 개인몰림{f' {rk}위' if rk is not None else ''}")
    ev3 = " · ".join(parts) if parts else "개인 몰림 플래그 없음 (3m·1m)"

    # ④ 6개월 낙폭 ≤ −20%
    hit4 = pc6 is not None and pc6 <= DRAWDOWN_CUT
    ev4 = f"6개월 주가 {pc6:+.1f}%" if pc6 is not None else "6개월 주가등락 데이터 없음"

    # ⑤ 1주 외인 변화폭 순위 ≤ 30
    hit5 = r1w is not None and r1w <= RANK_1W_CUT
    ev5 = f"1주 외인 변화폭 {r1w}위" if r1w is not None else "1주 외인 변화폭 순위 없음"

    hits = [hit1, hit2, hit3, hit4, hit5]
    evs = [ev1, ev2, ev3, ev4, ev5]
    out = []
    for d, hit, ev in zip(TRAP_DEFS, hits, evs):
        out.append({
            "key": d["key"], "num": d["num"], "name": d["name"],
            "hit": bool(hit), "grade": d["grade"][market],
            "evidence": ev, "basis": d["basis"][market], "advice": d["advice"],
        })
    return out


def _top_grade(traps: list[dict]) -> str | None:
    """hit 된 항목 중 최상위 등급 (A > B > C). hit 없으면 None."""
    grades = [t["grade"] for t in traps if t["hit"]]
    return min(grades, key=lambda g: GRADE_ORDER[g]) if grades else None


def _attach_traps(rows: list[dict], market: str) -> None:
    """같은 시장 행 전체에 traps / n_traps / top_grade 를 부여 (in-place)."""
    pr = pct_ranks_6m(rows)
    for x in rows:
        x["pct_rank_6m"] = pr.get(x["code"])
        x["traps"] = trap_checks(x, market, x["pct_rank_6m"])
        x["n_traps"] = sum(1 for t in x["traps"] if t["hit"])
        x["top_grade"] = _top_grade(x["traps"])


def _sort_key(x: dict):
    """기본 정렬: 경고 수 내림차순 → 등급 A>B>C → 종목명."""
    return (-x["n_traps"], GRADE_ORDER.get(x["top_grade"], 9), x["name"])


def _search(q: str, rows_by_market: dict[str, list[dict]]) -> list[dict]:
    """검색어로 양 시장 탐색. 숫자면 코드 앞자리 일치, 아니면 회사명 부분일치."""
    q = (q or "").strip()
    if not q:
        return []
    out = []
    for m in MARKET_NAME:
        for x in rows_by_market.get(m) or []:
            if q.isdigit():
                ok = x["code"].startswith(q.zfill(6) if len(q) >= 6 else q)
            else:
                ok = q.lower() in x["name"].lower()
            if ok:
                out.append(x)
    out.sort(key=_sort_key)
    return out


def get_buy_review(market: str = "KOSPI", q: str | None = None,
                   nopref: bool = False, minamt: bool = False, **ignored) -> dict:
    """함정 점검 화면 데이터.

    - 매수 후보 게이트(delta>0)·정렬(delta/amount/accel/strength)·
      필터(f3/f5/tri/inst/indiv/pbr)는 제거됐다. 옛 쿼리가 들어와도 **ignored 로 무시.
    - rows: 경고 플래그가 1개 이상 켜진 종목 (참고 표, 최대 LIST_LIMIT)
    - q 가 있으면 matches(양 시장 검색 결과)를 함께 반환
    """
    market = market if market in MARKET_NAME else "KOSPI"
    p = DEFAULT_PERIOD

    meta_path = PROCESSED_DIR / "buy_review_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    mmeta = meta.get(market, {})
    as_of = mmeta.get("기준일")
    stale_days, is_stale = staleness(as_of)

    base = {"market": market, "market_name": MARKET_NAME[market],
            "p": p, "p_name": PERIOD_NAME[p],
            "filters": {"nopref": nopref, "minamt": minamt},
            "min_netbuy": MIN_NETBUY_EOK,
            "q": (q or "").strip(), "matches": [],
            "checks_legend": checks_legend(),
            "as_of": as_of, "stale_days": stale_days,
            "is_stale": is_stale, "stale_warn_days": STALE_WARN_DAYS}

    rows_by_market = {}
    for m in MARKET_NAME:
        rs = _load(m, p)
        if rs is not None:
            _attach_traps(rs, m)
        rows_by_market[m] = rs

    rows = rows_by_market[market]
    if rows is None:
        return {**base, "total": 0, "matched": 0, "shown": 0,
                "rows": [], "is_empty": True}

    if base["q"]:
        base["matches"] = _search(base["q"], rows_by_market)

    total = len(rows)
    if nopref:   # 우선주 제외 (종목명 패턴 + 종목코드 끝자리)
        rows = [x for x in rows if not _is_preferred(x["name"], x["code"])]
    if minamt:   # 외인 순매수 절대값 하한 (DEFAULT_PERIOD 기준)
        rows = [x for x in rows if x["netbuy_frgn"] is not None
                and abs(x["netbuy_frgn"]) >= MIN_NETBUY_EOK]

    flagged = [x for x in rows if x["n_traps"] > 0]
    flagged.sort(key=_sort_key)
    shown = flagged[:LIST_LIMIT]

    return {**base, "total": total, "matched": len(flagged),
            "shown": len(shown), "rows": shown, "is_empty": False}


def one_year_before(latest: str) -> str:
    """차트용 '최근 1년' 시작일 — 최신 거래일의 365일 전 (YYYY-MM-DD)."""
    return (date.fromisoformat(latest) - timedelta(days=365)).isoformat()


def get_stock_detail(code: str, p: str = DEFAULT_PERIOD) -> dict:
    """종목 상세 — 함정 점검 결과 + 스크리너 행 + detail 샤드 1개 로드.

    detail 샤드: data/processed/detail/detail_{코드 앞2자리}.csv
    """
    code = str(code).zfill(6)
    p = p if p in PERIOD_NAME else DEFAULT_PERIOD

    # 스크리너 행에서 상단 정보 (양 시장에서 탐색) — 함정 판정은 해당 시장 기준
    head, market = None, None
    for m in MARKET_NAME:
        rows = _load(m, p) or []
        found = next((x for x in rows if x["code"] == code), None)
        if found:
            _attach_traps(rows, m)
            head, market = found, m
            break

    # detail 샤드 1개만 읽기
    series = []
    shard = PROCESSED_DIR / "detail" / f"detail_{code[:2]}.csv"
    if shard.exists():
        with open(shard, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if str(r["코드"]).zfill(6) != code:
                    continue
                series.append({
                    "date": r["날짜"],
                    "close": _num(r["종가"]),
                    "frgn_rate": _num(r["외인지분율"]),
                    "frgn": _num(r["외인_억"]),
                    "inst": _num(r["기관_억"]),
                    "indiv": _num(r["개인_억"]),
                })

    # 주 단위 순매수 합산 (ISO 주 — 라벨은 그 주의 마지막 거래일)
    bucket = {}
    for row in series:
        y, w, _ = date.fromisoformat(row["date"]).isocalendar()
        b = bucket.setdefault((y, w), {"label": row["date"], "frgn": 0.0, "inst": 0.0, "indiv": 0.0})
        b["label"] = row["date"]  # 정렬된 시계열이므로 마지막 날짜가 주말 거래일
        for k in ("frgn", "inst", "indiv"):
            v = row[k]
            if v is not None:
                b[k] = round(b[k] + v, 1)
    weekly = [bucket[k] for k in sorted(bucket)]

    # 화면은 최근 1년만 (주간 합산 뒤에 잘라야 첫 주가 반쪽이 되지 않는다)
    if series:
        start = one_year_before(series[-1]["date"])
        series = [r for r in series if r["date"] >= start]
        weekly = [w for w in weekly if w["label"] >= start]

    meta_path = PROCESSED_DIR / "buy_review_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    as_of = meta.get(market or "KOSPI", {}).get("기준일")
    stale_days, is_stale = staleness(as_of)

    return {
        "code": code,
        "found": head is not None,
        "weekly": weekly,
        "market": market,
        "market_name": MARKET_NAME.get(market, ""),
        "p": p,
        "p_name": PERIOD_NAME[p],
        "head": head,
        "traps": head["traps"] if head else [],
        "n_traps": head["n_traps"] if head else 0,
        "top_grade": head["top_grade"] if head else None,
        "naver_url": naver_chart_url(code),
        "as_of": as_of, "stale_days": stale_days, "is_stale": is_stale,
        "stale_warn_days": STALE_WARN_DAYS,
        "series_count": len(series),
        "series_from": series[0]["date"] if series else None,
        "series_to": series[-1]["date"] if series else None,
        "series": series,
    }
