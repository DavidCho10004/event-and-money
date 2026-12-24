"""
자산별 분석 노트 자동 생성 — DB → analysis/by_asset/<이름>.md

용도:
    책의 자산별 장('전쟁 때 금은 정말 올랐나')에 쓸 골격.
    요약 문장·유형별 표·사건별 표는 DB에서 채우고, 해석은 저자가 채울 빈칸으로 남긴다.
    계산은 웹 화면(/asset/<심볼>)과 같은 backend/services/cross_view.py를 쓰므로 숫자가 같다.

실행 (프로젝트 루트에서):
    python scripts/generate_asset_notes.py                       # 아래 NOTE_FILES 전체
    python scripts/generate_asset_notes.py --symbols GC=F,^KS11  # 특정 자산만

데이터 갱신 후 재실행하면 수치만 바뀌고, <!-- AUTHOR --> 아래 저자 글은 보존된다.
"""
import argparse
import logging
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.db.database import SessionLocal
from backend.models import Asset
from backend.services import cross_view as cv
from backend.services.return_def import (
    DEFINITION_NOTE, LAG_NOTE, LISTING_NOTE, TIMEZONE_NOTE, format_value, is_lagged)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

OUT_DIR = Path(__file__).resolve().parent.parent / "analysis" / "by_asset"
SITE = "https://event-and-money-production.up.railway.app"

# 심볼 → 파일 이름. 앞 10개 = 핵심 자산, 뒤 5개 = 한국 핵심 종목(직접 겪은 기업 사건이 2건 이상인 종목 중)
NOTE_FILES = {
    "^GSPC": "SP500", "^IXIC": "나스닥", "^KS11": "KOSPI", "^N225": "닛케이225", "CL=F": "WTI", "GC=F": "금",
    "DX-Y.NYB": "달러지수", "USDKRW=X": "원달러", "^TNX": "미국10년물", "^VIX": "VIX",
    "005930.KS": "삼성전자", "035720.KS": "카카오", "028260.KS": "삼성물산", "051910.KS": "LG화학", "003490.KS": "대한항공",
}

AUTHOR_MARKER = "<!-- AUTHOR -->"
AUTHOR_TEMPLATE = """<!-- AUTHOR -->
<!-- 이 마커 아래는 재생성 시 보존됩니다. 자유롭게 집필하세요. -->

## 해석 (저자 작성)

_(표에서 눈에 띄는 점, 예상과 달랐던 점, 유형별 차이가 우연일 수 있는지)_

## 이 자산을 볼 때 확인할 것 (저자 작성)

_(다음 사건 때 무엇부터 볼지, 이 표가 답하지 못하는 것)_
"""


def fmt(row):
    """Return 행 → 단위별 표기. 휴장으로 날짜가 크게 어긋나면 †"""
    if row is None:
        return "—"
    return format_value(row.return_pct, row.unit, 0 if row.unit == "bp" else 1) + ("†" if is_lagged(row) else "")


def fmt_stat(cell):
    """유형 통계 칸 → '+1.5% (3/5건)'. 표본이 적으면 표시"""
    if cell is None:
        return "미확보"
    text = f"{format_value(cell['median'], cell['unit'], 0 if cell['unit'] == 'bp' else 1)} ({cell['up']}/{cell['n']}건)"
    return text + (" ·표본 부족" if cell["small"] else "")


def fmt_recovery(path):
    """경로 지표 → 첫 회복 표기"""
    if path is None:
        return "—"
    if path["status"] == "no_loss":
        return "하락 없음"
    if path["status"] == "not_recovered":
        return f"미회복({path['data_end']}까지)"
    return f"{path['days_to_recover']:,}일 ({path['recover_date']})"


def table(header, rows):
    """마크다운 표"""
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(r) + " |" for r in rows]) + "\n"


def missing_line(events, reason):
    """빠진 사건 안내 한 줄"""
    names = ", ".join(cv.dated_name(e) for e in events)
    return f"- {reason} {len(events)}건: {names}"


def generate_note(db, asset):
    """자산 하나의 자동 수치 섹션"""
    views = {p: cv.asset_view(db, asset, p) for p in cv.VIEW_PERIODS}
    main = views["D+30"]
    parts = [f"# {asset.name_ko} ({asset.symbol})", "", f"> {main['sentences'][0]}", ">", f"> {' '.join(main['sentences'][1:])}", "",
             f"- **웹**: {SITE}/asset/{quote(asset.symbol)}",
             f"- **가격 데이터**: {main['first_date']} ~ {main['last_date']} (매크로 사건 {main['macro_n']}건 중 D+30 계산 가능 {len(main['rows'])}건)",
             ""]

    biggest = max((c["n"] for v in views.values() for c in v["by_type"].values() if c), default=0)
    parts += ["## 사건 유형별 — 중앙값 (상승 건수/표본)", ""]
    rows = [[name] + [fmt_stat(views[p]["by_type"][t]) for p in cv.VIEW_PERIODS] for t, name in cv.TYPE_NAMES.items()]
    rows.append(["**전체**"] + [fmt_stat(views[p]["total"]) for p in cv.VIEW_PERIODS])
    rows.append(["평소 상승 비율"] + [f"{views[p]['baseline'][0] * 100:.0f}%" if views[p]["baseline"] else "미확보"
                                 for p in cv.VIEW_PERIODS])
    parts += [table(["유형", *cv.VIEW_PERIODS], rows),
              "_평소 상승 비율 = 사건과 무관하게 모든 거래일을 사건일로 놓고 같은 방식으로 잰 값. "
              f"표본이 {cv.MIN_N}건 미만이면 '표본 부족'. 유형별 표본은 많아야 {biggest}건이라 한쪽으로 쏠려도 우연일 수 있다._", ""]

    has_path = main["unit"] == "pct"
    parts += ["## 매크로 사건별 (최신순)", ""]
    rows = []
    found = main["returns"]
    for e in reversed(cv.macro_events(db)):
        cells = [found.get((e.id, p)) for p in cv.VIEW_PERIODS]
        if not any(cells):
            continue
        row = [f"{e.id} {e.name_ko}", cv.TYPE_NAMES[e.category], str(e.anchor), *map(fmt, cells)]
        if has_path:
            path = cv.event_path(e, asset.symbol, cv.SHOCK_WINDOW)
            row += [format_value(path["low_pct"], "pct", 1) if path else "—", fmt_recovery(path)]
        rows.append(row)
    parts += [table(["사건", "유형", "기준일", *cv.VIEW_PERIODS] + (["30일 최저", "첫 회복"] if has_path else []), rows)]
    if has_path:
        parts += ["_30일 최저 = 사건 뒤 30일 안 가장 낮은 종가(사건 전날 대비, 고점 대비 낙폭이 아님). "
                  "첫 회복 = 그 바닥 뒤 처음 사건 전날 종가 이상으로 마감한 날. 그 뒤 다시 빠졌을 수 있다. "
                  "30일째가 휴장이면 D+30은 그다음 거래일 값이라 30일 최저보다 낮을 수 있다._", ""]

    gone = [missing_line(main["missing"][k], reason) for k, reason in (
        ("before", "가격 데이터 시작 전이라 빠진 사건"), ("gap", "가격 공백으로 빠진 사건")) if main["missing"][k]]
    # 먼 시점은 아직 오지 않았을 수 있다. 상장폐지 종목이면 '아직'이 아니라 끊긴 것이다
    late = "뒤 가격이 상장폐지 등으로 끊겨 없는 사건" if main["stopped"] else "뒤가 아직 오지 않아 빠진 사건"
    gone += [missing_line(views[p]["missing"]["after"], f"{p[2:]}일 {late}")
             for p in ("D+30", "D+180", "D+365") if views[p]["missing"]["after"]]
    parts += gone + ([""] if gone else [])

    if main["direct"]:
        parts += [f"## 직접 겪은 한국 기업 사건 {len(main['direct'])}건 (위 통계에 넣지 않음)", "",
                  table(["사건", "날짜", *cv.VIEW_PERIODS],
                        [[f"{e.id} {e.name_ko}", str(e.event_date)] + [fmt(found.get((e.id, p))) for p in cv.VIEW_PERIODS]
                         for e in main["direct"]])]
    listing = any(r.base_kind != "prev_close" for r in found.values())
    parts += [f"_{DEFINITION_NOTE}. {TIMEZONE_NOTE} {LAG_NOTE}._" + (f"\n_{LISTING_NOTE}._" if listing else ""), "", "---",
              f"_수치는 `python scripts/generate_asset_notes.py`로 자동 생성 (Source: Yahoo Finance, Adjusted Close · "
              f"데이터 기준일 {cv.data_as_of()}). 아래는 저자 영역._", ""]
    return "\n".join(parts)


def write_note(path, auto_part):
    """노트를 쓴다. 기존 파일의 저자 영역은 그대로 둔다 → 보존했으면 True"""
    author = AUTHOR_TEMPLATE
    kept = False
    if path.exists():
        old = path.read_text(encoding="utf-8")
        if AUTHOR_MARKER in old:
            author, kept = old[old.index(AUTHOR_MARKER):], True
    path.write_text(auto_part + author, encoding="utf-8")
    return kept


def main():
    """명령줄 진입점"""
    parser = argparse.ArgumentParser(description="자산별 분석 노트 생성")
    parser.add_argument("--symbols", default=None, help="특정 자산만 (콤마 구분, 예: GC=F,^KS11)")
    args = parser.parse_args()
    wanted = [s.strip() for s in args.symbols.split(",")] if args.symbols else list(NOTE_FILES)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    kept = 0
    with SessionLocal() as db:
        assets = {a.symbol: a for a in db.query(Asset).filter(Asset.symbol.in_(wanted))}
        for symbol in wanted:
            if symbol not in assets or symbol not in NOTE_FILES:
                logger.warning("건너뜀: %s (DB에 없거나 NOTE_FILES에 파일 이름이 없음)", symbol)
                continue
            kept += write_note(OUT_DIR / f"{NOTE_FILES[symbol]}.md", generate_note(db, assets[symbol]))
    logger.info("완료: %d건 요청, 저자 영역 보존 %d건 → %s", len(wanted), kept, OUT_DIR)


if __name__ == "__main__":
    main()
