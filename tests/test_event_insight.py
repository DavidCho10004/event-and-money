"""
사건 결론 문장(event_insight)·표(event_view)·화면·노트 생성 테스트

실행: python -m pytest tests/test_event_insight.py -q

httpx가 없어 TestClient 대신 ASGI 앱을 직접 호출한다(_get). DB는 읽기만 한다.
"""
import asyncio
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend import main
from backend.db.database import SessionLocal
from backend.models import Asset, Event
from backend.services import event_insight as ei
from backend.services import event_view as ev
from backend.services.event_metrics import event_path, load_closes
from backend.services.event_text import DEEPER_GAP, describe_first_days, describe_path, josa
from scripts import generate_event_notes as notes

with SessionLocal() as _db:
    ALL_IDS = [i for (i,) in _db.query(Event.id).order_by(Event.id)]
SUMMARIES = {e["id"]: e["summary"] for e in json.loads((ROOT / "data" / "events.json").read_text(encoding="utf-8"))
             if e.get("summary")}
# 권유·단정으로 읽히는 표현
ADVICE = ("매수 전략", "분할 매수", "팔면", "속지 마", "확인하라", "사라'", "최악의 선택", "공식", "유효.", "매수 기회", "신호이다")


@pytest.fixture(scope="module")
def db():
    """읽기 전용으로 쓰는 세션"""
    with SessionLocal() as session:
        yield session


def _event(db, event_id):
    return db.query(Event).filter(Event.id == event_id).one()


def _get(path):
    """ASGI 앱에 GET 요청 → (상태 코드, 헤더 dict, 본문 bytes)"""
    raw_path, _, query = path.partition("?")
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
             "path": raw_path, "raw_path": raw_path.encode(), "query_string": query.encode(), "root_path": "",
             "headers": [(b"host", b"testserver")], "client": ("test", 1), "server": ("testserver", 80)}
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    asyncio.run(main.app(scope, receive, send))
    start = next(m for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], {k.decode(): v.decode() for k, v in start["headers"]}, body


# ── 57건 전수 ─────────────────────────────────────────────

def test_event_count():
    """매크로 30건 + 마이크로 27건"""
    assert len(ALL_IDS) == 57


@pytest.mark.parametrize("event_id", ALL_IDS)
def test_insight_builds_clean_sentences(db, event_id):
    """모든 사건에서 문장이 완성되고 None·nan·빈 값·권유 표현이 새지 않는다"""
    insight = ei.build_insight(db, _event(db, event_id))
    texts = [insight["headline"], insight["peers"]["text"], *insight["notes"]]
    texts += [r[k] for c in insight["facts"]["cards"] for r in c["rows"] for k in ("name", "text", "note")]
    for text in texts:
        assert not re.search(r"\bNone\b|\bnan\b|\binf\b", text), text
        assert not any(word in text for word in ADVICE), text
    assert 1 <= len(insight["sentences"]) <= 2
    assert all(s.endswith("다.") for s in insight["sentences"])
    assert "%" in insight["headline"] or "미확보" in insight["headline"]
    assert [c["key"] for c in insight["facts"]["cards"]] == ["day0", "low30", "recover", "year"]
    assert all(r["text"] for c in insight["facts"]["cards"] for r in c["rows"])


@pytest.mark.parametrize("event_id", ALL_IDS)
def test_headline_mentions_deeper_one_year_low(db, event_id):
    """30일 뒤 더 깊어진 사건은 1년 최저를 반드시 함께 말한다 ('며칠 만에 회복'만 남지 않게)"""
    event = _event(db, event_id)
    headline = ei.build_insight(db, event)["headline"]
    symbols = (ei.US, ei.KR) if event.scale != "micro" else (ei.lead_symbol(event),)
    for symbol in symbols:
        p30, p365 = event_path(event, symbol, 30), event_path(event, symbol, 365)
        if p30 and p365["low_pct"] < 0 and p30["low_pct"] - p365["low_pct"] >= DEEPER_GAP:
            assert ei.low_text(p365) in headline


@pytest.mark.parametrize("event_id", ALL_IDS)
def test_event_page_renders(db, event_id):
    """상세 페이지 200, og:description은 결론 문장"""
    event = _event(db, event_id)
    status, _, body = _get(f"/event/{event.slug}")
    html = body.decode()
    assert status == 200
    first = ei.build_insight(db, event)["sentences"][0].replace("&", "&amp;")
    assert f'<meta property="og:description" content="{first}' in html
    assert "초과수익률 (CAR)" not in html and "직관 가중치" not in html
    if event.scale == "micro":
        assert "저자 정성 판단(측정값 아님)" in html
    if event_id in SUMMARIES:
        assert "저자 검토 전" in html


# ── 알려진 값 (원시 가격에서 다시 계산) ───────────────────

def _change(symbol, base_day, end_day):
    dates, closes, _ = load_closes(symbol)
    return (closes[dates.index(end_day)] / closes[dates.index(base_day)] - 1) * 100


def test_sept11_headline_matches_raw_prices(db):
    """9/11: 재개 첫날·30일 최저·1년 최저가 원시 종가에서 바로 계산한 값과 같다"""
    headline = ei.build_insight(db, _event(db, "A04"))["headline"]
    base = date(2001, 9, 10)
    for day in (date(2001, 9, 17), date(2001, 9, 21), date(2002, 7, 23)):
        assert f"{_change('^GSPC', base, day):+.1f}%" in headline
    assert f"다음 거래일까지 {_change('^KS11', base, date(2001, 9, 12)):+.1f}%" in headline  # 한국은 D+1이 첫 반응
    assert "사건 30일 뒤" in headline


# ── 문장 분기 ─────────────────────────────────────────────

ANCHOR = date(2020, 1, 1)


def _path(low, day, status="recovered", recover=None, complete=True):
    """합성 경로 (문장 분기 확인용)"""
    return {"low_pct": low, "low_date": ANCHOR + timedelta(days=day), "days_to_low": day, "status": status,
            "recover_date": ANCHOR + timedelta(days=recover) if recover else None, "days_to_recover": recover,
            "complete": complete, "data_end": ANCHOR + timedelta(days=400 if complete else 12), "base_kind": "prev_close"}


def test_path_no_loss():
    """하락이 없던 사건: '회복'이라는 말을 쓰지 않는다"""
    p = _path(0.4, 1, "no_loss")
    text = describe_path(p, p, ANCHOR, d30=3.2)
    assert text == "30일 동안 사건 전 종가 아래로 마감한 날이 없었고 30일째는 +3.2%였다"


def test_path_not_recovered():
    """미회복: 데이터 마지막 날을 밝힌다"""
    p = _path(-8.0, 20, "not_recovered")
    text = describe_path(p, _path(-20.0, 200, "not_recovered"), ANCHOR)
    assert "회복하지 못했다" in text and str(p["data_end"]) in text and "1년 안 최저는 -20.0%(D+200)" in text


def test_path_window_not_finished():
    """30일이 지나지 않은 사건: 최저점이 확정되지 않았다고 말한다"""
    p = _path(-3.0, 5, "not_recovered", complete=False)
    text = describe_path(p, p, ANCHOR)
    assert "지금까지 최저는 -3.0%(D+5)" in text and "아직 정해지지 않았다" in text


def test_path_recovered_then_deeper_and_day_one_low():
    """회복 뒤 더 내린 경우와, 첫날이 최저점인 경우"""
    text = describe_path(_path(-5.0, 4, recover=9), _path(-15.0, 200, recover=500), ANCHOR)
    assert text == "30일 안 최저 -5.0%(D+4)까지 내렸다가 사건 9일 뒤 사건 전 종가를 회복했지만, 1년 안에는 -15.0%(D+200)까지 내려갔다"
    p = _path(-20.5, 0, recover=367)
    assert describe_path(p, p, ANCHOR) == "첫날이 30일 안 최저였고 사건 367일(약 1.0년) 뒤 사건 전 종가를 회복했다"


def test_real_event_branches(db):
    """실제 사건에서 하락 없음·미회복·공모주 분기"""
    head = {i: ei.build_insight(db, _event(db, i))["headline"] for i in ("A02", "M003", "M020", "M026", "C02", "A01")}
    assert "아래로 마감한 날이 없었고" in head["A02"]
    assert "회복하지 못했다" in head["M003"]
    assert head["M020"].startswith("하이브는 공모가 135,000원 대비 +91.1%인 258,000원에 첫날을 마쳤다.")
    assert "상장 173일 뒤 첫날 종가를 회복했다" in head["M020"]
    assert "30일째는 +272.4%" in head["M026"]
    assert head["C02"].startswith("충격 개시일(2020-02-20) 기준으로")
    assert "KOSPI는 가격 자료가 1997-07-01부터 있어 이 사건의 값이 미확보다." in head["A01"]


def _fake(**fields):
    """DB에 없는 사건 (분기 확인용)"""
    base = {"id": "X", "scale": "macro", "category": "war", "shock_date": None, "affected_entities": None,
            "comparable_universe": None, "date_basis": None}
    event = SimpleNamespace(**{**base, **fields})
    event.anchor = event.event_date
    return event


def test_recent_future_and_missing_events():
    """창이 끝나지 않은 사건 / 데이터 이후의 사건 / 데이터 이전의 사건"""
    last = load_closes("^GSPC")[0][-1]
    names = {"^GSPC": "S&P 500", "^KS11": "KOSPI"}
    recent = " ".join(ei.headline_sentences(_fake(event_date=last - timedelta(days=9)), {}, names))
    assert "아직 정해지지 않았다" in recent and "None" not in recent
    future = " ".join(ei.headline_sentences(_fake(event_date=last + timedelta(days=30)), {}, names))
    assert future.count("아직 없다") == 2
    old = " ".join(ei.headline_sentences(_fake(event_date=date(1960, 1, 4)), {}, names))
    assert old.count("미확보") == 2
    facts = ei.build_facts(_fake(event_date=last - timedelta(days=9)), {}, names)
    assert "30일 미경과" in facts["cards"][1]["rows"][0]["note"]
    assert facts["cards"][3]["rows"][0]["text"] == "아직"


def test_listing_without_ipo_price(db):
    """공모가가 없는 상장 사건은 숫자를 지어내지 않는다"""
    event = _event(db, "M020")
    rows = ei.load_rows(db, "M020")
    rows["352820.KS"].pop("D0")
    text = ei.headline_sentences(event, rows, {"352820.KS": "하이브"})[0]
    assert text == "하이브는 공모가 또는 첫날 종가가 미확보다."


def test_first_days_rule_and_josa():
    """KOSPI는 D+1을 항상, 그 외는 뚜렷하게 다를 때만. 조사는 받침에 맞춘다"""
    def row(value, day):
        return SimpleNamespace(return_pct=value, date_end=ANCHOR + timedelta(days=day))
    calm = {"D0": row(-1.0, 0), "D+1": row(-1.5, 1)}
    assert describe_first_days(calm, ANCHOR) == "당일 -1.0%"
    assert describe_first_days(calm, ANCHOR, always_next=True) == "당일 -1.0%, 다음 거래일까지 -1.5%"
    assert describe_first_days({"D0": row(0.7, 0), "D+1": row(-4.2, 1)}, ANCHOR) == "당일 +0.7%, 다음 거래일까지 -4.2%"
    weekend = {"D0": row(-2.0, 2), "D+1": row(-2.0, 2)}
    assert describe_first_days(weekend, ANCHOR, always_next=True) == "첫 거래일(1/3) -2.0%"
    assert [josa(w, "은", "는") for w in ("S&P 500", "KOSPI", "LG화학", "카카오", "SK")] == \
        ["S&P 500은", "KOSPI는", "LG화학은", "카카오는", "SK는"]


# ── 비교·겹침·움직임 ──────────────────────────────────────

def test_peers_rank_and_small_sample(db):
    """4건 이상이면 순위·중앙값이 다시 계산한 값과 같고, 미만이면 순위를 말하지 않는다"""
    events = db.query(Event).filter(Event.category == "war").all()
    lows = {e.id: event_path(e, ei.US, 30)["low_pct"] for e in events}
    peers = ei.build_insight(db, _event(db, "A04"))["peers"]
    assert peers["n"] == len(lows) == 8
    assert peers["rank"] == sorted(lows.values()).index(lows["A04"]) + 1
    assert peers["median"] == pytest.approx(median(lows.values()))
    small = ei.build_insight(db, _event(db, "M002"))["peers"]
    assert small["n"] < ei.MIN_PEERS and small["rank"] is None and "번째" not in small["text"]


def test_movers_universe(db):
    """개별주·레버리지/인버스·금리·VIX는 상위·하위 목록에 오르지 않는다"""
    assets = {a.symbol: a for a in db.query(Asset)}
    for event_id in ("A08", "C02", "E05"):
        movers = ei.build_insight(db, _event(db, event_id))["movers"]
        for item in movers["up"] + movers["down"]:
            assert assets[item["symbol"]].asset_class in ei.MOVER_CLASSES
        assert all(m["value"] > 0 for m in movers["up"]) and all(m["value"] < 0 for m in movers["down"])


def test_overlaps(db):
    """이후 365일 안의 매크로 사건 + 같은 종목이 직접영향인 기업 사건"""
    found = {o["id"]: o for o in ei.build_insight(db, _event(db, "M012"))["overlaps"]}
    assert found["M023"]["shared"] == ["035720.KS"]
    assert {"C04", "C03", "D06", "A06"} <= set(found)
    assert all(0 <= o["days"] <= 365 for o in found.values())
    assert ei.build_insight(db, _event(db, "E01"))["overlaps"][0]["in_shock"]  # 그리스 위기가 D+3에 시작


def test_diff_never_mixes_ipo_price(db):
    """공모가 대비 D0는 비교군과 빼지 않고, 나머지는 단순 평균의 차이다"""
    event, rows = _event(db, "M011"), ei.load_rows(db, "M011")
    table = {r["period"]: r for r in ei.diff_table(event, rows)}
    assert table["D0"]["affected"] is None and table["D0"]["diff"] is None
    affected, comparable = ei.entities(event)
    mean = [sum(float(rows[s]["D+30"].return_pct) for s in group) / len(group) for group in (affected, comparable)]
    assert table["D+30"]["diff"] == pytest.approx(mean[0] - mean[1])


def test_missing_reasons(db):
    """빈 칸의 이유: 상장 전 / 아직 / 가격 없음"""
    assert ev.missing_reason(_event(db, "M020"), "352820.KS", "D-7")[:2] == ("prelisting", "상장 전")
    assert ev.missing_reason(_event(db, "A08"), "^GSPC", "D+365")[:2] == ("future", "아직")
    assert ev.missing_reason(_event(db, "M006"), "028260.KS", "D0")[0] == "none"
    assert ev.missing_reason(_event(db, "M017"), "000060.KS", "D+365")[0] == "none"  # 거래 종료
    assert ev.missing_reason(_event(db, "M024"), "241560.KS", "D+1")[0] == "none"    # 상장했지만 자료 없음


# ── 손으로 쓴 해석 문장 ───────────────────────────────────

def test_takeaways_are_observations():
    """37건 모두 권유 표현이 없고 숫자를 담은 관찰문이며, 손입력 주가 라벨이 남아 있지 않다"""
    assert len(SUMMARIES) == 37
    for event_id, summary in SUMMARIES.items():
        assert not any(word in summary["takeaway"] for word in ADVICE), event_id
        assert re.search(r"\d%", summary["takeaway"]), event_id
        assert set(summary["duration"]) <= {"start", "ongoing", "milestones"}, event_id


# ── 화면·API ──────────────────────────────────────────────

def test_other_routes(db):
    """ID → slug 이동, 404, 비교 화면, 경로 차트 API, OG 이미지"""
    status, headers, _ = _get("/event/A04")
    assert status == 301 and headers["location"].endswith("september-11-attacks-2001")
    assert _get("/event/nope")[0] == 404
    for query in ("", "?a=A04", "?a=A04&b=A08", "?a=M020&b=M026&p=D0", "?a=A01&b=M001&sa=%5EVIX&sb=%5ETNX", "?a=zz&b=A04"):
        assert _get(f"/compare{query}")[0] == 200, query
    status, _, body = _get("/og/A04.png")
    assert status == 200 and body.startswith(b"\x89PNG")
    assert _get("/og/nope.png")[0] == 404


def test_timeline_api():
    """매크로는 3개 자산의 1년 경로와 표시점, 마이크로는 직접영향·비교군"""
    data = json.loads(_get("/api/timeline/A04")[2])
    assert [s["symbol"] for s in data["series"]] == ["^GSPC", "^KS11", "CL=F"]
    marks = {m["kind"]: m["date"] for m in data["series"][0]["markers"]}
    assert marks == {"low30": "2001-09-21", "recover": "2001-10-11", "low365": "2002-07-23"}
    assert data["series"][2]["markers"] == []
    assert data["series"][0]["data"][0]["date"] >= "2001-08-12"
    micro = json.loads(_get("/api/timeline/M010")[2])
    assert [s["role"] for s in micro["series"]] == ["affected", "comparable", "comparable"]


def test_compare_shows_gap(db):
    """공통 자산 표의 A−B는 두 수익률의 차이다"""
    rows = [ei.load_rows(db, i) for i in ("A04", "A08")]
    assets = {a.symbol: a for a in db.query(Asset)}
    line = next(x for x in ev.common_assets(*rows, assets, "D+30")["core"] if x["symbol"] == "^GSPC")
    assert line["gap"] == pytest.approx(float(line["a"].return_pct) - float(line["b"].return_pct))
    assert ev.format_gap(line["gap"]) in _get("/compare?a=A04&b=A08")[2].decode()


def test_router_uses_db_dependency():
    """옮긴 라우터도 세션을 직접 만들지 않고 Depends(get_db)만 쓴다 (test_db_session과 같은 규칙)"""
    source = (ROOT / "backend" / "routers" / "events.py").read_text(encoding="utf-8")
    assert "SessionLocal" not in source and "db.close()" not in source
    assert source.count("@router.get(") == source.count("db: Session = Depends(get_db)")
    assert main.CATEGORY_NAMES == ei.CATEGORY_NAMES  # 두 곳의 유형 이름이 어긋나지 않게


# ── 노트 생성: 저자 원고 보존 ─────────────────────────────

def test_note_keeps_author_text_when_slug_changes(tmp_path):
    """slug가 바뀌어도 ID로 옛 파일을 찾아 원고를 옮기고, 서로 다른 원고가 둘이면 지우지 않는다"""
    mine = f"{notes.AUTHOR_MARKER}\n내 원고\n"
    old = tmp_path / "M020_old-name.md"
    old.write_text("# 자동\n" + mine, encoding="utf-8")
    target, kept = notes.write_note(tmp_path, "M020", "new-name", "# 새 자동\n")
    assert kept and not old.exists()
    assert target.read_text(encoding="utf-8") == "# 새 자동\n" + mine

    other = tmp_path / "M020_other.md"
    other.write_text(f"{notes.AUTHOR_MARKER}\n다른 원고\n", encoding="utf-8")
    notes.write_note(tmp_path, "M020", "new-name", "# 또 새로\n")
    assert other.exists() and mine in target.read_text(encoding="utf-8")

    fresh, kept = notes.write_note(tmp_path, "M021", "x", "# 처음\n")
    assert not kept and notes.AUTHOR_MARKER in fresh.read_text(encoding="utf-8")


def test_committed_notes_match_generator(db):
    """저장소의 노트 57건에 자동 관찰 섹션과 현재 결론 문장이 들어 있다"""
    files = sorted((ROOT / "analysis" / "by_event").glob("*.md"))
    assert len(files) == 57
    for path in files:
        text = path.read_text(encoding="utf-8")
        event = _event(db, path.name.split("_")[0])
        assert "## 자동 관찰" in text and notes.AUTHOR_MARKER in text
        assert f"> {ei.build_insight(db, event)['sentences'][0]}" in text
