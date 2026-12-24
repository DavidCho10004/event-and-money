"""
블로그의 숫자를 DB·가설 계산 결과와 대조한다. 하나라도 다르면 종료코드 1.

실행 (프로젝트 루트에서):
    python scripts/check_blog_numbers.py                 # blog/*.md 전부
    python scripts/check_blog_numbers.py blog/002*.md    # 특정 글만

1) 표 검사 — 머리글 칸에 '자산 이름 + 시점'이 있는 마크다운 표를 DB와 칸별로 대조
    | 사건          | KOSPI 30일 최저 | S&P 500 D+30 |
    | B05 리먼 2008 | −16.0%          | −27.5%       |

  자산   ALIASES의 이름(S&P 500, KOSPI, WTI …), DB 자산명, 또는 심볼
  시점   D-30 ~ D+365 → returns 테이블 값
         30일 최저·1년 최저 → event_metrics.event_path의 low_pct
         당일 → 같은 줄의 날짜(YYYY-MM-DD) 하루 등락률 (전 거래일 종가 대비)
  사건   값 칸의 왼쪽에서 가장 가까운 사건 ID(A08, M018 …). 한 줄에 사건이 둘이어도 된다
  값     표에 적힌 소수 자릿수로 DB 값을 반올림해 비교. '미확보'나 '—'는 DB에도 값이 없어야 통과

2) 본문·통계표 검사 — scripts/blog_facts.py에 등록된 글(001~003)만
    있어야 할 문장  계산값으로 만든 문장 조각이 글에 그대로 있는가 (예: '156거래일 중 97일(62%)')
    목록이 맞는가   '모두 뽑으면', '차이가 큰 5건' 같은 표의 사건·날짜가 계산한 목록과 순서까지 같은가
    남는 숫자       소수, %, 'N건 중 M건' 가운데 위 두 검사로 확인되지 않은 숫자가 있으면 오류

통과해도 보장하지 않는 것
  - '정정 기록' 상자의 숫자 (폐기한 옛 계산이라 다시 만들 수 없다)
  - blog_facts.py에 없는 맨 정수(예: '6건')와 날짜, 숫자가 없는 해석 문장
  - blog_facts.py에 등록되지 않은 글의 본문 (표만 검사하고 그렇다고 알린다)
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
from backend.services.hypothesis import run_all
from backend.services.return_def import PERIOD_ORDER
from scripts.blog_facts import FACTS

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
# 본문에서 근거를 요구하는 숫자: 'N건 중 M건', 소수, 퍼센트
STAT_RE = re.compile(r"\d[\d,]*(?:건|쌍|일|거래일) 중 \d[\d,]*(?:건|쌍|일)|[+-]?\d+(?:\.\d+)?%|[+-]?\d+\.\d+")
ID_RE = re.compile(rf"{EVENT_RE.pattern}|{DATE_RE.pattern}")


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


def plain_lines(text):
    """글 → [(줄 번호, 정리한 줄)]. 인용 기호·굵은 글씨를 벗기고 표는 '| 칸 | 칸 |' 꼴로 통일한다"""
    lines = []
    for number, line in enumerate(text.splitlines(), 1):
        line = clean(line.lstrip("> "))
        if line.startswith("|"):
            line = f"| {' | '.join(c.strip() for c in line.strip('|').split('|'))} |"
        lines.append((number, line))
    return lines


def correction_lines(text):
    """'정정 기록' 인용 상자의 줄 번호 집합 — 옛 계산의 숫자가 들어 있어 '남는 숫자' 검사에서 뺀다"""
    skip, inside = set(), False
    for number, line in enumerate(text.splitlines(), 1):
        inside = line.startswith(">") and (inside or "정정 기록" in line)
        if inside:
            skip.add(number)
    return skip


def check_facts(text, facts, table_cells):
    """본문·통계표를 계산값과 대조 → (확인한 문장·목록 수, [(줄 번호, 오류)]). 줄을 특정할 수 없으면 0"""
    lines, errors = plain_lines(text), []
    covered = {number: list(table_cells.get(number, [])) for number, _ in lines}
    for wanted in facts["texts"]:
        found = [(number, m.span()) for number, line in lines for m in re.finditer(re.escape(wanted), line)]
        if not found:
            errors.append((0, f"계산값으로 만든 문장이 글에 없음: '{wanted}'"))
        for number, place in found:
            covered[number].append(place)

    by_number = dict(lines)
    captions = {}  # 표 바로 위 문장(빈 줄은 건너뜀) → 줄마다의 ID·날짜
    for header_line, _, rows in read_tables(text):
        above = next((by_number[n] for n in range(header_line - 1, 0, -1) if by_number[n]), "")
        captions[above] = (header_line, [" ".join(m.group() for c in cells for m in ID_RE.finditer(c)) for _, cells in rows])
    for caption, expected in facts["lists"]:
        header_line, shown = next((v for k, v in captions.items() if caption in k), (0, None))
        if shown != expected:
            errors.append((header_line, f"'{caption}' 표의 목록이 다름: 글 {shown}, 계산 {expected}"))

    skip = correction_lines(text)
    for number, line in lines:
        for m in STAT_RE.finditer(line):
            if number not in skip and not any(a <= m.start() and m.end() <= b for a, b in covered[number]):
                errors.append((number, f"근거를 확인하지 못한 숫자 '{m.group()}' (맞는 값이면 blog_facts.py에 문장을 등록)"))
    return len(facts["texts"]) + len(facts["lists"]), errors


class Checker:
    """DB 값을 찾아 표의 칸과 비교한다"""

    def __init__(self, db):
        self.db, self.results = db, run_all(db)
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
        """글 하나 → (검사한 칸 수, 확인한 문장·목록 수(등록되지 않은 글이면 None), 오류 목록)"""
        text, checked, errors = path.read_text(encoding="utf-8"), 0, []
        table_cells = {}  # 줄 번호 → 표 검사가 이미 맡은 칸의 글자 범위
        for header_line, header, rows in read_tables(text):
            targets = [(i, *col) for i, h in enumerate(header) if (col := self.column(h))]
            for i, symbol, period in targets:
                if symbol is None:
                    errors.append(f"{path.name}:{header_line} 자산 이름을 알 수 없는 열 '{header[i]}'")
                    continue
                if period != "당일" and period not in WINDOWS and period not in PERIOD_ORDER:
                    errors.append(f"{path.name}:{header_line} 없는 시점의 열 '{header[i]}'")
                    continue
                for number, cells in rows:
                    checked += 1
                    start = len("| " + "".join(c + " | " for c in cells[:i]))
                    table_cells.setdefault(number, []).append((start, start + len(cells[i]) if i < len(cells) else start))
                    problem = self.check_cell(cells, i, symbol, period) if i < len(cells) else "칸이 모자람"
                    if problem:
                        errors.append(f"{path.name}:{number} {problem}")
        build = FACTS.get(path.name[:3])
        if build is None:
            return checked, None, errors
        confirmed, problems = check_facts(text, build(self.results, self.db), table_cells)
        errors += [f"{path.name}:{number} {p}" if number else f"{path.name} {p}" for number, p in problems]
        return checked, confirmed, errors


def main(argv=None):
    """검사를 실행하고 종료코드를 돌려준다 (0 통과, 1 불일치 또는 검사할 표 없음)"""
    parser = argparse.ArgumentParser(description="블로그의 숫자를 DB·가설 계산 결과와 대조")
    parser.add_argument("files", nargs="*", type=Path, help="검사할 글 (기본: blog/*.md)")
    files = parser.parse_args(argv).files or sorted((ROOT / "blog").glob("*.md"))
    with SessionLocal() as db:
        checker, failed = Checker(db), False
        for path in files:
            checked, confirmed, errors = checker.check_file(path)
            failed |= bool(errors) or checked == 0
            body = "본문은 검사 안 함(blog_facts.py에 없는 글)" if confirmed is None else f"본문 문장·목록 {confirmed}개"
            logger.info("%s: 표 %d칸, %s 검사, 불일치 %d%s", path.name, checked, body, len(errors),
                        "" if checked else " — 검사할 표를 찾지 못함")
            for line in errors:
                logger.error("  %s", line)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
