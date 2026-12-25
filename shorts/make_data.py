"""
쇼츠에 넣을 숫자를 DB에서 뽑는다. 손으로 적은 숫자를 쓰지 않기 위한 스크립트.

실행 (프로젝트 루트): python shorts/make_data.py
출력: shorts/02_kospi_war/k.json (코스피 일별 종가 + 화면에 적는 숫자), 화면에는 사건별 요약

내레이션과 금속 글자(t.png)는 숫자가 고정돼 있다. DB 값이 바뀌어 대본(SCRIPT)과 달라지면
저장하지 않고 멈춘다 → 대본·음성·t.png를 함께 고쳐야 한다.
"""
import json
import logging
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.db.database import SessionLocal
from backend.models import Event, Price
from backend.services.event_data import relapse_path
from backend.services.event_insight import build_insight
from backend.services.event_metrics import SHOCK_WINDOW, event_path

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

# 02편 대본에 들어간 숫자 (소수 첫째 자리까지 DB와 같아야 한다)
SCRIPT = {"d0": -7.2, "d1": -12.1, "spx": 0.0, "days": 52, "low": -24.8}


def closes(db, symbol, start, end):
    """[[날짜, 종가]] 목록"""
    rows = (db.query(Price.trade_date, Price.adj_close).filter(Price.symbol == symbol, Price.trade_date.between(start, end))
            .order_by(Price.trade_date))
    return [[str(d), float(p)] for d, p in rows]


def kospi_war(db):
    """02편 숫자. 기준가 = 전쟁 직전 거래일(2/27) 종가"""
    event = db.get(Event, "A08")
    start, war = date(2026, 1, 26), str(event.event_date)
    ks, sp = closes(db, "^KS11", start, date(2026, 12, 31)), closes(db, "^GSPC", start, date(2026, 12, 31))
    i, j = (next(n for n, r in enumerate(s) if r[0] >= war) for s in (ks, sp))   # 전쟁 뒤 첫 거래일
    chg = lambda a, b: (a[1] / b[1] - 1) * 100
    base = ks[i - 1]
    p30 = event_path(event, "^KS11", SHOCK_WINDOW)
    low = relapse_path(event, "^KS11", p30)
    peak = max((r for r in ks if war < r[0] < str(low["low_date"])), key=lambda r: r[1])
    facts = {"d0": chg(ks[i], base), "d1": chg(ks[i + 1], ks[i]), "spx": chg(sp[j], sp[j - 1]),
             "days": p30["days_to_recover"], "low": low["low_pct"]}
    for key, want in SCRIPT.items():
        if round(facts[key], 1) != want:
            raise SystemExit(f"대본과 DB가 다릅니다: {key} 대본 {want}, DB {facts[key]:.2f}")
    facts.update(war=war, base=base, d0_date=ks[i][0], d1_date=ks[i + 1][0], spx_date=sp[j][0],
                 recover_date=str(p30["recover_date"]), low_date=str(low["low_date"]),
                 peak=chg(peak, base), peak_date=peak[0], end_date=ks[-1][0], end=chg(ks[-1], base))
    return {"intro": ks[:i + 2], "kospi": ks, "facts": facts}


if __name__ == "__main__":
    with SessionLocal() as db:
        data = kospi_war(db)
        (ROOT / "shorts/02_kospi_war/k.json").write_text(json.dumps(data), encoding="utf-8")
        logger.info("코스피 %d일 저장", len(data["kospi"]))
        logger.info(json.dumps(data["facts"], ensure_ascii=False, indent=1))
        logger.info(build_insight(db, db.get(Event, "A08"))["headline"])
