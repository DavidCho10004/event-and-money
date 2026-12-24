"""
events.json, assets.json → DB 시딩 스크립트

실행 방법 (프로젝트 루트에서):
    python -m backend.db.seed_data

기능:
1. events·returns 테이블에 새 컬럼이 없으면 ALTER TABLE로 추가 (SQLite 마이그레이션)
2. events.json, assets.json을 DB에 시딩 (JSON이 진실 — 기존 행도 모든 컬럼을 JSON 값으로 덮어씀)
"""
import json
import logging
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import text, inspect

from backend.db.database import SessionLocal, engine
from backend.models import Event, Asset

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
EVENTS_JSON = PROJECT_ROOT / "data" / "events.json"
ASSETS_JSON = PROJECT_ROOT / "data" / "assets.json"

# 기존 DB 파일에 없을 수 있는 컬럼 (SQLite ALTER TABLE 마이그레이션 대상)
EVENT_COLUMNS = {
    "scale": "VARCHAR(10) DEFAULT 'macro'",
    "attr_political": "INTEGER",
    "attr_corporate": "INTEGER",
    "attr_macro": "INTEGER",
    "attr_rationale": "TEXT",
    "affected_entities": "TEXT",
    "comparable_universe": "TEXT",
    "announce_date": "DATE",        # 트랙C 사전반응 분석용 (공시·보도일)
    "slug": "VARCHAR(80)",          # URL slug
    "shock_date": "DATE",           # 시장 충격 개시일 (수익률 기준일로 우선 사용)
    "date_basis": "TEXT",           # 날짜가 무엇을 가리키는지 1줄
    "energy_shock": "VARCHAR(10)",  # supply | demand | accident | none
    "ipo_price": "NUMERIC(18, 2)",
    "ipo_price_source": "TEXT",
    "open_d0": "NUMERIC(18, 2)",
    "close_d0": "NUMERIC(18, 2)",
    "limit_up_day1": "BOOLEAN",
    "hyp_tags": "TEXT",             # JSON list
}
RETURN_COLUMNS = {
    "unit": "VARCHAR(4) DEFAULT 'pct'",
    "base_lag": "INTEGER",
    "end_lag": "INTEGER",
    "base_kind": "VARCHAR(16) DEFAULT 'prev_close'",
}


def _ensure_columns(table, columns):
    """테이블에 없는 컬럼만 ALTER TABLE로 추가 (이미 있으면 무시, SQLite/PG 공용).

    columns: {컬럼명: SQL 타입}. 테이블 자체가 없으면 create_all이 만들 것이므로 건너뛴다.
    """
    inspector = inspect(engine)
    if table not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns(table)}
    with engine.begin() as conn:
        for col_name, col_type in columns.items():
            if col_name in existing:
                continue
            sql = f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}"
            logger.info("MIGRATE: %s", sql)
            conn.execute(text(sql))


def migrate_tables():
    """모델에 추가된 컬럼을 기존 DB에 반영"""
    _ensure_columns("events", EVENT_COLUMNS)
    _ensure_columns("returns", RETURN_COLUMNS)


def _event_fields(row):
    """events.json 한 건 → Event 컬럼 값 dict (id 제외). JSON에 없는 값은 None/False."""
    def to_date(key):
        return date.fromisoformat(row[key]) if row.get(key) else None

    def to_json(key):
        return json.dumps(row[key], ensure_ascii=False) if row.get(key) else None

    def to_decimal(key):
        # DB 컬럼(Numeric)과 같은 타입으로 맞춰야 재실행 때 '변경됨'으로 오인하지 않는다
        return Decimal(str(row[key])) if row.get(key) is not None else None

    attribution = row.get("attribution") or {}
    return {
        "name_ko": row["name_ko"],
        "name_en": row["name_en"],
        "event_date": date.fromisoformat(row["event_date"]),
        "shock_date": to_date("shock_date"),
        "date_basis": row.get("date_basis"),
        "announce_date": to_date("announce_date"),
        "category": row["category"],
        "sub_type": row.get("sub_type"),
        "description_ko": row.get("description_ko"),
        "description_en": row.get("description_en"),
        "energy_impact": row.get("energy_impact", False),
        "energy_shock": row.get("energy_shock"),
        "scale": row.get("scale", "macro"),
        "attr_political": attribution.get("political"),
        "attr_corporate": attribution.get("corporate"),
        "attr_macro": attribution.get("macro"),
        "attr_rationale": row.get("attribution_rationale"),
        "affected_entities": to_json("affected_entities"),
        "comparable_universe": to_json("comparable_universe"),
        "slug": row.get("slug"),
        "ipo_price": to_decimal("ipo_price"),
        "ipo_price_source": row.get("ipo_price_source"),
        "open_d0": to_decimal("open_d0"),
        "close_d0": to_decimal("close_d0"),
        "limit_up_day1": row.get("limit_up_day1", False),
        "hyp_tags": to_json("hyp_tags"),
    }


def seed_events():
    """data/events.json → events 테이블 (업서트).

    JSON이 진실이다: 기존 행도 모든 컬럼을 JSON 값으로 덮어쓴다.
    DB에만 있는 사건은 지우지 않고 경고만 남긴다.
    """
    with open(EVENTS_JSON, "r", encoding="utf-8") as f:
        events_data = json.load(f)

    db = SessionLocal()
    try:
        inserted, updated, unchanged = 0, 0, 0
        existing = {e.id: e for e in db.query(Event).all()}
        for row in events_data:
            fields = _event_fields(row)
            event = existing.get(row["id"])
            if event is None:
                db.add(Event(id=row["id"], **fields))
                inserted += 1
                continue

            changed = [k for k, v in fields.items() if getattr(event, k) != v]
            for k in changed:
                setattr(event, k, fields[k])
            if changed:
                updated += 1
                logger.info("  %s 변경: %s", event.id, ", ".join(changed))
            else:
                unchanged += 1

        db_only = sorted(set(existing) - {row["id"] for row in events_data})
        if db_only:
            logger.warning("events.json에 없고 DB에만 있는 사건 (삭제하지 않음): %s", db_only)

        db.commit()
        logger.info("events 시딩 완료: %d건 신규 / %d건 갱신 / %d건 동일", inserted, updated, unchanged)
    except Exception as e:
        db.rollback()
        logger.error("events 시딩 실패: %s", e)
        raise
    finally:
        db.close()


def seed_assets():
    """data/assets.json → assets 테이블"""
    with open(ASSETS_JSON, "r", encoding="utf-8") as f:
        assets_data = json.load(f)

    db = SessionLocal()
    try:
        inserted, skipped = 0, 0
        updated = 0
        for row in assets_data:
            data_start = None
            if row.get("data_start"):
                data_start = date.fromisoformat(row["data_start"])

            # 이미 있는 자산이면 메타데이터만 갱신(업서트) — assets.json 수정이 DB에 반영되도록
            existing = db.query(Asset).filter(Asset.symbol == row["symbol"]).first()
            if existing:
                changed = False
                for field, value in (
                    ("name_ko", row["name_ko"]), ("name_en", row["name_en"]),
                    ("asset_class", row["asset_class"]), ("data_start", data_start),
                    ("yahoo_symbol", row.get("yahoo_symbol")), ("description", row.get("description")),
                ):
                    if getattr(existing, field) != value:
                        setattr(existing, field, value)
                        changed = True
                if changed:
                    updated += 1
                else:
                    skipped += 1
                continue

            asset = Asset(
                symbol=row["symbol"],
                name_ko=row["name_ko"],
                name_en=row["name_en"],
                asset_class=row["asset_class"],
                data_start=data_start,
                yahoo_symbol=row.get("yahoo_symbol"),
                description=row.get("description"),
            )
            db.add(asset)
            inserted += 1

        db.commit()
        logger.info("assets 시딩 완료: %d건 입력, %d건 갱신, %d건 스킵", inserted, updated, skipped)
    except Exception as e:
        db.rollback()
        logger.error("assets 시딩 실패: %s", e)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    logger.info("=" * 50)
    logger.info("데이터 시딩 시작")
    logger.info("=" * 50)
    migrate_tables()
    seed_events()
    seed_assets()
    logger.info("시딩 완료!")
