"""가설 검증 테스트 — 판정 규칙, 태그 기반 표본 선택, 시차 계산(합성 데이터), 현재 DB에서의 필수 키

실행: python -m pytest tests/test_hypothesis.py -v
"""
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.services.hypotheses import common, macro, micro, oil_lag
from backend.services.hypotheses.common import CASES, REJECT, SUPPORT, UNCLEAR


# ── 판정 규칙 ────────────────────────────────────────────────

@pytest.mark.parametrize("direction, p, groups, expected", [
    (+1, 0.01, [10], SUPPORT),
    (-1, 0.01, [10], REJECT),
    (+1, 0.05, [10], UNCLEAR),        # 경계값 0.05는 '미만'이 아니다
    (-1, 0.80, [10, 20], UNCLEAR),
    (+1, None, [10], UNCLEAR),        # 검정을 못 했으면 판별 불가
    (+1, 0.0001, [4], CASES),         # n<5면 p가 아무리 작아도 사례만
    (-1, 0.0001, [30, 4], CASES),     # 한 집단만 작아도 사례만
    (+1, 0.01, [5, 5], SUPPORT),      # 딱 5건은 판정한다
])
def test_judge_branches(direction, p, groups, expected):
    assert common.judge(direction, p, groups) == expected


def test_rule_line_matches_verdict_and_bonferroni():
    assert "3건" in common.rule_line(CASES, 0.5, [3, 20])
    assert "도 통과" in common.rule_line(SUPPORT, 0.001, [10])
    assert "넘지 못함" in common.rule_line(REJECT, 0.03, [10])


def test_family_note_is_computed_from_test_count():
    note = common.family_note()
    assert note["any_false_pct"] == pytest.approx((1 - 0.95 ** 8) * 100)
    assert note["bonferroni"] == pytest.approx(0.00625)


def test_result_requires_every_key():
    with pytest.raises(KeyError):
        common.result(id="x", title="t")


def test_boot_diff_ci_reproducible_and_small_sample():
    a, b = [1, 2, 3, 4, 5], [11, 12, 13, 14, 15]
    lo, hi = common.boot_diff_ci(a, b)
    assert lo <= -10 <= hi and (lo, hi) == common.boot_diff_ci(a, b)
    assert common.boot_diff_ci([1, 2], b) is None


# ── 표본 선택 ────────────────────────────────────────────────

def _event(event_id, day, **fields):
    """anchor만 있으면 되는 합성 사건"""
    base = {"name_ko": event_id, "sub_type": None, "hyp_tags": None, "affected_entities": None, "category": "policy"}
    return SimpleNamespace(id=event_id, anchor=day, **{**base, **fields})


def test_with_tag_uses_db_tags_only():
    events = [_event("M1", date(2020, 1, 1), hyp_tags='["m2"]'), _event("M2", date(2020, 1, 2), hyp_tags='["m2_control"]'),
              _event("M3", date(2020, 1, 3)), _event("M4", date(2020, 1, 4), hyp_tags='["m1", "m2"]')]
    assert [e.id for e in common.with_tag(events, "m2")] == ["M1", "M4"]  # 'm2_control'이 섞이지 않는다


def test_neighbor_pairs_are_time_ordered_and_adjacent():
    events = [_event("C", date(2010, 1, 1), sub_type="war"), _event("A", date(1990, 1, 1), sub_type="war"),
              _event("B", date(2000, 1, 1), sub_type="war"), _event("X", date(2005, 1, 1), sub_type="solo")]
    assert [(a.id, b.id) for a, b in macro.neighbor_pairs(events)] == [("A", "B"), ("B", "C")]


def test_market_of_kosdaq_stock():
    asset = lambda **k: SimpleNamespace(**{"yahoo_symbol": None, "description": None, **k})
    assert micro.market_of(asset(yahoo_symbol="086520.KQ")) == "^KQ11"
    assert micro.market_of(asset(yahoo_symbol="293490.KS", description="코스닥 상장, 카카오 자회사")) == "^KQ11"
    assert micro.market_of(asset(yahoo_symbol="005930.KS", description="삼성그룹")) == "^KS11"


def test_close_pairs_reports_overlap():
    events = [_event("A", date(2010, 4, 20)), _event("B", date(2010, 4, 23)), _event("C", date(2011, 1, 1))]
    assert [(a.id, b.id) for a, b in common.close_pairs(events, 30)] == [("A", "B")]
    assert common.overlap_note(events[1:], 30) is None


# ── 유가·주가 정렬과 시차 ──────────────────────────────────────

ANCHOR = date(2020, 3, 2)


def _series(values, start=ANCHOR - timedelta(days=1), skip=()):
    """하루 간격 가격열. skip 위치의 날은 휴장으로 뺀다"""
    kept = [(start + timedelta(days=i), float(v)) for i, v in enumerate(values) if i not in skip]
    return tuple(d for d, _ in kept), tuple(v for _, v in kept)


def test_aligned_returns_use_common_days_only():
    oil, spx = _series([100, 110, 121, 133.1]), _series([100, 90, 81, 72.9], skip=(2,))
    pairs, dropped = oil_lag.aligned_returns(oil, spx, ANCHOR, after=10)
    # 주가가 쉰 셋째 날은 유가도 버리고, 둘째 날 → 넷째 날 수익률을 같은 기간으로 잰다
    assert [round(p[1], 6) for p in pairs] == [10.0, 21.0]
    assert [round(p[2], 6) for p in pairs] == [-10.0, -19.0]
    assert dropped == 0


def test_aligned_returns_drop_negative_oil():
    oil, spx = _series([20, 18, -37, 10, 11]), _series([100, 101, 102, 103, 104])
    pairs, dropped = oil_lag.aligned_returns(oil, spx, ANCHOR, after=10)
    assert dropped == 2 and len(pairs) == 2  # −37로 들어가는 날과 나오는 날


def test_aligned_returns_need_prior_close():
    oil, spx = _series([20, 21], start=ANCHOR), _series([100, 101], start=ANCHOR)
    assert oil_lag.aligned_returns(oil, spx, ANCHOR)[0] == []


def test_lag_sign_means_oil_first():
    oil = [1, -2, 3, -1, 2, -3, 1, 4, -2, 1, -1, 2, 3, -4, 1, 2]
    spx = [0, 0] + oil[:-2]  # 주가가 유가를 이틀 뒤 따라간다
    lags = oil_lag.lag_correlations([(None, o, s) for o, s in zip(oil, spx)], max_lag=4)
    assert max(lags, key=lambda k: abs(lags[k])) == 2 and lags[2] == pytest.approx(1.0)


def test_h5_sign_result_ignores_ties():
    k, n, p, verdict = macro._sign_result([1.0, -2.0, 0.0, 3.0])
    assert (k, n, verdict) == (2, 3, CASES)


# ── 블로그 숫자 검사기 ─────────────────────────────────────────

def test_blog_checker_catches_wrong_numbers(tmp_path):
    from backend.services.event_metrics import event_path
    from scripts.check_blog_numbers import main
    lehman = _event("B05", date(2008, 9, 15))
    low = event_path(lehman, "^GSPC", 30)["low_pct"]
    page = tmp_path / "post.md"

    def write(value):
        page.write_text(f"| 사건 | S&P 500 30일 최저 |\n|---|---|\n| B05 리먼 | **{value:+.1f}%** |\n", encoding="utf-8")

    write(low)
    assert main([str(page)]) == 0
    write(low + 0.2)
    assert main([str(page)]) == 1
    page.write_text("표 없음", encoding="utf-8")
    assert main([str(page)]) == 1  # 검사할 표가 없으면 통과로 치지 않는다


BLOG_SAMPLE = """# 제목

> **정정 기록**
> 옛 글은 2.2배라고 썼다.

반대로 움직인 날은 156거래일 중 97일(62%)이다.

크게 움직인 2일을 모두 뽑으면 이렇다.

| 날짜 | 방향 |
|---|---|
| 2026-03-06 | 반대 |
| 2026-04-17 | 반대 |
"""
BLOG_FACTS = {"texts": ["156거래일 중 97일(62%)", "크게 움직인 2일을"], "lists": [("모두 뽑으면", ["2026-03-06", "2026-04-17"])]}


@pytest.mark.parametrize("before, after, expected", [
    ("", "", None),                                       # 그대로면 통과. '정정 기록'의 2.2배는 묻지 않는다
    ("97일", "99일", "156거래일 중 99일"),                  # 본문 통계가 계산과 다름
    ("| 2026-04-17 | 반대 |\n", "", "목록이 다름"),        # '모두 뽑으면'인데 하루가 빠짐
    ("이렇다.", "이렇다. 평균은 +1.7%다.", "+1.7%"),        # 근거를 등록하지 않은 숫자
])
def test_blog_body_facts(before, after, expected):
    from scripts.check_blog_numbers import check_facts
    _, errors = check_facts(BLOG_SAMPLE.replace(before, after) if before else BLOG_SAMPLE, BLOG_FACTS, {})
    assert not errors if expected is None else any(expected in message for _, message in errors)


def test_registered_blog_posts_have_fact_lists(results):
    """001~003의 대조 목록이 현재 DB에서 오류 없이 만들어진다 (글과의 대조는 check_blog_numbers.py가 한다)"""
    from backend.db.database import SessionLocal
    from scripts.blog_facts import FACTS
    with SessionLocal() as db:
        for key, build in FACTS.items():
            facts = build(results, db)
            assert facts["texts"] and all(ids for _, ids in facts["lists"]), key


# ── 현재 DB ─────────────────────────────────────────────────

@pytest.fixture(scope="module")
def results():
    from backend.db.database import SessionLocal
    from backend.services.hypothesis import compute_all
    with SessionLocal() as db:
        yield compute_all(db)


REQUIRED = ("question", "definition", "n", "excluded", "effect", "ci", "p", "verdict", "conclusion_ko", "limits_ko",
            "sensitivity", "rows")


def test_all_hypotheses_have_required_keys(results):
    assert list(results["by_id"]) == ["h1", "h2", "h3", "h4", "h5", "m1", "m2", "m3"]
    for h in results["items"]:
        assert all(k in h for k in REQUIRED), h["id"]
        assert h["verdict"] in (SUPPORT, REJECT, UNCLEAR, CASES)
        assert h["rows"] and h["sensitivity"] and h["conclusion_ko"] and h["limits_ko"]


def test_m2_discloses_sign_flip(results):
    """평균과 중앙값의 부호가 다르면 화면 한계와 접힌 칸 제목에 드러난다"""
    from statistics import mean, median
    m2 = results["by_id"]["m2"]
    up, ctrl = ([r["d30"] for r in m2["rows"] if r["group_text"] == g] for g in ("따상", "비따상"))
    flipped = (mean(up) - mean(ctrl)) * (median(up) - median(ctrl)) < 0
    assert flipped == any("부호가 뒤집힌다" in line for line in m2["limits_ko"]) == ("부호가 반대" in m2["sens_title"])


def test_small_groups_are_cases_only(results):
    for h in results["items"]:
        assert (min(h["groups"]) < common.MIN_GROUP) == (h["verdict"] == CASES), h["id"]


def test_every_macro_event_is_used_or_excluded(results):
    """h1~h3·h5: 매크로 전 사건이 근거 표 또는 제외 목록에 정확히 한 번 나온다"""
    for key in ("h1", "h2", "h3", "h5"):
        h = results["by_id"][key]
        ids = [r["id"] for r in h["rows"]] + [i for i, _ in h["excluded"]]
        assert len(ids) == len(set(ids)) == results["macro_n"], key


def test_micro_samples_match_tags(results):
    from backend.db.database import SessionLocal
    from backend.models import Event
    with SessionLocal() as db:
        tags = {e.id: json.loads(e.hyp_tags or "[]") for e in db.query(Event).filter(Event.scale == "micro")}
    for key, wanted in (("m1", {"m1"}), ("m2", {"m2", "m2_control"}), ("m3", {"m3"})):
        h = results["by_id"][key]
        shown = {r["id"] for r in h["rows"]} | {i for i, _ in h["excluded"]}
        assert shown == {i for i, t in tags.items() if wanted & set(t)}, key


def test_hypothesis_page_renders(results):
    """화면이 오류 없이 그려지고, 결론 문장이 모두 들어가며, 옛 안내 상자는 없다"""
    from backend.main import templates
    html = templates.get_template("hypothesis.html").render(request=SimpleNamespace(url=SimpleNamespace(path="/hypothesis")), r=results)
    assert "재검증 중" not in html and "사전등록" in html
    for h in results["items"]:
        assert f'id="{h["id"]}"' in html and h["rule_ko"].split("(")[0] in html.replace("&lt;", "<")
