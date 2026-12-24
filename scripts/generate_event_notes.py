"""
사건별 분석 노트 자동 생성 — DB → analysis/by_event/*.md

용도:
    책 원고·블로그 글의 골격을 자동 생성.
    결론 문장·카드 숫자·같은 유형 비교·겹친 사건·수익률 표는 DB에서 채우고(웹 사건 페이지와 같은 계산),
    해석·내러티브 섹션은 저자가 채울 빈칸으로 남긴다.

실행 (프로젝트 루트에서):
    python scripts/generate_event_notes.py            # 전체 사건
    python scripts/generate_event_notes.py --ids M007,M020   # 특정 사건만

출력: analysis/by_event/<ID>_<slug>.md
데이터 갱신 후 재실행하면 수치 섹션만 갱신됨 (AUTHOR 마커 아래는 보존).
사건 이름이 바뀌어 slug(파일 이름)가 달라져도 ID로 옛 파일을 찾아 저자 원고를 옮겨 온다.
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.db.database import SessionLocal
from backend.models import Asset, Event
from backend.services.event_data import CATEGORY_NAMES, KR, diff_table, is_listing, load_rows
from backend.services.event_insight import build_insight
from backend.services.event_view import build_returns_view, format_gap, price_spans
from backend.services.return_def import (
    DEFINITION_NOTE,
    LAG_NOTE,
    LISTING_NOTE,
    PERIOD_ORDER,
    TIMEZONE_NOTE,
    format_value,
    is_lagged,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "analysis" / "by_event"

# 표 머리글 — 사건일 열 강조
PERIOD_HEADERS = ["**D0 사건일**" if p == "D0" else p for p in PERIOD_ORDER]

AUTHOR_MARKER = "<!-- AUTHOR -->"

AUTHOR_TEMPLATE = """<!-- AUTHOR -->
<!-- 이 마커 아래는 재생성 시 보존됩니다. 자유롭게 집필하세요. -->

## 사건의 전개 (저자 작성)

_(사건이 어떻게 시작되고 확산됐는지, 시장이 어느 시점에 무엇을 반영했는지)_

## 해석 (저자 작성)

_(위 수치가 말하는 것. 예상과 달랐던 부분. 유사 사건과의 비교)_

## 투자자 행동 지침 (저자 작성)

_(이런 사건이 다시 온다면: 무엇을 보고, 무엇을 하지 말아야 하는가)_
"""


def fmt_cell(cell):
    """표 한 칸: 단위별 표기(+1.23% / +112bp / +5.2pt), 휴장으로 날짜가 크게 어긋나면 †, 값이 없으면 이유"""
    row = cell["row"]
    if row is None:
        return cell["missing"][1]
    return format_value(row.return_pct, row.unit) + ("†" if is_lagged(row) else "")


def build_observation(insight):
    """'자동 관찰' 섹션: 결론 문장, 숫자 카드, 같은 유형 비교, 겹친 사건, 주의"""
    lines = ["## 자동 관찰", "", "_DB 값을 규칙으로 조립한 문장이다. 원인 해석은 들어 있지 않다._", ""]
    lines += [f"> {sentence}" for sentence in insight["sentences"]]
    lines += ["", "| 자산 | " + " | ".join(c["label"] for c in insight["facts"]["cards"]) + " |",
              "|---|" + "---|" * len(insight["facts"]["cards"])]
    for i, first in enumerate(insight["facts"]["cards"][0]["rows"]):
        cells = [c["rows"][i] for c in insight["facts"]["cards"]]
        lines.append(f"| {first['name']} | "
                     + " | ".join(f["text"] + (f" ({f['note']})" if f["note"] else "") for f in cells) + " |")
    lines += ["", f"- **기준**: {insight['facts']['base']}", f"- **같은 유형과 비교**: {insight['peers']['text']}"]
    if insight["overlaps"]:
        overlaps = ", ".join(
            f"{o['id']} {o['name']}(D+{o['days']}{', 30일 수치에도 섞임' if o['in_shock'] else ''}"
            f"{', ' + o['relation'] if o['relation'] else ''})" for o in insight["overlaps"])
        lines.append(f"- **겹친 사건**: 1년 수치에는 뒤이어 시작된 {insight['nearby_scope']} {len(insight['overlaps'])}건의 영향이 섞여 있을 수 있다 — {overlaps}")
    else:
        lines.append(f"- **겹친 사건**: 이후 1년 안에 시작된 {insight['nearby_scope']}은 이 앱의 목록에 없다")
    if insight["prior"]:
        prior = ", ".join(f"{o['id']} {o['name']}({-o['days']}일 전{', ' + o['relation'] if o['relation'] else ''})" for o in insight["prior"])
        lines.append(f"- **먼저 시작된 사건**: 이 사건 전 1년 안에 시작된 {insight['nearby_scope']} {len(insight['prior'])}건 — {prior}. "
                     "영향이 이때까지 남아 있었는지는 이 자료로 알 수 없다")
    movers = insight["movers"]
    if movers and (movers["up"] or movers["down"]):
        def listed(items):
            """'은 +5.9%, 금 +3.8%'"""
            return ", ".join(f"{m['name']} {format_value(m['value'], 'pct', 1)}" for m in items) or "없음"
        lines.append(f"- **D+30에 크게 움직인 자산** (지수·원자재·환율·섹터/테마 ETF {movers['n']}개 가운데): "
                     f"오른 쪽 {listed(movers['up'])} / 내린 쪽 {listed(movers['down'])}")
    if insight["reversals"]:
        flips = ", ".join(f"{r['name']} {format_value(r['d7'], 'pct', 1)} → {format_value(r['d180'], 'pct', 1)}"
                          for r in insight["reversals"])
        lines.append(f"- **D+7과 D+180의 방향이 반대인 자산**: {flips}")
    lines += [f"- **주의**: {note}" for note in insight["notes"]]
    return lines + [""]


def build_returns_section(view):
    """핵심 자산 수익률을 소제목(자산군 또는 직접영향·비교군·시장)별 표로"""
    if not view["core"]:
        return ["_가격 데이터 미확보_", ""]
    lines = []
    for title, rows in view["core"]:
        lines += [f"**{title}**", "", "| 자산 | " + " | ".join(PERIOD_HEADERS) + " |",
                  "|---|" + "---|" * len(PERIOD_ORDER)]
        lines += [f"| {r['name']} | " + " | ".join(fmt_cell(c) for c in r["cells"]) + " |" for r in rows]
        lines.append("")
    return lines


def build_diff_section(event, rows):
    """비교군 대비 차이(직접영향 평균 − 비교군 평균) 표. 값이 없으면 빈 목록"""
    table = diff_table(event, rows) if event.scale == "micro" else None
    if not table:
        return []
    lines = ["## 비교군 대비 차이 (단순 차, 베타 미조정)", "",
             "| 시점 | 직접영향 평균 | 비교군 평균 | 차이 |", "|---|---|---|---|"]
    lines += [f"| {r['period']} | {format_value(r['affected'])} | {format_value(r['comparable'])} | "
              f"**{format_gap(r['diff'])}** |" for r in table]
    note = "_시점마다 값이 있는 종목만 평균해 뺀 값이다. 시장 민감도(베타)를 걸러낸 초과수익률이 아니다."
    if is_listing(event):
        note += " 상장 종목의 D0는 공모가 대비라 빼지 않는다."
    return lines + ["", note + "_", ""]


def generate_note(event, insight, rows, assets, data_as_of):
    """단일 사건 노트 마크다운 (자동 수치 섹션). data_as_of = KOSPI 가격의 마지막 날"""
    scale_label = "매크로" if (event.scale or "macro") == "macro" else "마이크로"
    parts = [
        f"# {event.id} {event.name_ko}",
        "",
        f"- **일자**: {event.event_date}"
        + (f" (공시·첫 보도일 {event.announce_date})"
           if event.announce_date and event.announce_date != event.event_date else "")
        + (f" (수익률 기준일 = 충격 개시일 {event.anchor})" if event.anchor != event.event_date else ""),
        f"- **분류**: {scale_label} · {CATEGORY_NAMES.get(event.category, event.category)}"
        + (f" · {event.sub_type}" if event.sub_type else ""),
        f"- **웹**: https://event-and-money-production.up.railway.app/event/{event.slug or event.id}",
        "",
        "## 개요",
        "",
        event.description_ko or "_설명 없음_",
        "",
        "_손으로 쓴 설명(저자 검토 전)이다. 아래 '자동 관찰'의 계산값과 어긋나면 계산값을 따른다._",
        "",
    ]
    parts += build_observation(insight)

    if event.scale == "micro" and event.attr_political is not None:
        parts += [
            "## 사건 성격 분해 — 저자 정성 판단(측정값 아님)",
            "",
            "| 정치 | 기업(오너) | 시장(거시) |",
            "|---|---|---|",
            f"| {event.attr_political}% | {event.attr_corporate}% | {event.attr_macro}% |",
            "",
            f"근거: {event.attr_rationale or '—'}",
            "",
        ]

    view = build_returns_view(event, rows, assets, PERIOD_ORDER)
    parts += ["## 자산별 수익률", ""] + build_returns_section(view)
    has_listing = any(c["row"] is not None and c["row"].base_kind != "prev_close"
                      for _, lines in view["core"] for r in lines for c in r["cells"])
    parts += [f"_{DEFINITION_NOTE}. {TIMEZONE_NOTE} {LAG_NOTE}. "
              "빈 칸: 상장 전 / 아직(시점이 오지 않음) / —(가격 없음)._"
              + (f"\n_{LISTING_NOTE}._" if has_listing else ""), ""]
    parts += build_diff_section(event, rows)
    parts += [
        "---",
        "_수치 섹션은 `python scripts/generate_event_notes.py`로 자동 생성 "
        f"(Source: Yahoo Finance, Adjusted Close · 데이터 {data_as_of}까지). 아래는 저자 영역._",
        "",
    ]
    return "\n".join(parts)


def author_section(path):
    """노트 파일의 저자 영역(마커 포함). 파일이나 마커가 없으면 None"""
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    return text[text.index(AUTHOR_MARKER):] if AUTHOR_MARKER in text else None


def write_note(out_dir, event_id, slug, auto_part):
    """노트를 쓰고 저자 원고를 지킨다 → (경로, 원고를 이어받았는가)

    slug가 바뀌면 ID 접두('M020_')가 같은 옛 파일에서 원고를 가져오고 옛 파일은 지운다.
    서로 다른 원고가 여러 파일에 있거나 옛 파일에 마커가 없으면 지우지 않고 경고만 남긴다.
    """
    target = out_dir / f"{event_id}_{slug}.md"
    own = author_section(target)
    is_written = own is not None and own.strip() != AUTHOR_TEMPLATE.strip()
    keep = own
    for old in sorted(out_dir.glob(f"{event_id}_*.md")):
        if old == target:
            continue
        section = author_section(old)
        if section is None:
            logger.warning("%s: 저자 마커가 없어 그대로 둔다 — 직접 확인 필요", old.name)
            continue
        blank = section.strip() == AUTHOR_TEMPLATE.strip()
        if not blank and is_written and section.strip() != keep.strip():
            logger.warning("%s: %s와 다른 원고가 있어 그대로 둔다 — 직접 합쳐야 함", old.name, target.name)
            continue
        if not blank:
            keep, is_written = section, True
        elif keep is None:
            keep = section
        old.unlink()
        logger.info("%s → %s (이름 변경)", old.name, target.name)
    target.write_text(auto_part + (keep or AUTHOR_TEMPLATE), encoding="utf-8")
    return target, keep is not None


def main():
    """사건을 돌며 노트 파일을 다시 쓴다"""
    parser = argparse.ArgumentParser(description="사건별 분석 노트 생성")
    parser.add_argument("--ids", default=None, help="특정 사건만 (콤마 구분, 예: M007,M020)")
    args = parser.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written, preserved = 0, 0
    with SessionLocal() as db:
        q = db.query(Event).order_by(Event.id)
        if args.ids:
            q = q.filter(Event.id.in_([i.strip() for i in args.ids.split(",")]))
        assets = {a.symbol: a for a in db.query(Asset).all()}
        data_as_of = price_spans()[KR][1]
        for event in q.all():
            auto_part = generate_note(event, build_insight(db, event), load_rows(db, event.id), assets, data_as_of)
            _, kept = write_note(OUT_DIR, event.id, event.slug or "note", auto_part)
            written += 1
            preserved += kept
    logger.info("완료: %d건 생성 (%d건은 저자 영역 보존)", written, preserved)
    logger.info("출력: %s", OUT_DIR)


if __name__ == "__main__":
    main()
