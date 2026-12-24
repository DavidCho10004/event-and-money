"""
가설 8개 검증의 진입점 — 계산은 backend/services/hypotheses/ 패키지에 있다.

  common.py   판정 규칙(지지·기각·판별 불가·사례만)과 공통 부품
  macro.py    h1 회복 가속, h2 에너지, h4 학습 효과, h5 한국 과잉반응
  oil_lag.py  h3 유가와 주가
  micro.py    m1 물적분할, m2 따상, m3 오너 리스크

원칙: 숫자는 모두 DB에서 계산한다. 표본·정의·한계 대장은 docs/hypotheses_main.md.
"""
from collections import Counter
from threading import Lock

from sqlalchemy import func

from backend.models import Asset, Price
from backend.services.hypotheses.common import KOSPI, LABELS, SPX, family_note, lead_symbol, load_events, load_returns
from backend.services.hypotheses.macro import h1_recovery, h2_energy, h4_learning, h5_korea
from backend.services.hypotheses.micro import m1_split, m2_limit_up, m3_owner
from backend.services.hypotheses.oil_lag import h3_oil

_cache = {}
_lock = Lock()


def compute_all(db):
    """가설 8개를 DB에서 계산한다 (캐시 없음)"""
    macro, micro = load_events(db, "macro"), load_events(db, "micro")
    assets = {a.symbol: a for a in db.query(Asset).all()}
    symbols = {SPX, KOSPI} | {s for e in micro if (s := lead_symbol(e))}
    matrix = load_returns(db, symbols)
    items = [
        h1_recovery(macro), h2_energy(macro, matrix), h3_oil(macro), h4_learning(macro, matrix), h5_korea(macro, matrix),
        m1_split(micro, matrix, assets), m2_limit_up(micro, matrix, assets), m3_owner(micro, matrix, assets),
    ]
    return {
        "items": items,
        "by_id": {h["id"]: h for h in items},
        "macro_items": [h for h in items if h["id"].startswith("h")],
        "micro_items": [h for h in items if h["id"].startswith("m")],
        "counts": Counter(h["verdict"] for h in items),
        "labels": LABELS,
        "family": family_note(),
        "macro_n": len(macro), "micro_n": len(micro),
        "data_end": db.query(func.max(Price.trade_date)).filter(Price.symbol == SPX).scalar(),
    }


def run_all(db):
    """가설 8개 결과. 운영 DB는 배포 중 바뀌지 않으므로 프로세스에서 한 번만 계산한다"""
    with _lock:
        if "result" not in _cache:
            _cache["result"] = compute_all(db)
        return _cache["result"]
