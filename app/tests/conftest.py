import asyncio
from collections.abc import Generator
from typing import Any
from unittest.mock import Mock, patch

import pytest
import pytest_asyncio
from _pytest.fixtures import FixtureRequest
from tortoise import generate_config
from tortoise.contrib.test import finalizer, initializer

from app.core import config
from app.core.db.databases import TORTOISE_APP_MODELS

TEST_BASE_URL = "http://test"
TEST_DB_LABEL = "models"
TEST_DB_TZ = "Asia/Seoul"


def get_test_db_config() -> dict[str, Any]:
    tortoise_config = generate_config(
        db_url=f"postgres://{config.POSTGRES_USER}:{config.POSTGRES_PASSWORD}@{config.POSTGRES_HOST}:{config.POSTGRES_PORT}/test",
        app_modules={TEST_DB_LABEL: TORTOISE_APP_MODELS},
        connection_label=TEST_DB_LABEL,
        testing=True,
    )
    tortoise_config["timezone"] = TEST_DB_TZ

    return tortoise_config


_SESSION_LOOP: asyncio.AbstractEventLoop | None = None


@pytest.fixture(scope="session", autouse=True)
def initialize(request: FixtureRequest) -> Generator[None, None]:
    global _SESSION_LOOP
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    with patch("tortoise.contrib.test.getDBConfig", Mock(return_value=get_test_db_config())):
        initializer(modules=TORTOISE_APP_MODELS)
    # initializer()는 위에서 만든 루프와 별개로 새 루프를 만들어 현재 루프로 지정한다.
    # DB 연결은 그 루프에 묶이므로, 초기화 뒤의 '현재 루프'를 세션 루프로 기록한다.
    _SESSION_LOOP = asyncio.get_event_loop()
    yield
    finalizer()
    _SESSION_LOOP.close()
    loop.close()


@pytest_asyncio.fixture(autouse=True, scope="session")  # type: ignore[type-var]
def event_loop() -> None:
    pass


def _ensure_current_loop() -> None:
    """현재 이벤트 루프가 비어 있을 때만 세션 루프로 채운다(이미 있으면 건드리지 않는다)."""
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        if _SESSION_LOOP is not None and not _SESSION_LOOP.is_closed():
            asyncio.set_event_loop(_SESSION_LOOP)


@pytest.fixture(autouse=True)
def _restore_session_event_loop() -> Generator[None, None]:
    """asyncio.run()을 쓰는 테스트가 끝나면 '현재 이벤트 루프'가 비워진다.
    테스트 전후로, 루프가 비어 있을 때만 세션 루프로 되돌린다."""
    _ensure_current_loop()
    yield
    _ensure_current_loop()


@pytest.fixture(autouse=True)
def _asyncio_run_on_session_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """service_apis 테스트의 asyncio.run()은 끝날 때 '현재 이벤트 루프'를 지워 뒤의 DB 테스트를 깨뜨린다.
    테스트 중에는 asyncio.run()이 세션 루프에서 실행되도록 바꿔, 루프가 지워지는 일 자체를 없앤다."""
    if _SESSION_LOOP is None:
        return

    def _run(coro: Any, *, debug: bool | None = None, loop_factory: Any = None) -> Any:
        return _SESSION_LOOP.run_until_complete(coro)

    monkeypatch.setattr(asyncio, "run", _run)
