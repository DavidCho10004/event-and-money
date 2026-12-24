"""
가설 검증 공통 부품: 판정 규칙, 결과 묶음, 데이터 조회, 두 집단 신뢰구간.

판정 라벨 4종 (모든 가설에 같은 규칙)
  '사례만'     비교 집단 중 하나라도 5건 미만 — 검정 결과와 무관하게 이 라벨
  '지지'       가설이 말한 방향이고 p < 0.05
  '기각'       가설과 반대 방향이고 p < 0.05
  '판별 불가'  p ≥ 0.05 (효과가 없다는 뜻이 아니라, 이 표본으로는 가를 수 없다는 뜻)
"""
import json
import random
from statistics import median

from backend.models import Event, Return
from backend.services.stats import SEED

SPX, KOSPI, KOSDAQ, OIL = "^GSPC", "^KS11", "^KQ11", "CL=F"

ALPHA = 0.05
MIN_GROUP = 5   # 한 집단이 이보다 작으면 '사례만'
N_TESTS = 8     # 화면에 함께 내는 가설 수 (h1~h5, m1~m3)

SUPPORT, REJECT, UNCLEAR, CASES = "지지", "기각", "판별 불가", "사례만"

# 화면 범례 — (라벨, 뜻)
LABELS = [
    (SUPPORT, f"가설이 말한 방향이고 p<{ALPHA}"),
    (REJECT, f"가설과 반대 방향이고 p<{ALPHA}"),
    (UNCLEAR, f"p≥{ALPHA}. 효과가 없다는 뜻이 아니라 이 표본으로는 가를 수 없다는 뜻"),
    (CASES, f"비교 집단 중 하나라도 {MIN_GROUP}건 미만. 검정 결과와 무관하게 사례로만 읽는다"),
]


def judge(direction, p, group_sizes):
    """판정 라벨. direction > 0 이면 가설이 말한 방향, < 0 이면 반대 방향"""
    if min(group_sizes) < MIN_GROUP:
        return CASES
    if p is None or p >= ALPHA or direction == 0:
        return UNCLEAR
    return SUPPORT if direction > 0 else REJECT


def rule_line(verdict, p, group_sizes):
    """이 판정이 나온 이유 한 줄 (카드에 표시)"""
    if verdict == CASES:
        return f"가장 작은 집단이 {min(group_sizes)}건으로 {MIN_GROUP}건보다 적다 → {CASES}"
    if verdict == UNCLEAR:
        return f"p가 {ALPHA} 이상 → {UNCLEAR}(효과가 없다는 뜻은 아니다)"
    side = "가설이 말한 방향" if verdict == SUPPORT else "가설과 반대 방향"
    corrected = "도 통과" if p < ALPHA / N_TESTS else "은 넘지 못함"
    return f"{side}이고 p가 {ALPHA} 미만 → {verdict} · {N_TESTS}개를 함께 본 보정 기준(p<{ALPHA / N_TESTS:.5f}){corrected}"


def close_pairs(events, days):
    """기준일 간격이 days일 이하인 이웃 사건 쌍 — 같은 가격 구간을 두 번 세는 표본을 드러낸다"""
    ordered = sorted(events, key=lambda e: e.anchor)
    return [(a, b) for i, a in enumerate(ordered) for b in ordered[i + 1:] if (b.anchor - a.anchor).days <= days]


def overlap_note(events, days):
    """겹치는 표본 안내 문장. 겹침이 없으면 None"""
    pairs = close_pairs(events, days)
    if not pairs:
        return None
    detail = ", ".join(f"{a.id}·{b.id}({(b.anchor - a.anchor).days}일 간격)" for a, b in pairs)
    return f"기준일이 {days}일 안에 붙어 있어 같은 가격 구간을 함께 쓰는 쌍이 {len(pairs)}개 있다: {detail}."


def family_note():
    """8개를 함께 검정할 때의 우연 확률과 보정 기준 (화면 상단·문서용)"""
    return {"n_tests": N_TESTS, "alpha": ALPHA,
            "any_false_pct": (1 - (1 - ALPHA) ** N_TESTS) * 100, "bonferroni": ALPHA / N_TESTS}


def boot_diff_ci(a, b, stat=median, iters=5000, level=0.95):
    """두 집단 통계량 차이 stat(a) − stat(b) 의 부트스트랩 백분위 신뢰구간. 한쪽이 3건 미만이면 None.

    stats.boot_ci 는 한 집단용이라, 같은 시드·같은 백분위 규칙으로 집단별 재표집만 추가했다.
    """
    if len(a) < 3 or len(b) < 3:
        return None
    rng = random.Random(SEED)
    values = sorted(stat(rng.choices(a, k=len(a))) - stat(rng.choices(b, k=len(b))) for _ in range(iters))
    cut = (1 - level) / 2
    return values[int(cut * iters)], values[min(iters - 1, int((1 - cut) * iters))]


# ── 데이터 조회 ──────────────────────────────────────────────

def load_events(db, scale):
    """해당 규모(macro|micro)의 사건을 기준일(anchor) 순으로"""
    return sorted(db.query(Event).filter(Event.scale == scale).all(), key=lambda e: (e.anchor, e.id))


def load_returns(db, symbols):
    """(사건 id, 심볼, 시점) → Return 행. % 단위만"""
    rows = db.query(Return).filter(Return.symbol.in_(symbols), Return.unit == "pct").all()
    return {(r.event_id, r.symbol, r.period): r for r in rows}


def ret(matrix, event_id, symbol, period):
    """수익률(%) 값. 없으면 None"""
    row = matrix.get((event_id, symbol, period))
    return float(row.return_pct) if row is not None and row.return_pct is not None else None


def with_tag(events, tag):
    """hyp_tags(JSON 목록)에 tag가 있는 사건만"""
    return [e for e in events if tag in json.loads(e.hyp_tags or "[]")]


def lead_symbol(event):
    """직접영향 목록의 첫 종목 = 대표 종목. 없으면 None"""
    return (json.loads(event.affected_entities or "[]") or [None])[0]


# ── 표기 ─────────────────────────────────────────────────────

def fmt_p(p):
    """p값 표기"""
    if p is None:
        return "검정 안 함"
    return "p<0.001" if p < 0.001 else f"p={p:.3f}"


def fmt_ci(ci, spec="+.1f", unit=""):
    """신뢰구간 표기 '−1.2% ~ +3.4%'. 없으면 '계산 불가'"""
    if ci is None:
        return "계산 불가(표본 부족)"
    return f"{ci[0]:{spec}}{unit} ~ {ci[1]:{spec}}{unit}"


def case_row(event, **values):
    """근거 표 한 줄 — 사건 식별 정보 + 값"""
    return {"id": event.id, "name": event.name_ko, "year": event.anchor.year, **values}


def sens(label, n_text, effect_text, p, verdict):
    """민감도(정의를 바꾼 경우) 한 줄"""
    return {"label": label, "n_text": str(n_text), "effect_text": effect_text, "p": p, "p_text": fmt_p(p), "verdict": verdict}


def result(**fields):
    """가설 결과 dict. 필수 키가 빠지면 바로 실패하게 한다. 결론은 headline_ko(답) + evidence_ko(근거 수치)"""
    required = ("id", "title", "question", "definition", "n", "n_text", "groups", "excluded", "effect", "effect_label",
                "effect_text", "ci", "ci_text", "p", "test", "verdict", "headline_ko", "evidence_ko", "limits_ko",
                "sensitivity", "columns", "rows")
    missing = [k for k in required if k not in fields]
    if missing:
        raise KeyError(f"가설 결과에 필수 항목 없음: {missing}")
    # 제외 사건을 사유별로 묶어 화면에 쓴다
    groups = {}
    for event_id, reason in fields["excluded"]:
        groups.setdefault(reason, []).append(event_id)
    same, total = sum(s["verdict"] == fields["verdict"] for s in fields["sensitivity"]), len(fields["sensitivity"])
    if fields["verdict"] == CASES and same == total:
        # '사례만'은 표본 수로 정해지므로 정의를 바꿔도 그대로인 것이 당연하다 — 결과가 튼튼하다는 말로 읽히지 않게 쓴다
        sens_title = f"정의를 바꿔 본 결과 ({total}가지, 표본이 작아 모두 {CASES})"
    elif same == total:
        sens_title = f"정의를 바꿔도 같은 판정 ({total}가지 확인)"
    else:
        sens_title = f"정의를 바꾸면 {total}가지 중 {same}가지만 같은 판정"
    if fields.get("sens_note"):
        sens_title += f" — {fields['sens_note']}"
    limits = [x for x in fields["limits_ko"] if x]
    return {**fields, "conclusion_ko": f"{fields['headline_ko']}. {fields['evidence_ko']}", "limits_ko": limits, "p_text": fmt_p(fields["p"]),
            "rule_ko": rule_line(fields["verdict"], fields["p"], fields["groups"]), "excluded_groups": groups,
            "sens_same": same, "sens_title": sens_title, "extra": fields.get("extra", [])}
