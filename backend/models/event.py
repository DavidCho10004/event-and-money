"""사건(Event) 테이블 모델"""
from sqlalchemy import Column, String, Date, Boolean, Text, DateTime, Integer, Numeric, func
from backend.db.database import Base


class Event(Base):
    __tablename__ = "events"

    id = Column(String(4), primary_key=True)            # 'A01', 'M001' 등
    name_ko = Column(Text, nullable=False)               # '9/11 테러'
    name_en = Column(Text, nullable=False)               # 'September 11 Attacks'
    event_date = Column(Date, nullable=False)             # 2001-09-11 (D=0, 시장에 반영된 시점)
    shock_date = Column(Date)                             # 시장 충격 개시일 (event_date와 다를 때만, 수익률 기준일로 우선 사용)
    date_basis = Column(Text)                             # event_date/shock_date가 무엇을 가리키는 날짜인지 1줄
    announce_date = Column(Date)                          # 공시·소문 보도일 (선택, 트랙C 사전반응 분석용)
    category = Column(String(30), nullable=False)         # macro: 'war', 'financial' / micro: 'corporate_scandal' 등
    sub_type = Column(String(50))                         # 'terror', 'gapjil' 등
    description_ko = Column(Text)
    description_en = Column(Text)
    energy_impact = Column(Boolean, default=False)        # 에너지 공급 차질 여부
    energy_shock = Column(String(10))                     # 'supply' | 'demand' | 'accident' | 'none'
    created_at = Column(DateTime, server_default=func.now())

    # 마이크로 사건용 필드 (매크로는 scale='macro', 나머지 null)
    scale = Column(String(10), default="macro")           # 'macro' | 'micro'
    attr_political = Column(Integer)                      # 0-100, 정치 요인 가중치
    attr_corporate = Column(Integer)                      # 0-100, 오너/기업 요인
    attr_macro = Column(Integer)                          # 0-100, 거시/시장 요인
    attr_rationale = Column(Text)                         # 가중치 부여 근거
    affected_entities = Column(Text)                      # JSON list of symbols (직접 영향)
    comparable_universe = Column(Text)                    # JSON list of symbols (비교군, CAR 계산용)
    slug = Column(String(80), unique=True)                # URL slug (예: first-oil-crisis-1973)

    # IPO 필드 (상장 사건의 대표 종목 = affected_entities[0]. 모두 당시 미조정 가격, 미확보면 null)
    ipo_price = Column(Numeric(18, 2))                    # 공모가 (원)
    ipo_price_source = Column(Text)                       # 공모가 출처
    open_d0 = Column(Numeric(18, 2))                      # 상장 첫날 시가 (원)
    close_d0 = Column(Numeric(18, 2))                     # 상장 첫날 종가 (원)
    limit_up_day1 = Column(Boolean)                       # 상장 첫날 상한가 마감 여부
    hyp_tags = Column(Text)                               # JSON list — 가설 검증용 태그

    @property
    def anchor(self):
        """수익률 계산의 기준일 — shock_date가 있으면 그 날, 없으면 event_date"""
        return self.shock_date or self.event_date
