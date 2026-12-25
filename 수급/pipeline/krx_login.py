# -*- coding: utf-8 -*-
"""
KRX 로그인 확인 — run_weekly.bat이 수집 전에 한 번 실행한다.

왜 필요한가 (2026-12-25 사고):
    계정이 없어진 줄 모르고 수집을 돌렸는데, pykrx가 KRX를 부를 때마다 로그인을
    다시 시도해 실패가 수백 번 쌓였고 화면에는 아무 표시도 없었다.

동작: 로그인에 실패해도 수집은 막지 않는다 (당시 로그인 없이도 조회가 됐음).
      대신 화면에 알리고, 반복 로그인 시도를 끈다.
종료 코드: 0 = 로그인 성공, 1 = 실패
"""
import contextlib
import io
import os
import sys


def ensure_login_or_disable() -> bool:
    """로그인 성공 여부를 반환. 실패면 이 프로세스에서 재시도를 끈다.

    pykrx는 import할 때 한 번 로그인한다. 실패하면 세션이 None으로 남고,
    환경 변수가 있는 한 호출마다 다시 시도하므로 환경 변수를 비워 막는다.
    """
    # pykrx가 로그인 ID를 출력하므로 화면·로그에 남지 않게 가린다
    with contextlib.redirect_stdout(io.StringIO()):
        from pykrx.website.comm import auth, webio  # noqa: F401 (webio가 로그인을 수행)
    if auth._auth_session is not None:
        return True
    os.environ.pop("KRX_ID", None)
    os.environ.pop("KRX_PW", None)
    return False


if __name__ == "__main__":
    sys.exit(0 if ensure_login_or_disable() else 1)
