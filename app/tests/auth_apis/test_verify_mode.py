from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app


class TestVerifyMode(TestCase):
    async def _mode(self):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            return (await c.get("/api/v1/auth/verify/mode")).json()

    async def test_mode_off_and_demo(self):
        with patch.object(config, "VERIFY_MODE", "off"):
            assert await self._mode() == {"demo": False}
        with patch.object(config, "VERIFY_MODE", "demo"):
            assert await self._mode() == {"demo": True}
