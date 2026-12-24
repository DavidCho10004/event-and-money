"""수익률(Returns) 테이블 모델"""
from sqlalchemy import Column, String, Date, Integer, Numeric, ForeignKey
from backend.db.database import Base


class Return(Base):
    """사건 × 자산 × 시점의 변화량. 정의 전문은 backend/services/return_def.py 참조.

    return_pct는 이름과 달리 항상 %가 아니다 — 단위는 unit 컬럼을 따른다.
    """
    __tablename__ = "returns"

    event_id = Column(String(4), ForeignKey("events.id"), primary_key=True)
    symbol = Column(String(20), ForeignKey("assets.symbol"), primary_key=True)
    period = Column(String(10), primary_key=True)         # 'D-30'~'D-1', 'D0', 'D+1'~'D+365'
    return_pct = Column(Numeric(10, 4))                   # 변화량 (단위는 unit: %, bp, pt)
    unit = Column(String(4), default="pct")               # 'pct' 수익률 | 'bp' 금리 변화 | 'pt' VIX 변화
    price_base = Column(Numeric(18, 6))                   # 시작 가격 (D-N은 N일 전, 그 외는 기준가)
    price_end = Column(Numeric(18, 6))                    # 종료 가격
    date_base = Column(Date)                              # 실제 시작 거래일
    date_end = Column(Date)                               # 실제 종료 거래일
    base_kind = Column(String(16), default="prev_close")  # 'prev_close' | 'listing_close' | 'ipo_price'
    base_lag = Column(Integer)                            # (기준일 전날 − 기준 종가일) 일수. 상장 종목은 음수
    end_lag = Column(Integer)                             # 목표 날짜와 실제 거래일의 차이 일수 (휴장 영향)
