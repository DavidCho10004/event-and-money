"""
사건을 가로질러 보는 화면 테스트 (cross_view, event_list, /insights·/assets·/asset·/·/heatmap)

집계 함수는 손으로 계산한 합성 값과 대조하고, 화면은 실제 DB로 렌더해 핵심 요소만 확인한다.
실행: pytest tests/test_cross_view.py -v
"""
import asyncio
import re
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, unquote

import pytest
from sqlalchemy import event as sa_event

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.db.database import SessionLocal, engine
from backend.main import app
from backend.models import Asset, Event
from backend.services import cross_view as cv
from backend.services import event_list
from scripts.generate_asset_notes import AUTHOR_MARKER, write_note


def get(path):
    """앱에 GET 요청을 직접 넣는다 (httpx 없이 ASGI 호출) → (상태 코드, 본문)"""
    raw, _, query = path.partition("?")
    out = {"status": None, "body": b""}

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            out["status"] = message["status"]
        elif message["type"] == "http.response.body":
            out["body"] += message.get("body", b"")

    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": unquote(raw), "raw_path": raw.encode(), "query_string": query.encode(), "root_path": "",
             "headers": [(b"host", b"test")], "client": ("test", 1), "server": ("test", 80)}
    asyncio.run(app(scope, receive, send))
    return out["status"], out["body"].decode("utf-8")


@pytest.fixture(scope="module")
def db():
    session = SessionLocal()
    yield session
    session.close()


# ── 집계 함수 (합성 데이터) ────────────────────────────────

def test_cell_stats_counts_and_lean():
    c = cv.cell_stats([1, 2, 3, -1])
    assert (c["n"], c["up"], c["down"], c["median"]) == (4, 3, 1, 1.5)
    assert c["lean"] == "up" and not c["small"] and c["p"] == pytest.approx(10 / 16)
    assert cv.cell_stats([-1, -2, -3, -4])["lean"] == "down"
    assert cv.cell_stats([1, 2, -1, -2])["lean"] is None
    small = cv.cell_stats([1, 2, 3])
    assert small["small"] and small["lean"] is None  # 3건 모두 올라도 '쏠림'이라 하지 않는다
    assert cv.cell_stats([None]) is None


def test_zero_change_is_not_a_rise_and_leaves_the_test():
    c = cv.cell_stats([0, 1, 1, 1, 1])
    assert (c["n"], c["up"], c["down"], c["moved"]) == (5, 4, 0, 4)
    assert c["p"] == pytest.approx(2 / 16)


def test_chance_rates_match_hand_calculation():
    assert cv.chance_rate(5) == 0          # 5/5도 p=0.0625
    assert cv.chance_rate(6) == pytest.approx(2 / 64)
    assert cv.chance_rate(8) == pytest.approx(2 / 256)  # 7/8은 p=0.070
    assert cv.lean_rate(4) == pytest.approx(10 / 16)    # 0,1,3,4건
    assert cv.lean_rate(5) == pytest.approx(12 / 32)    # 0,1,4,5건


def test_baseline_test_matches_hand_calculation():
    """평소 비율 기준 검정: 확률 분포를 손으로 센 값과 대조"""
    # 3건, 오를 확률 0.75 → 0~3건 확률 1/64, 9/64, 27/64, 27/64
    assert cv.binom_test_p(0, 3, 0.75) == pytest.approx(1 / 64)
    assert cv.binom_test_p(1, 3, 0.75) == pytest.approx(10 / 64)
    assert cv.binom_test_p(3, 3, 0.75) == pytest.approx(1)
    assert cv.chance_rate(3, 0.75) == pytest.approx(1 / 64)          # 0/3만 p<0.05
    assert cv.lean_rate(4, 0.75) == pytest.approx((1 + 12 + 108 + 81) / 256)  # 0,1,3,4건
    # 50%를 넣으면 부호검정과 같다
    for n in range(1, 31):
        for k in range(n + 1):
            assert cv.binom_test_p(k, n, 0.5) == pytest.approx(cv.sign_test_p(k, n))


def test_usual_rise_is_not_an_event_effect():
    """평소 75% 오르는 자산이 20건 중 15건 올랐다면 50% 기준으로만 유의하고 평소 기준으로는 아니다"""
    records = [("X", "war", 1)] * 15 + [("X", "war", -1)] * 5
    row = cv.attach_baseline(cv.build_pattern_rows(records, {"X": ("시험", "pct")})[0], (0.75, 1000))
    totals = cv.observe([row], "D+365")["totals"]
    assert len(totals["hits"]) == 1 and totals["base_hits"] == []
    assert row["total"]["p"] == pytest.approx(0.0414, abs=1e-4) and row["total"]["p_base"] == pytest.approx(1)


def test_p_text_rounds_half_up():
    assert cv.p_text(0.0625) == "p=0.063"  # 파이썬 기본 반올림이면 0.062
    assert cv.p_text(1.0) == "p=1.000" and cv.p_text(0.0004) == "p<0.001"


def test_pattern_rows_and_observations():
    records = [("X", "war", v) for v in (1, 2, 3, 4, 5, 6)] + [("X", "policy", -1), ("X", "policy", -2)]
    row = cv.build_pattern_rows(records, {"X": ("시험", "pct")})[0]
    assert row["cells"]["war"]["median"] == 3.5 and row["cells"]["industry"] is None
    assert (row["total"]["n"], row["total"]["up"]) == (8, 6)
    cv.attach_baseline(row, (0.5, 100))
    seen = cv.observe([row], "D+30")
    assert seen["types"]["tested"] == 1  # 2건뿐인 정책 칸은 세지 않는다
    assert [c["type"] for c in seen["types"]["hits"]] == ["war"]
    assert "전쟁 6건 중 6건에서 30일 뒤 종가가 사건 전날보다 높았다" in seen["lines"][0]["text"]
    assert "p=0.031" in seen["lines"][0]["text"]
    flat = cv.build_pattern_rows([("X", "war", v) for v in (1, -1, 2, -2)], {"X": ("시험", "pct")})[0]
    cv.attach_baseline(flat, None)
    assert cv.observe([flat], "D0")["lines"] == []


def test_heat_class_depends_on_period_and_unit():
    assert cv.heat_class(3, "pct", "D0") == "cell-pos-4"
    assert cv.heat_class(3, "pct", "D+7") == "cell-pos-4"
    assert cv.heat_class(3, "pct", "D+30") == "cell-pos-2"
    assert cv.heat_class(3, "pct", "D+365") == "cell-pos-1"
    assert cv.heat_class(-30, "bp", "D+30") == "cell-neg-3"
    assert cv.heat_class(0, "pct", "D0") == "cell-zero"
    assert cv.heat_class(None) == "cell-na"


def test_josa():
    pairs = {"금": "금은", "KOSPI": "KOSPI는", "S&P 500": "S&P 500은", "원/달러": "원/달러는", "VIX (공포지수)": "VIX (공포지수)는"}
    for word, expected in pairs.items():
        assert cv.josa(word, "은", "는") == expected


def test_josa_skips_parentheses():
    assert cv.josa("BP 딥워터 호라이즌 원유 유출(2010-04-20)", "과", "와").endswith("유출(2010-04-20)과")


def test_overlapping_pairs():
    e = lambda i, d: SimpleNamespace(id=i, anchor=d)
    a, b, c = e("a", date(2010, 4, 20)), e("b", date(2010, 4, 23)), e("c", date(2011, 1, 1))
    assert cv.overlapping_pairs([a, b, c]) == [(a, b, 3)]


def test_missing_reason():
    e = SimpleNamespace(anchor=date(2020, 1, 10))
    assert cv.missing_reason(e, "D+30", date(2020, 1, 10), date(2026, 1, 1)) == "before"
    assert cv.missing_reason(e, "D+30", date(2019, 1, 1), date(2020, 2, 1)) == "after"
    assert cv.missing_reason(e, "D+30", date(2019, 1, 1), date(2026, 1, 1)) == "gap"
    assert cv.missing_reason(e, "D+30", None, None) == "before"


# ── DB와의 일치 ────────────────────────────────────────────

def test_pattern_table_matches_direct_count(db):
    """금 × 전쟁 D+30을 SQL 없이 자산 화면 집계와 대조 — 두 화면의 숫자가 같아야 한다"""
    rows = {r["symbol"]: r for r in cv.pattern_table(db, "D+30")}
    for symbol in ("GC=F", "^KS11", "^TNX"):
        view = cv.asset_view(db, db.get(Asset, symbol), "D+30")
        for t in cv.TYPE_NAMES:
            a, b = rows[symbol]["cells"][t], view["by_type"][t]
            assert (a["n"], a["up"], a["median"]) == (b["n"], b["up"], b["median"])
        assert len(view["rows"]) + sum(map(len, view["missing"].values())) == view["macro_n"]


@pytest.mark.parametrize("period", cv.VIEW_PERIODS)
def test_missing_pattern_cells_are_explained(db, period):
    """표에서 빠진 (자산, 사건) 칸은 모두 '데이터 시작 전' 또는 '그 시점이 아직 오지 않음'으로 설명돼야 한다"""
    events = cv.macro_events(db)
    pending = {e.id for e in cv.pending_events(events, period)}
    for row in cv.pattern_table(db, period):
        first = cv.price_ranges()[row["symbol"]][0]
        explained = sum(e.anchor <= first or e.id in pending for e in events)
        assert row["total"]["n"] == len(events) - explained, row["symbol"]
    html = get("/insights?period=" + quote(period))[1]
    assert ("아직 오지 않은 사건" in html) == bool(pending)


def test_delisted_asset_is_not_called_pending(db):
    """상장폐지 종목의 빈 사건은 '아직'이 아니라 '끊겨'로 적는다"""
    for symbol in ("003410.KS", "000060.KS"):
        html = get("/asset/" + quote(symbol))[1]
        assert "가격이 끊겨 값이 없는 사건" in html and "아직 값이 없는 사건" not in html
    assert "아직 값이 없는 사건" in get("/asset/%5EGSPC?period=D%2B365")[1]


def test_rankings_are_sorted_and_linked(db):
    ranks = cv.shock_rankings(cv.macro_events(db))
    lows = [r["path"]["low_pct"] for r in ranks["deepest"]]
    assert lows == sorted(lows) and len(lows) == cv.RANK_SIZE
    assert all(r["kospi"]["low_pct"] < r["sp"]["low_pct"] for r in ranks["kospi_deeper"])


def test_ipo_table_uses_representative_symbol(db):
    ipo = cv.ipo_table(db)
    assert len(ipo["rows"]) == db.query(Event).filter(Event.category == "listing_event").count()
    for r in ipo["rows"]:
        assert r["cells"]["D0"].base_kind == "ipo_price"
        assert r["cells"]["D+30"].base_kind == "listing_close"


# ── 검색·정렬 ──────────────────────────────────────────────

@pytest.mark.parametrize("query,expected", [
    ("9/11", "A04"), ("9.11", "A04"), ("9·11", "A04"), ("911", "A04"), ("B05", "B05"), ("b05", "B05"),
    ("글로벌금융위기", "B05"), ("5.18", "M001"), ("covid", "C02")])
def test_search_aliases(db, query, expected):
    found = [e.id for e in db.query(Event) if event_list.matches(e, query)]
    assert expected in found


def test_search_by_type_name_and_no_match(db):
    status, html = get("/?q=" + quote("전쟁/군사"))
    war = db.query(Event).filter(Event.category == "war").count()
    assert status == 200 and html.count('class="event-link"') >= war
    assert not event_list.matches(db.get(Event, "A04"), "%")
    assert "해당하는 사건이 없습니다" in get("/?q=" + quote("없는사건이름"))[1]


def test_shock_sort_order(db):
    events = db.query(Event).filter(Event.scale == "macro").all()
    metrics = event_list.attach_metrics(db, events)
    lows = [metrics[e.id]["path"]["low_pct"] for e in event_list.sort_events(events, "shock", metrics)]
    assert lows == sorted(lows)


def test_index_query_count_does_not_grow_with_events():
    """목록 쿼리 수는 사건 1건일 때와 57건일 때가 같아야 한다"""
    counter = []
    listener = lambda *args: counter.append(1)
    get("/")  # 종가 캐시를 먼저 채운다
    sa_event.listen(engine, "before_cursor_execute", listener)
    try:
        get("/?q=B05")
        one = len(counter)
        counter.clear()
        get("/")
        everything = len(counter)
    finally:
        sa_event.remove(engine, "before_cursor_execute", listener)
    assert one == everything <= 8


# ── 화면 렌더 ──────────────────────────────────────────────

@pytest.mark.parametrize("period", cv.VIEW_PERIODS)
def test_insights_renders(period):
    status, html = get("/insights?period=" + quote(period))
    assert status == 200
    for text in ("한눈에 보는 패턴", "우연 기대치", "평소", "표본 부족", "공모가", "본편 데이터 기준일"):
        assert text in html
    assert "None" not in re.sub(r"<style>.*?</style>", "", html, flags=re.S)


@pytest.mark.parametrize("period", cv.VIEW_PERIODS)
def test_significant_totals_show_usual_rate(db, period):
    """'전체' 열에서 유의하다고 적은 자산에는 평소 상승 비율과 평소 기준 p가 항상 함께 나온다"""
    totals = cv.observe(cv.pattern_table(db, period), period)["totals"]
    html = get("/insights?period=" + quote(period))[1]
    assert "오를 확률이 50%일 때" in html and "평소 상승 비율을 기준으로 검정하면" in html
    for c in totals["flagged"]:
        line = f"{c['n']}건 중 {c['up']}건 상승({c['up'] / c['n'] * 100:.0f}%), 평소 {c['base_rate'] * 100:.0f}%"
        assert line in html and f"평소 기준 {cv.p_text(c['p_base'])}".replace("<", "&lt;") in html
    assert ("평소와 통계로 구별되지 않는다" in html) == (not totals["base_hits"])


def test_every_asset_page_renders(db):
    """98개 자산 전부: URL 인코딩한 심볼로 열리고, 레버리지·인버스는 주의 문구가 있다"""
    assert get("/assets")[0] == 200
    for a in db.query(Asset).all():
        status, html = get("/asset/" + quote(a.symbol, safe="") + "?period=D%2B365&sort=value")
        assert status == 200 and a.name_ko.replace("&", "&amp;") in html, a.symbol
        assert ("날마다 다시 맞추기" in html) == (a.asset_class == "etf_kr_inverse")
        assert not re.search(r"\bnan(%|bp|pt)?\b", html)


def test_asset_page_accepts_raw_symbol_and_404():
    assert get("/asset/^GSPC")[0] == 200 and get("/asset/CL=F")[0] == 200
    status, html = get("/asset/" + quote("<script>x"))
    assert status == 404 and "찾을 수 없습니다" in html and "<script>x" not in html


def test_heatmap_headers_summary_and_groups():
    status, html = get("/heatmap?sort=category&scale=macro")
    assert status == 200
    assert 'title="S&amp;P 500 · ^GSPC"' in html and "중앙값" in html and "상승 건수" in html
    assert html.count('class="hm-group"') == 5
    assert "hm-group" not in re.sub(r"<style>.*?</style>", "", get("/heatmap")[1], flags=re.S)


# ── 노트 ──────────────────────────────────────────────────

def test_note_keeps_author_part(tmp_path):
    path = tmp_path / "n.md"
    assert write_note(path, "수치1\n") is False
    path.write_text(path.read_text(encoding="utf-8") + "저자 글", encoding="utf-8")
    assert write_note(path, "수치2\n") is True
    text = path.read_text(encoding="utf-8")
    assert text.startswith("수치2") and text.endswith("저자 글") and text.count(AUTHOR_MARKER) == 1 and "수치1" not in text
