"""
쇼츠에 넣을 숫자를 DB에서 뽑는다. 손으로 적은 숫자를 쓰지 않기 위한 스크립트.

실행 (프로젝트 루트): python shorts/make_data.py
출력: shorts/02_kospi_war/k.json (코스피 일별 종가), 화면에는 사건별 요약
"""
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.db.database import SessionLocal
from backend.models import Event, Price
from backend.services.event_insight import build_insight

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


def closes(db, symbol, start, end):
    """[[날짜, 종가]] 목록"""
    rows = (db.query(Price.trade_date, Price.adj_close).filter(Price.symbol == symbol, Price.trade_date.between(start, end))
            .order_by(Price.trade_date))
    return [[str(d), float(p)] for d, p in rows]


if __name__ == "__main__":
    with SessionLocal() as db:
        from datetime import date
        data = closes(db, "^KS11", date(2026, 1, 26), date(2026, 3, 4))
        (ROOT / "shorts/02_kospi_war/k.json").write_text(json.dumps(data), encoding="utf-8")
        logger.info("코스피 %d일 저장", len(data))
        logger.info(build_insight(db, db.get(Event, "A08"))["headline"])
