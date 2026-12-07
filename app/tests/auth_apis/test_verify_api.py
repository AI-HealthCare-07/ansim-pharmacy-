from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.core import config
from app.main import app
from app.services import verify_demo


class TestVerifyAPI(TestCase):
    async def _post(self, path, body):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            return await c.post(f"/api/v1/auth/verify/{path}", json=body)

    async def test_off_by_default(self):
        with patch.object(config, "VERIFY_MODE", "off"):
            r = await self._post("start", {"method": "card"})
        assert r.status_code == 404 and r.json()["error_code"] == "VERIFY_DISABLED"

    async def test_prod_never_runs_even_if_demo(self):
        with patch.object(config, "VERIFY_MODE", "demo"), patch.object(config, "ENV", "prod"):
            r = await self._post("start", {"method": "card"})
        assert r.status_code == 404

    async def test_phone_full_flow(self):
        verify_demo.reset()
        with patch.object(config, "VERIFY_MODE", "demo"):
            s = (await self._post("start", {"method": "phone", "phone": "010-0000-7777"})).json()
            bad = await self._post("confirm", {"verify_id": s["verify_id"], "code": "abcdef"})
            ok = await self._post("confirm", {"verify_id": s["verify_id"], "code": s["demo_code"]})
        assert bad.status_code == 400 and bad.json()["error_code"] == "VERIFY_WRONG"
        assert ok.status_code == 200 and ok.json()["verified"] is True
