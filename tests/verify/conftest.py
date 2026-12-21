"""검증 테스트 공용 설정 (2026-12-18, 사용자 "검증 아이디어와 방안을 구축한다음에 테스트 돌려").

- 빠른 검증은 기본 `python -m pytest tests` 에 같이 돈다.
- 오래 걸리는 전체 명단·여러 시드 검증은 `@pytest.mark.slow` 이고 LIMBUS_VERIFY_FULL=1 일 때만 돈다.
- 검증 결과 표(어긋난 인격 목록 등)는 LIMBUS_VERIFY_OUT (기본 /tmp/limbus_verify_out) 에 남긴다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "pipeline"))

import pytest  # noqa: E402

FULL = os.environ.get("LIMBUS_VERIFY_FULL") == "1"
OUT = os.environ.get("LIMBUS_VERIFY_OUT", "/tmp/limbus_verify_out")


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: 전체 명단·여러 시드 검증 (LIMBUS_VERIFY_FULL=1 일 때만)")


def pytest_collection_modifyitems(config, items):
    if FULL:
        return
    skip = pytest.mark.skip(reason="LIMBUS_VERIFY_FULL=1 일 때만")
    for it in items:
        if "slow" in it.keywords:
            it.add_marker(skip)


@pytest.fixture(scope="session")
def env():
    import simenv
    simenv.setup()
    return simenv


@pytest.fixture(scope="session")
def outdir():
    os.makedirs(OUT, exist_ok=True)
    return OUT
