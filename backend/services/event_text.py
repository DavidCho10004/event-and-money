"""
사건 결론 문장의 부품 — 숫자를 받아 한국어 절로 바꾸는 순수 함수들 (DB 접근 없음).

입력은 return_def의 Return 행과 event_metrics.event_path 결과다. 해석이나 인과는 넣지 않는다.
"""
from backend.services.return_def import format_value

DEEPER_GAP = 1.0     # 1년 최저가 30일 최저보다 이만큼(%p) 더 낮을 때만 문장에 덧붙인다


def josa(word, final, no_final):
    """마지막 글자의 받침에 맞는 조사를 붙인다: josa('KOSPI','은','는') → 'KOSPI는'"""
    ch = word.rstrip(")")[-1]
    if "가" <= ch <= "힣":
        has_final = (ord(ch) - ord("가")) % 28 > 0
    else:  # 숫자·영문은 읽는 소리 기준 (0 영, 1 일, 3 삼 … / L, M, N, R)
        has_final = ch in "013678LMNRlmnr"
    return word + (final if has_final else no_final)


def pct(v):
    """문장용 소수 첫째 자리 %"""
    return format_value(v, "pct", 1)


def days_text(n):
    """'30일', 1년 이상이면 '832일(약 2.3년)'"""
    return f"{n:,}일(약 {n / 365.25:.1f}년)" if n >= 365 else f"{n}일"


def went_deeper(p30, p365):
    """30일 창이 끝난 뒤 뚜렷하게(DEEPER_GAP 이상) 더 낮은 종가가 나왔는가"""
    return p365["low_pct"] < 0 and p30["low_pct"] - p365["low_pct"] >= DEEPER_GAP


def day_mark(n):
    """경과일 표기: 0 → 'D0', 10 → 'D+10'"""
    return f"D+{n}" if n else "D0"


def low_text(path):
    """'-11.6%(D+10)' — 최저 종가와 그 날"""
    return f"{pct(path['low_pct'])}({day_mark(path['days_to_low'])})"


def describe_first_days(rows, anchor, always_next=False):
    """첫 거래일(필요하면 다음 거래일까지)의 움직임. D0가 없으면 None

    KOSPI처럼 첫 반응이 D+1에 나올 수 있으면(always_next) 다음 거래일까지의 값을 먼저 적고 당일은 괄호에 둔다 —
    한국 장 마감 뒤 터진 해외 사건에서 사건 전 움직임인 D0가 반응처럼 읽히지 않게 하기 위해서다.
    그 밖에는 D0와 뚜렷하게 다를 때(2%p 이상, 또는 부호가 바뀌며 1%p 이상)만 다음 거래일을 덧붙인다.
    """
    d0, d1 = rows.get("D0"), rows.get("D+1")
    if d0 is None:
        return None
    v0 = float(d0.return_pct)
    day = "당일" if d0.date_end == anchor else f"첫 거래일({d0.date_end.month}/{d0.date_end.day})"
    text = f"{day} {pct(v0)}"
    if d1 is not None and d1.date_end != d0.date_end:
        v1 = float(d1.return_pct)
        gap = abs(v1 - v0)
        if always_next:
            return f"다음 거래일까지 {pct(v1)}({text})"
        if gap >= 2 or (v0 * v1 < 0 and gap >= 1):
            text += f", 다음 거래일까지 {pct(v1)}"
    return text


def _later_low(path, anchor, again=False):
    """뒤늦게 나온 최저점을 말하는 절 ('~다'로 끝남). again = 한 번 회복한 뒤 다시 내려간 경우"""
    low, unrecovered = low_text(path), path["status"] == "not_recovered"
    if path["complete"]:
        when = "1년 안에 다시" if again else "1년 안에는"
        if unrecovered:
            return f"{when} {low}까지 내려갔고 데이터 마지막 날({path['data_end']})까지 회복하지 못했다"
        return f"{when} {low}까지 내려갔다"
    passed = f"{path['data_end']}, D+{(path['data_end'] - anchor).days}"
    if unrecovered:
        return f"그 뒤 {'다시 ' if again else ''}{low}까지 내려가 데이터 마지막 날({passed})까지 회복하지 못했다"
    return f"그 뒤 데이터 마지막 날({passed})까지의 최저는 {low}다"


def describe_path(p30, p365, anchor, d30=None, base="사건 전 종가", since="사건", relapse=None):
    """30일 창과 1년 창의 경로를 문장 뒷부분으로 ('~다'로 끝남, 마침표 없음)

    1년 창의 최저가 30일 창보다 DEEPER_GAP 이상 낮거나, 회복한 뒤 다시 뚜렷하게 내려갔으면
    (relapse = event_data.relapse_path 결과) 반드시 함께 적는다 — '며칠 만에 회복'만 적으면
    뒤이은 하락을 가리게 되기 때문이다.
    d30은 D+30 변화율(%). 하락이 없었던 사건에서만 '30일째 얼마'로 쓴다.
    """
    if not p30["complete"]:
        so_far = (f"지금까지 {base} 아래로 마감한 날이 없다" if p30["status"] == "no_loss"
                  else f"지금까지 최저는 {low_text(p30)}다")
        return (f"{so_far}. 가격 자료가 {p30['data_end']}(D+{(p30['data_end'] - anchor).days})까지라 "
                "30일 최저점은 아직 정해지지 않았다")

    deeper = went_deeper(p30, p365)
    if p30["status"] == "no_loss":
        text = f"30일 동안 {base} 아래로 마감한 날이 없었"
        if d30 is not None:
            text += f"고 30일째는 {pct(d30)}였"
        return f"{text}지만, {_later_low(p365, anchor)}" if deeper else f"{text}다"

    if p30["status"] == "recovered":
        recovered = f"{since} {days_text(p30['days_to_recover'])} 뒤 {josa(base, '을', '를')} 회복했"
        drop = ("첫날이 30일 안 최저였고" if p30["days_to_low"] == 0
                else f"30일 안 최저 {low_text(p30)}까지 내렸다가")
        tail = f"지만, {_later_low(relapse, anchor, again=True)}" if relapse else "다"
        # 1년 최저가 회복보다 먼저면 아래에서 두 최저를 나란히 적고, 회복 뒤면 tail이 그 최저를 말한다
        if not deeper or p30["recover_date"] < p365["low_date"]:
            return f"{drop} {recovered}{tail}"
    lows = f"30일 안 최저는 {low_text(p30)}"
    if deeper:
        lows += f", {'1년 안' if p365['complete'] else '지금까지'} 최저는 {low_text(p365)}"
    if p30["status"] == "recovered":
        return f"{lows}였고 {recovered}{tail}"
    return f"{lows}였고 데이터 마지막 날({p30['data_end']})까지 {josa(base, '을', '를')} 회복하지 못했다"
