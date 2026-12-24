"""
수익률 정의(기준가·시점·단위)를 한 곳에 모은 모듈.

수익률 계산(scripts/calc_all_returns.py), 웹(backend/main.py), 노트 생성
(scripts/generate_event_notes.py)이 모두 이 정의를 쓴다 — 표와 차트의 기준가가 어긋나지 않게.

정의 (2026-12-24 변경):
  anchor = event.shock_date(있으면) 또는 event.event_date
  기준가(base) = anchor 직전 거래일 종가. 모든 시장·모든 시점에 동일.
    D0   : 기준가 → anchor 당일(휴장이면 직후 거래일) 종가
    D+N  : 기준가 → anchor+N일(휴장이면 직후 거래일) 종가
    D-N  : (기준 종가일 − N일) 당일 또는 직전 거래일 종가 → 기준가
  단위: 채권금리(bond)는 bp, 변동성(volatility)은 pt, 나머지는 %.

  예외 — 상장 전이라 직전 종가가 없는 종목:
    기준가 = 상장 첫 거래일 종가('listing_close'), D-N 없음.
    D0는 공모가·상장일 종가(둘 다 미조정)가 모두 확보된 대표 종목만 '공모가 대비'로 만든다('ipo_price').

시차 한계:
  D0는 각 시장의 현지 날짜 기준이다. 한국 장 마감 뒤 터진 미국·유럽발 사건은
  ^KS11의 D0가 사건 전 움직임이고, 첫 반응은 D+1이다.
  USDKRW=X는 Naver 고시환율이다. Yahoo 값은 2011년 이후 날짜가 하루가량 밀려 있어 쓰지 않는다.
  USDJPY=X·EURUSD=X도 Yahoo에서 같은 밀림이 확인됐지만 아직 보정하지 않았다
  (docs/data_validation_log.md 2026-12-24 환율 정렬 검증).
"""
from datetime import timedelta

# 음수 = 사건 전 (사전반응), 0 = 사건일, 양수 = 사건 후
PERIODS = [
    ("D-30", -30),
    ("D-7", -7),
    ("D-1", -1),
    ("D0", 0),
    ("D+1", 1),
    ("D+7", 7),
    ("D+30", 30),
    ("D+180", 180),
    ("D+365", 365),
]
PERIOD_ORDER = [name for name, _ in PERIODS]

SEARCH_RANGE = 10    # 주말/공휴일/폐장 대비 최대 탐색일
LAG_FLAG_DAYS = 3    # 목표일과 실제 거래일 차이가 이보다 크면 화면에 '†' 표시

LISTING_ASSET_CLASSES = ("stock_kr",)  # 상장 첫날 종가를 기준가로 쓸 수 있는 자산군
UNIT_BY_ASSET_CLASS = {"bond": "bp", "volatility": "pt"}  # 그 외는 'pct'

DEFINITION_NOTE = (
    "기준가 = 사건(충격 개시)일 직전 거래일 종가 · D0 = 사건일 종가 변화 · "
    "D−N = N일 전 종가 → 기준가 · 금리 bp·VIX pt"
)
TIMEZONE_NOTE = (
    "시차 주의: 한국 장 마감 뒤 터진 미국·유럽발 사건은 KOSPI의 D0가 사건 전 움직임이고 첫 반응은 D+1이다. "
    "원/달러는 네이버 고시환율이며, 2024년 이후 값에는 야간 거래분이 섞여 KOSPI보다 먼저 움직인 것처럼 보일 수 있다. "
    "엔/달러와 유로/달러는 Yahoo 값이 2011년 이후 하루가량 늦어 반응이 D+1에 나타날 수 있다."
)
LAG_NOTE = f"† = 휴장 등으로 목표일과 실제 거래일이 {LAG_FLAG_DAYS}일 넘게 차이 나거나, 상장 첫날 가격이 없어 며칠 뒤 종가를 기준가로 씀"
LISTING_NOTE = (
    "상장 전이라 직전 종가가 없는 종목은 상장 첫날 종가가 기준가이고, D0는 공모가 대비(공모가 미확보면 —)"
)


def find_price_on_or_before(price_dict, target_date):
    """target_date 이하의 가장 가까운 거래일 가격"""
    for i in range(SEARCH_RANGE + 1):
        check = target_date - timedelta(days=i)
        if check in price_dict:
            return price_dict[check]
    return None


def find_price_on_or_after(price_dict, target_date):
    """target_date 이상의 가장 가까운 거래일 가격.
    9/11처럼 시장이 여러 날 폐장한 경우, 재개 후 첫 거래일을 찾는다."""
    for i in range(SEARCH_RANGE + 1):
        check = target_date + timedelta(days=i)
        if check in price_dict:
            return price_dict[check]
    return None


def resolve_base(price_dict, anchor, asset_class=None):
    """기준가와 그 종류를 정한다 → (price, base_kind). 기준가를 정할 수 없으면 (None, None).

    'listing_close'는 가격 이력이 anchor~anchor+10일 사이에 시작하는 개별 종목(= 막 상장)에만 쓴다.
    지수·원자재 등은 상장이 아니라 데이터 공급 시작일일 뿐이므로 기준가 없음(미확보)으로 둔다.
    """
    base = find_price_on_or_before(price_dict, anchor - timedelta(days=1))
    if base:
        return base, "prev_close"
    if price_dict and asset_class in LISTING_ASSET_CLASSES:
        first_day = min(price_dict)
        if anchor <= first_day <= anchor + timedelta(days=SEARCH_RANGE):
            return price_dict[first_day], "listing_close"
    return None, None


def unit_for(asset_class):
    """자산군 → 변화량 단위 ('pct' | 'bp' | 'pt')"""
    return UNIT_BY_ASSET_CLASS.get(asset_class, "pct")


def calc_change(start, end, unit):
    """start → end 변화량. 계산 불가(시작가 0 이하의 %)면 None.

    ^TNX·^IRX는 % 단위 레벨이므로 차이 × 100 = bp. 0%·마이너스 금리도 차이는 정의된다.
    """
    if unit == "bp":
        return (end - start) * 100
    if unit == "pt":
        return end - start
    if start <= 0:
        return None
    return (end / start - 1) * 100


def format_value(value, unit="pct", digits=None):
    """단위별 표기: pct '+1.23%', bp '+112bp', pt '+5.2pt', 없으면 '—'"""
    if value is None:
        return "—"
    unit = unit or "pct"
    default_digits = {"pct": 2, "bp": 0, "pt": 1}[unit]
    suffix = {"pct": "%", "bp": "bp", "pt": "pt"}[unit]
    d = default_digits if digits is None else digits
    # 반올림해서 0이면 '-0.00%' 대신 부호 없이 '0.00%'
    rounded = round(float(value), d)
    return f"{rounded:+.{d}f}{suffix}" if rounded else f"{0:.{d}f}{suffix}"


def lag_days(row):
    """목표일과 실제 거래일의 차이(일) 중 큰 값.

    listing_close는 기준일이 anchor 이후라 base_lag가 음수다(상장 당일 = −1).
    상장일보다 늦은 가격으로 시작한 경우(예: 두산밥캣)를 드러내려고 늦은 일수로 바꿔 잰다.
    """
    base_lag = row.base_lag or 0
    if row.base_kind == "listing_close":
        base_lag = max(0, -base_lag - 1)
    return max(base_lag, row.end_lag or 0)


def is_lagged(row):
    """휴장·데이터 공백으로 목표일과 실제 거래일이 LAG_FLAG_DAYS일 넘게 벌어졌거나 상장 기준일이 늦은 행인가"""
    if row.base_kind == "listing_close" and (row.base_lag or 0) < -1:
        return True  # 상장 첫날 가격이 없어 며칠 뒤 종가가 기준가인 경우
    return lag_days(row) > LAG_FLAG_DAYS
