# -*- coding: utf-8 -*-
"""주간 수집 보강 테스트: 종목명 갱신 / 차트 1년 자르기 / KRX 로그인 실패 처리"""
import os
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "수급" / "pipeline"))


def test_update_names_adds_renames_and_keeps(tmp_path, monkeypatch):
    pd = pytest.importorskip("pandas")
    import store
    for a in ("SNAP_DIR", "FLOW_DIR", "PROCESSED_DIR", "CHECKPOINT_DIR"):
        monkeypatch.setattr(store, a, tmp_path / a)
    store.update_names("KOSPI", pd.Series({"005930": "삼성전자", "000001": "옛이름", "0010S0": "신규"}))
    store.update_names("KOSPI", pd.Series({"000001": "새이름", "000002": "추가", "005930": None}))
    df = pd.read_csv(store.PROCESSED_DIR / "names_KOSPI.csv", dtype=str).set_index("코드")["회사명"]
    assert df.to_dict() == {"005930": "삼성전자", "000001": "새이름", "0010S0": "신규", "000002": "추가"}


def test_charts_show_at_most_one_year():
    from backend.services.buy_review import get_stock_detail
    from backend.services.supply_demand import get_supply_demand
    d = get_stock_detail("005930")
    span = lambda a, b: (date.fromisoformat(b) - date.fromisoformat(a)).days  # noqa: E731
    assert 300 < span(d["series_from"], d["series_to"]) <= 365
    assert span(d["weekly"][0]["label"], d["series_to"]) <= 365
    for f, lo in (("W", 45), ("M", 11)):
        r = get_supply_demand("KOSPI", f)["rows"]
        assert span(r[0]["label"], r[-1]["label"]) <= 365 and len(r) >= lo


@pytest.mark.parametrize("session,ok", [(None, False), (object(), True)])
def test_login_failure_stops_retries(monkeypatch, session, ok):
    pytest.importorskip("pykrx")
    monkeypatch.delenv("KRX_ID", raising=False)
    monkeypatch.delenv("KRX_PW", raising=False)
    import krx_login
    from pykrx.website.comm import auth
    monkeypatch.setattr(auth, "_auth_session", session)
    monkeypatch.setenv("KRX_ID", "x")
    monkeypatch.setenv("KRX_PW", "x")
    assert krx_login.ensure_login_or_disable() is ok
    assert ("KRX_PW" in os.environ) is ok      # 실패면 비워서 재로그인을 막는다
