"""
블로그 표의 숫자를 DB와 대조한다. 하나라도 다르면 종료코드 1.

실행 (프로젝트 루트에서):
    python scripts/check_blog_numbers.py                 # blog/*.md 전부
    python scripts/check_blog_numbers.py blog/002*.md    # 특정 글만

검사하는 표 — 머리글 칸에 '자산 이름 + 시점'이 있는 마크다운 표
    | 사건          | KOSPI 30일 최저 | S&P 500 D+30 |
    | B05 리먼 2008 | −16.0%          | −27.5%       |

  자산   ALIASES의 이름(S&P 500, KOSPI, WTI …), DB 자산명, 또는 심볼
  시점   D-30 ~ D+365 → returns 테이블 값
         30일 최저·1년 최저 → event_metrics.event_path의 low_pct
         당일 → 같은 줄의 날짜(YYYY-MM-DD) 하루 등락률 (전 거래일 종가 대비)
  사건   값 칸의 왼쪽에서 가장 가까운 사건 ID(A08, M018 …). 한 줄에 사건이 둘이어도 된다
  값     표에 적힌 소수 자릿수로 DB 값을 반올림해 비교. '미확보'나 '—'는 DB에도 값이 없어야 통과

검사하지 않는 것: 본문 문장 속 숫자, 상관·p값 같은 통계표 (이 값은 /hypothesis 화면과 docs/hypotheses_main.md로 확인)
"""
import argparse
import logging
import re
import sys
from bisect import bisect_left
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.db.database import SessionLocal
from backend.models import Asset, Event, Return
from backend.services.event_metrics import SHOCK_WINDOW, YEAR_WINDOW, event_path, load_closes
from backend.services.return_def import PERIOD_ORDER

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

ALIASES = {"S&P 500": "^GSPC", "S&P": "^GSPC", "KOSPI": "^KS11", "코스피": "^KS11", "KOSDAQ": "^KQ11", "코스닥": "^KQ11",
           "나스닥": "^IXIC", "WTI": "CL=F", "원/달러": "USDKRW=X", "VIX": "^VIX"}
WINDOWS = {"30일 최저": SHOCK_WINDOW, "1년 최저": YEAR_WINDOW}
PERIOD_RE = re.compile(r"D[+-]\d+|D0|30일 최저|1년 최저|당일")
EVENT_RE = re.compile(r"\b([A-E]\d{2}|M\d{3})\b")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
VALUE_RE = re.compile(r"^([+-]?[\d,]+(?:\.(\d+))?)\s*(%p|%|bp|pt)?$")
MISSING = {"미확보", "—", ""}


def clean(cell):
    """굵은 글씨·링크를 벗기고 빼기 기호를 '-'로 통일"""
    cell = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell)
    return cell.replace("**", "").replace("−", "-").replace("–", "-").strip()


def read_tables(text):
    """마크다운 표 → [(머리글 줄 번호, 머리글 칸, [(줄 번호, 칸 목록)])]. 인용(>) 안의 표도 읽는다"""
    tables, block = [], []
    for number, line in enumerate(text.splitlines() + [""], 1):
        line = line.lstrip("> ").strip()
        if line.startswith("|"):
            block.append((number, [clean(c) for c in line.strip("|").split("|")]))
            continue
        if len(block) >= 3:
            tables.append((block[0][0], block[0][1], block[2:]))
        block = []
    return tables


class Checker:
    """DB 값을 찾아 표의 칸과 비교한다"""

    def __init__(self, db):
        self.events = {e.id: e for e in db.query(Event).all()}
        names = {a.name_ko: a.symbol for a in db.query(Asset).all()}
        self.names = {**names, **{s: s for s in names.values()}, **ALIASES}
        self.returns = {(r.event_id, r.symbol, r.period): float(r.return_pct)
                        for r in db.query(Return).all() if r.return_pct is not None}

    def column(self, header):
        """머리글 → (심볼, 시점). 시점이 없으면 None(검사 대상 아님), 자산을 모르면 심볼이 None"""
        period = PERIOD_RE.search(header)
        if not period:
            return None
        # '앞 S&P 500 30일 최저'처럼 한 줄에 사건이 둘인 표의 앞·뒤 표시는 떼고, 이름은 정확히 맞아야 한다
        name = re.sub(r"^(앞|뒤)\s+", "", (header[:period.start()] + header[period.end():]).strip()).strip()
        return self.names.get(name), period.group()

    def expected(self, symbol, period, event_id, day):
        """DB 값(%). 없으면 None"""
        if period == "당일":
            dates, closes, _ = load_closes(symbol)
            i = bisect_left(dates, day)
            if i == 0 or i >= len(dates) or dates[i] != day or closes[i - 1] <= 0:
                return None
            return (closes[i] / closes[i - 1] - 1) * 100
        if period in WINDOWS:
            path = event_path(self.events[event_id], symbol, WINDOWS[period])
            return path["low_pct"] if path else None
        assert period in PERIOD_ORDER, f"없는 시점: {period}"
        return self.returns.get((event_id, symbol, period))

    def check_cell(self, cells, index, symbol, period):
        """칸 하나 검사 → 오류 문장 또는 None"""
        left = cells[:index + 1]
        event_id = next((m[-1] for c in reversed(left[:-1]) if (m := EVENT_RE.findall(c))), None)
        day = next((date.fromisoformat(m.group()) for c in left[:-1] if (m := DATE_RE.search(c))), None)
        if period == "당일" and day is None:
            return "이 줄에 날짜(YYYY-MM-DD)가 없음"
        if period != "당일" and event_id not in self.events:
            return f"사건 ID를 찾을 수 없음({event_id})"
        actual, shown = self.expected(symbol, period, event_id, day), cells[index]
        where = f"{event_id or day} {symbol} {period}"
        if shown in MISSING:
            return None if actual is None else f"{where}: 글에는 없음, DB는 {actual:+.4f}"
        value = VALUE_RE.match(shown)
        if not value:
            return f"{where}: 숫자로 읽을 수 없음 '{shown}'"
        if actual is None:
            return f"{where}: 글 {shown}, DB에는 값 없음"
        digits = len(value.group(2) or "")
        if abs(float(value.group(1).replace(",", "")) - actual) > 0.5 * 10 ** -digits + 1e-9:
            return f"{where}: 글 {shown}, DB {actual:+.4f}"
        return None

    def check_file(self, path):
        """글 하나 → (검사한 칸 수, 오류 목록)"""
        checked, errors = 0, []
        for header_line, header, rows in read_tables(path.read_text(encoding="utf-8")):
            targets = [(i, *col) for i, h in enumerate(header) if (col := self.column(h))]
            for i, symbol, period in targets:
                if symbol is None:
                    errors.append(f"{path.name}:{header_line} 자산 이름을 알 수 없는 열 '{header[i]}'")
                    continue
                for number, cells in rows:
                    checked += 1
                    problem = self.check_cell(cells, i, symbol, period) if i < len(cells) else "칸이 모자람"
                    if problem:
                        errors.append(f"{path.name}:{number} {problem}")
        return checked, errors


def main(argv=None):
    """검사를 실행하고 종료코드를 돌려준다 (0 통과, 1 불일치 또는 검사할 표 없음)"""
    parser = argparse.ArgumentParser(description="블로그 표의 숫자를 DB와 대조")
    parser.add_argument("files", nargs="*", type=Path, help="검사할 글 (기본: blog/*.md)")
    files = parser.parse_args(argv).files or sorted((ROOT / "blog").glob("*.md"))
    with SessionLocal() as db:
        checker = Checker(db)
    failed = False
    for path in files:
        checked, errors = checker.check_file(path)
        failed |= bool(errors) or checked == 0
        logger.info("%s: %d칸 검사, 불일치 %d%s", path.name, checked, len(errors),
                    "" if checked else " — 검사할 표를 찾지 못함")
        for line in errors:
            logger.error("  %s", line)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
