"""
블로그 본문에 적힌 통계를 가설 계산 결과(compute_all)에서 다시 만들어 내는 목록.

check_blog_numbers.py가 쓴다. 글마다 두 가지를 돌려준다.
  texts  글에 반드시 있어야 하는 문장 조각 — 숫자는 모두 여기서 DB로 계산해 채운다
  lists  표에 나와야 하는 사건 ID나 날짜의 전체 목록과 순서 — '모두 뽑으면', '차이가 큰 5건' 같은 말이 맞는지 본다

글의 문장을 고치면 여기 문장 조각도 같이 고친다. 숫자를 직접 적지 말고 계산값을 끼워 넣는다.
"""
import re
from datetime import timedelta
from statistics import median

from backend.models import Event, Return
from backend.services.event_metrics import load_closes
from backend.services.hypotheses.common import KOSPI, OIL, SPX
from backend.services.hypotheses.oil_lag import MAX_LAG, WINDOW_DAYS

BIG_MOVE = 10  # 003의 '하루 10% 넘게 움직인 날'
TOP = 5        # 002의 '차이가 큰 5건'
NAMES = {"A01": "1차", "A02": "2차 오일쇼크", "A03": "걸프전", "A04": "9/11", "A05": "이라크 전쟁",
         "A06": "러시아-우크라이나 전쟁", "A07": "이스라엘-하마스 전쟁", "B03": "LTCM", "B05": "리먼",
         "D05": "2018년 무역전쟁", "D06": "연준 긴축 쇼크(2022)", "E05": "트럼프 관세"}


def num(value, digits=1):
    """부호 있는 숫자 표기 (+1.2, -3.4)"""
    return f"{value:+.{digits}f}"


def span(ci, digits=1, unit="%p"):
    """신뢰구간 표기 '-14.3%p ~ +4.6%p'"""
    return f"{num(ci[0], digits)}{unit} ~ {num(ci[1], digits)}{unit}"


def claim(holds, text):
    """계산값이 뒷받침할 때만 그 문장을 요구한다. 아니면 글에 없을 문구를 돌려줘 검사가 실패하게 한다"""
    return text if holds else f"[계산과 어긋나 다시 써야 하는 문장] {text}"


def first_day(symbol):
    """그 자산의 DB 가격이 시작하는 날"""
    return load_closes(symbol)[0][0]


def anchor_gap(db, a, b):
    """두 사건 기준일의 간격(일)"""
    return abs((db.get(Event, a).anchor - db.get(Event, b).anchor).days)


def common_texts(result):
    """세 글에 똑같이 들어가는 데이터 기준일·표본 수·검정 개수"""
    return [f"데이터 기준일: {result['data_end']}", f"Yahoo Finance, {result['data_end']}까지",
            f"세계적 사건 {result['macro_n']}건", "95% 신뢰구간"]


def facts_001(result, db):
    """001 두 번째 위기는 덜 아픈가 — h4"""
    h, rows = result["by_id"]["h4"], result["by_id"]["h4"]["rows"]
    n, k = h["n"], sum(r["shallower"] for r in rows)
    low = {r["id"]: r["low"] for r in rows} | {r["prev"]["id"]: r["low_prev"] for r in rows}
    gaps = sorted((r["low"] - r["low_prev"], r["id"], r["prev"]["id"]) for r in rows)
    close = sum(r["shallower"] and r["low"] - r["low_prev"] < 1 for r in rows)  # 1%p 미만 차이로 얕은 쌍
    energy = [r for r in rows if r["sub_type"] == "energy_war"]
    named = {i: f"{NAMES[i]}({num(low[i])}%)" for i in ("A06", "A03", "A02", "A01", "B05", "B03", "E05", "D05")}
    texts = common_texts(result) + [
        f"{n}쌍을 비교했지만", f"뒤 사건이 더 얕았던 것은 {n}쌍 중 {k}쌍", f"모두 짝지으면 {n}쌍이 나온다",
        f"{k} 대 {n - k}이니", f"{n}쌍이 {k} 대 {n - k}이나 그보다 더 한쪽으로 쏠릴 확률이 {h['p'] * 100:.0f}%다(부호검정 {h['p_text']})",
        f"판정은 {h['verdict']}다", f"{NAMES['A02']}의 {num(low['A02'])}%는",
        f"\"예\"인 {k}쌍 중 {close}쌍은 차이가 1%p도 되지 않는다. "
        f"{NAMES['A02']}의 {num(low['A02'])}%는 1차의 {num(low['A01'])}%와, "
        f"연준 긴축의 {num(low['D06'])}%는 볼커 쇼크의 {num(low['D01'])}%와 거의 같다",
        f"| 30일 안의 최저 종가 (이 글의 기준) | {n}쌍 중 {k}쌍 | {h['p']:.3f} | {h['verdict']} |",
        f"{num(gaps[0][0])}%p({NAMES[gaps[0][1]]}이 {NAMES[gaps[0][2]]}보다 깊음)에서 "
        f"{num(gaps[-1][0])}%p({NAMES[gaps[-1][1]]}이 {NAMES[gaps[-1][2]]}보다 얕음)까지",
        f"{n}쌍 전체로 보면", f"{db.get(Event, 'A02').anchor}을 대표일로",
        f"에너지 전쟁 {len(energy) + 1}건만", f"{len({r['sub_type'] for r in rows})}개 유형의 이웃한 {n}쌍",
        f"짝이 없는 {len(h['excluded'])}건은 뺐다", f"{n}쌍은 작은 표본이다. 그중 {len(energy)}쌍이 에너지 전쟁",
        f"차이 중앙값은 {num(median(g[0] for g in gaps))}%p, 95% 신뢰구간은 {span(h['ci'])}",
        f"{named['A06']}은 {named['A03']}보다, {named['A02']}는 {named['A01']}보다 얕았다",
        f"{named['B05']}은 {named['B03']}보다, {named['E05']}는 {named['D05']}보다 깊었다",
    ]
    texts += [f"{num(r['low'])}% | {'예' if r['shallower'] else '아니오'} |" for r in rows]
    for label, s in zip(("사건 당일 수익률", "7일 뒤 수익률", "30일 뒤 수익률"), h["sensitivity"]):
        pairs = re.search(r"\d+쌍 중 \d+쌍", s["effect_text"]).group()
        texts.append(f"| {label} | {pairs} | {s['p']:.3f} | {s['verdict']} |")
    return {"texts": texts, "lists": [("가장 낮게 마감한 값을 견주었다", [f"{r['prev']['id']} {r['id']}" for r in rows]),
                                      ("시간순으로 늘어놓으면", [energy[0]["prev"]["id"]] + [r["id"] for r in energy])]}


def facts_002(result, db):
    """002 한국 과잉반응 — h5"""
    h, extra = result["by_id"]["h5"], result["by_id"]["h5"]["extra_stats"]
    rows = h["rows"]  # KOSPI가 더 깊은 순
    n, k, by_id = h["n"], extra["k"], {r["id"]: r for r in rows}
    rho, rho_p = extra["low_rho"]
    rho_p_text = "p<0.001" if rho_p < 0.001 else f"p={rho_p:.3f}"

    # 180일 뒤 비율을 크게 끌어올린 3건 = 변동 크기의 차이가 가장 큰 3건
    d180 = {(r.event_id, r.symbol): abs(float(r.return_pct)) for r in
            db.query(Return).filter(Return.period == "D+180", Return.symbol.in_([KOSPI, SPX])) if r.return_pct is not None}
    both = {r["id"]: (d180[r["id"], KOSPI], d180[r["id"], SPX]) for r in rows if (r["id"], KOSPI) in d180 and (r["id"], SPX) in d180}
    pullers = sorted(both, key=lambda i: both[i][1] - both[i][0])[:3]
    rest = [v for i, v in both.items() if i not in pullers]
    rest_ratio = sum(v[0] for v in rest) / sum(v[1] for v in rest)

    labels = ("위 하락을 사건 전 평소 변동성으로 나눔", "7일 뒤 변동 크기 (오른 것도 포함)", "30일 뒤 변동 크기", "180일 뒤 변동 크기")
    ways = [("30일 최저까지의 하락 (이 글의 기준)", n, k, f"{extra['sum_ratio']:.2f}", h["p"])]
    for label, s in zip(labels, h["sensitivity"]):
        found = re.fullmatch(r"(\d+)건 중 (\d+)건에서 KOSPI가 큼, 합의 비율 ([\d.]+)배", s["effect_text"])
        ways.append((label, *found.groups(), s["p"]))
    ks, us = ({i: num(by_id[i][key]) for i in ("A08", "B05")} for key in ("kospi", "spx"))
    texts = common_texts(result) + [
        f"{len(rows)}건으로는 그렇게 말할 수 없다", f"KOSPI가 더 깊었던 것은 {n}건 중 {k}건", f"세계적 사건 {len(rows)}건에서",
        f"KOSPI가 더 깊었던 사건이 {k}건, S&P 500이 더 깊었던 사건이 {n - k}건이다. 동전 던지기와 구별되지 않는다(부호검정 {h['p_text']})",
        f"KOSPI가 S&P 500의 {extra['sum_ratio']:.2f}배다. 판정은 {h['verdict']}다",
        f"180일 뒤의 {ways[-1][3]}배가 눈에 띄지만, 아래 3건이 크게 끌어올린 값이다. 이 3건을 빼면 {rest_ratio:.2f}배로 줄어든다",
        f"30일 최저 순위상관은 {num(rho, 2)}이다({len(rows)}건, {rho_p_text})",
        f"두 지수 가격이 모두 있는 {len(rows)}건",
        f"KOSPI 데이터가 {first_day(KOSPI)}부터라 그 전 {len(h['excluded'])}건은 뺐다",
        f"BP 원유 유출과 유럽 재정위기는 기준일이 {anchor_gap(db, 'E01', 'B06')}일 차이라",
        f"차이(KOSPI - S&P 500)의 중앙값은 {num(h['effect'])}%p, 95% 신뢰구간은 {span(h['ci'])}",
        f"KOSPI는 {ks['A08']}%, S&P 500은 {us['A08']}%로", f"KOSPI가 {ks['B05']}%, S&P 500이 {us['B05']}%로",
        f"{len(rows)}건으로는 차이를 가려낼 수 없다", f"{len(rows)}건 전체 표",
    ]
    texts += [f"| {label} | {a}건 | {b}건 | {ratio}배 | {p:.3f} |" for label, a, b, ratio, p in ways]
    ids = [r["id"] for r in rows]
    return {"texts": texts, "lists": [(f"KOSPI가 더 깊었던 사건 (차이가 큰 {TOP}건)", ids[:TOP]),
                                      (f"S&P 500이 더 깊었던 사건 (차이가 큰 {TOP}건)", ids[::-1][:TOP]),
                                      ("이 3건을 빼면", pullers)]}


def big_oil_moves(anchor):
    """기준일부터 데이터 끝까지 → (첫 거래일, |WTI|가 BIG_MOVE%를 넘은 날 전부). 항목은 (날짜, WTI %, S&P 500 %)"""
    def daily(symbol):
        """날짜 → 전 거래일 종가 대비 등락률(%)"""
        dates, closes, _ = load_closes(symbol)
        return {d: (b / a - 1) * 100 for d, a, b in zip(dates[1:], closes, closes[1:]) if a > 0 and d >= anchor}
    oil, spx = daily(OIL), daily(SPX)
    days = [(d, oil[d], spx[d]) for d in sorted(oil.keys() & spx.keys())]
    return days[0], [x for x in days if abs(x[1]) > BIG_MOVE]


def facts_003(result, db):
    """003 유가와 주가 — h3"""
    h, extra = result["by_id"]["h3"], result["by_id"]["h3"]["extra_stats"]
    rows, lag = h["rows"], h["lag"]
    war, other = ([r for r in rows if r["group"] == g] for g in ("전쟁", "비전쟁"))
    corr = {r["id"]: r for r in rows}
    d0_rows = {(r.event_id, r.symbol): r for r in
               db.query(Return).filter(Return.period == "D0", Return.symbol.in_([OIL, SPX])) if r.return_pct is not None}
    d0 = {key: float(r.return_pct) for key, r in d0_rows.items()}
    oil_911, spx_911 = (d0_rows["A04", s].date_end for s in (OIL, SPX))
    war_ids = [r["id"] for r in sorted(war, key=lambda r: r["year"])]
    opposite = [i for i in war_ids if d0[i, OIL] * d0[i, SPX] < 0]
    leads = {name: [r["best_lag"] for r in rows if keep(r["best_lag"])]
             for name, keep in (("oil", lambda x: x > 0), ("spx", lambda x: x < 0))}
    anchor = db.get(Event, "A08").anchor
    first, moves = big_oil_moves(anchor)
    split = [m for m in moves if m[1] * m[2] < 0]
    end = anchor + timedelta(days=WINDOW_DAYS)
    late = [m[0] for m in moves if m[0] > end]

    texts = common_texts(result) + [
        f"사건 {h['n']}건에서, 사건 뒤 {WINDOW_DAYS}일 동안", f"WTI 선물 가격이 있는 {h['n']}건", f"포함한 {len(h['excluded'])}건은 뺐다",
        f"가격이 {first_day(OIL)}부터라", f"BP 원유 유출과 유럽 재정위기는 기준일이 {anchor_gap(db, 'E01', 'B06')}일 차이라",
        f"9/11 때 WTI는 {oil_911.month}월 {oil_911.day}일, S&P 500은 {spx_911.month}월 {spx_911.day}일이다",
        f"| 전쟁 | {len(war)}건 | {num(extra['war_mean'], 2)} | {extra['opposite_days']['전쟁']} |",
        f"| 비전쟁 | {len(other)}건 | {num(extra['other_mean'], 2)} | {extra['opposite_days']['비전쟁']} |",
        # 순열 p = (실제만큼 큰 횟수 + 1) / (섞은 횟수 + 1) 이므로 1/10001이면 한 번도 없었다는 뜻
        claim(round(h["p"] * 10001) == 1, "1만 번 무작위로 섞어 보아도 실제만큼 큰 차이는 한 번도 나오지 않았다"),
        f"한 번도 나오지 않았다({h['p_text']})", f"{h['sens_same']}가지 경우에도 결과는 같았다", f"판정은 {h['verdict']}이고",
        f"엄격한 기준(p<{result['family']['bonferroni']:.5f})도 통과했다",
        f"반대였던 전쟁은 {len(war)}건 중 {len(opposite)}건({', '.join(NAMES[i] for i in opposite)})뿐이다",
        f"그 뒤 {result['data_end']}까지 WTI가 하루 {BIG_MOVE}% 넘게 움직인 {len(moves)}일을 모두 뽑으면",
        f"{len(moves)}일 중 {len(split)}일은 S&P 500이 유가와 반대로, {len(moves) - len(split)}일은 같은 방향으로",
        f"하루 변동은 {int(max(abs(m[2]) for m in moves)) + 1}% 안쪽이었다", f"사건 뒤 {WINDOW_DAYS}일({end})까지만 재므로",
        f"첫 거래일({first[0].month}월 {first[0].day}일)에 WTI는 {num(first[1])}% 올랐지만 S&P 500은 {num(first[2])}%로",
        f"-{MAX_LAG}~+{MAX_LAG}거래일", f"| 같은 날 | {lag['same_day']}건 |",
        f"| 유가가 먼저 ({min(leads['oil']):+d}~{max(leads['oil']):+d}거래일) | {lag['oil_first']}건 |",
        f"| 주가가 먼저 ({min(leads['spx']):+d}~{max(leads['spx']):+d}거래일) | {lag['spx_first']}건 |",
        f"{lag['oil_first']} 대 {lag['spx_first']}로, 동전 던지기와 구별되지 않는다(부호검정 {lag['p_text']}). 판정은 {lag['verdict']}다",
        f"평균 차이 {num(h['effect'], 2)}(95% 신뢰구간 {span(h['ci'], 2, '')})",
        f"이스라엘-하마스 전쟁의 상관은 {num(corr['A07']['corr'], 2)}로",
        f"9/11은 반대로 움직인 날이 {corr['A04']['days']}거래일 중 {corr['A04']['opposite']}일로",
        f"연준 긴축 쇼크(2022)의 상관은 {num(corr['D06']['corr'], 2)}이다", f"전쟁은 {len(war)}건뿐이다", f"비전쟁 {len(other)}건 가운데",
        f"시차를 {2 * MAX_LAG + 1}개나",
    ]
    texts += [f"{d.month}월 {d.day}일은 그 계산에 들어 있지 않다" for d in late]
    texts += [f"| {num(r['corr'], 2)} | {r['days']}거래일 중 {r['opposite']}일 |" for r in war]
    texts += [f"{num(m[2])}% | {'반대' if m in split else '같음'} |" for m in moves]
    return {"texts": texts, "lists": [("감안한 엄격한 기준", [r["id"] for r in war]), ("45일을 모아 봐야", war_ids),
                                      ("모두 뽑으면", [str(first[0])] + [str(m[0]) for m in moves])]}


FACTS = {"001": facts_001, "002": facts_002, "003": facts_003}  # 파일 이름 앞 세 글자 → 계산 함수
