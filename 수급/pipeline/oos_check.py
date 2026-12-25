# -*- coding: utf-8 -*-
"""
사후검증(OOS) — 2026-07-16까지의 데이터로 정한 회피 규칙이 그 뒤에도 맞았는가.

규칙·상수는 기존 엔진 그대로 재사용한다 (튜닝 금지, 새 전략 탐색 아님).
  [1] 월별: 가설 대장의 '교정 생존자'를 2026-07 이후 진입분에만 적용
  [2] 화면: 2026-07-16 화면(커밋 b0770f2)에서 함정 경고가 켜졌던 종목의 이후 성과
비교 대상: 시장(시총가중) / 같은 시장 전 종목 중앙값
주가: 액면분할·병합을 상장주식수 변화로 보정 (저장소 종가는 미수정 주가)
한계: 1개월 보유 5회, 3개월 3회(기간 중첩), 6개월 0회 — 확정이 아니라 방향 확인용.
"""
import io
import subprocess
import sys

import numpy as np
import pandas as pd

import store
from backtest import OUT_DIR, build_panel, market_proxy_return, pick_portfolio, ym_offset
from backtest_conditional import add_extras, pick_base, split_c3
from backtest_factors import add_valuation, pick_factor_ports
from backtest_hypotheses import add_indiv_volume, pick_hypothesis_ports

SEEN_UNTIL = "2026-07-16"      # 이 날까지는 규칙을 정할 때 이미 본 데이터
FIRST_ENTRY = "2026-07"
SCREEN_COMMIT = "b0770f2"      # 2026-07-17 주간 갱신 = 07-16 기준 화면


def split_factor(sn: pd.DataFrame) -> pd.DataFrame:
    """코드×날짜 누적 분할 배수. 주식수가 1.5배↑/⅔↓로 바뀐 날, 주가가 그만큼 반대로
    움직였으면(곱이 0.65~1.35) 분할·병합·무상증자로 보고 주식수 배수를 곱한다."""
    sh = sn.pivot_table(index="코드", columns="날짜", values="상장주식수")
    px = sn.pivot_table(index="코드", columns="날짜", values="종가")
    r = sh / sh.shift(axis=1)
    prod = r * (px / px.shift(axis=1))
    hit = ((r >= 1.5) | (r <= 1 / 1.5)) & (prod >= 0.65) & (prod <= 1.35)
    return r.where(hit, 1.0).fillna(1.0).cumprod(axis=1)


def monthly(sn_all):
    rows = []
    for market in ["KOSPI", "KOSDAQ"]:
        panel = add_extras(add_valuation(add_indiv_volume(build_panel(market), market), market), market)
        fac = split_factor(sn_all[(sn_all["시장"] == market) & (sn_all["날짜"] >= "2026-06-30")])
        me = panel["month_end"]
        raw = panel["closes"]
        adj = raw.copy()
        for ym in [y for y in raw.columns if y >= "2026-06"]:
            adj[ym] = raw[ym] * fac[me[ym]].reindex(raw.index).fillna(1.0)
        yms = panel["yms"]
        for ym in [y for y in yms if y >= FIRST_ENTRY]:
            base = pick_base(panel, ym)
            c3 = split_c3(panel, ym, base) if base else None
            p = pick_portfolio(panel, ym)
            h = pick_hypothesis_ports(panel, ym, set())
            f = pick_factor_ports(panel, ym)
            ports = {("KOSDAQ", "F2 모멘텀", 3): f["F2"], ("KOSDAQ", "베이스(외인급증 지속)", 1): base,
                     ("KOSDAQ", "d 매집+미반응", 1): p["d"],
                     ("KOSDAQ", "C3 고변동", 1): c3[1] if c3 else [],
                     ("KOSPI", "H3 개인 쏠림", 3): h["H3"], ("KOSPI", "H3 개인 쏠림", 1): h["H3"]}
            for (m, name, hold), codes in ports.items():
                out = ym_offset(yms, ym, hold)
                if m != market or out is None or not codes:
                    continue
                ret = (adj[out] / adj[ym] - 1)
                got = ret.reindex(codes)
                rows.append({"시장": m, "규칙": name, "보유": hold, "진입": ym, "청산": out,
                             "종목수": len(codes), "청산가없음": int(got.isna().sum()),
                             "수익률": got.mean(),
                             "시장지수": market_proxy_return({**panel, "closes": adj}, ym, out),
                             "전종목중앙값": ret.median()})
    df = pd.DataFrame(rows)
    df["초과_시장"] = df["수익률"] - df["시장지수"]
    df["초과_중앙값"] = df["수익률"] - df["전종목중앙값"]
    return df


def screen(sn_all):
    sys.path.insert(0, str(store.BASE_DIR.parent))
    from backend.services import buy_review as br
    rows = []
    for market in ["KOSPI", "KOSDAQ"]:
        txt = subprocess.run(["git", "show", f"{SCREEN_COMMIT}:data/processed/buy_review_{market}.csv"],
                             cwd=store.BASE_DIR.parent, capture_output=True, check=True).stdout
        tmp = io.StringIO(txt.decode("utf-8-sig"))
        old = pd.read_csv(tmp, dtype={"코드": str}).set_index("코드")
        s = sn_all[(sn_all["시장"] == market) & (sn_all["날짜"] >= SEEN_UNTIL)]
        px = s.pivot_table(index="코드", columns="날짜", values="종가")
        adj = px * split_factor(s).reindex(index=px.index, columns=px.columns)
        cap = s[s["날짜"] == SEEN_UNTIL].set_index("코드")["시가총액"]
        # 화면과 같은 판정 함수를 그대로 사용
        recs = [{"code": c, "price_chg_6m": br._num(r["주가등락pct_6m"]) if pd.notna(r["주가등락pct_6m"]) else None,
                 "strength_rank_1m": br._int(r["강도순위_1m"]) if pd.notna(r["강도순위_1m"]) else None,
                 "rank_1w": br._int(r["순위_1w"]) if pd.notna(r["순위_1w"]) else None,
                 "indiv_crowd_3m": bool(r["플래그_개인몰림_3m"]), "indiv_crowd_1m": bool(r["플래그_개인몰림_1m"])}
                for c, r in old.iterrows()]
        pr = br.pct_ranks_6m(recs)
        hits = {d["num"] + " " + d["name"]: [] for d in br.TRAP_DEFS}
        none = []
        for x in recs:
            t = br.trap_checks(x, market, pr[x["code"]])
            for k in t:
                if k["hit"]:
                    hits[k["num"] + " " + k["name"]].append(x["code"])
            if not any(k["hit"] for k in t):
                none.append(x["code"])
        for label, target in [("1개월", "2026-08-14"), ("3개월", "2026-10-16"), ("5개월", px.columns[-1])]:
            day = max(d for d in px.columns if d <= target)
            ret = adj[day] / adj[SEEN_UNTIL] - 1
            w = pd.DataFrame({"r": ret, "w": cap}).dropna()
            mkt = (w["r"] * w["w"]).sum() / w["w"].sum()
            for name, codes in {**hits, "경고 없음": none}.items():
                g = ret.reindex(codes)
                rows.append({"시장": market, "함정": name, "기간": label, "종료일": day, "종목수": len(codes),
                             "종가없음": int(g.isna().sum()), "평균": g.mean(), "중앙값": g.median(),
                             "시장지수": mkt, "전종목중앙값": ret.median(),
                             "중앙값보다_낮은비율": (g.dropna() < ret.median()).mean()})
    return pd.DataFrame(rows)


def main():
    sn = store.read_snapshots([2026])
    m, s = monthly(sn), screen(sn)
    m.to_csv(OUT_DIR / "oos_monthly.csv", index=False, encoding="utf-8-sig")
    s.to_csv(OUT_DIR / "oos_screen.csv", index=False, encoding="utf-8-sig")
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    pc = lambda d, cs: d.assign(**{c: (d[c] * 100).round(1) for c in cs})  # noqa: E731
    print(pc(m, ["수익률", "시장지수", "전종목중앙값", "초과_시장", "초과_중앙값"]).to_string(index=False))
    print(m.groupby(["시장", "규칙", "보유"])[["초과_시장", "초과_중앙값"]].agg(["mean", "count", lambda x: (x < 0).sum()]).round(4).to_string())
    print(pc(s, ["평균", "중앙값", "시장지수", "전종목중앙값", "중앙값보다_낮은비율"]).to_string(index=False))


if __name__ == "__main__":
    main()
