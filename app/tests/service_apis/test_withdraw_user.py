import asyncio
from unittest.mock import AsyncMock, patch

from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.core import config
from app.dependencies.security import current_user_id
from app.main import app
from app.services import doc_delete


class _Tx:
    def __init__(self, paths=(), missing=False):
        self.paths, self.missing = list(paths), missing

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def execute_query_dict(self, sql, params=None):
        if "fn_withdraw_user" in sql:
            if self.missing:
                raise Exception("USER_NOT_FOUND")
            return [{"p": self.paths}]
        return []


def test_withdraw_user_deletes_files(monkeypatch, tmp_path):
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    monkeypatch.setenv("HASH_PEPPER", "p")
    monkeypatch.setattr("tortoise.transactions.in_transaction", lambda: _Tx([str(f)]))
    monkeypatch.setattr("app.services.purge.UPLOAD_ROOT", tmp_path)
    assert asyncio.run(doc_delete.withdraw_user(1)) is True and not f.exists()


def test_withdraw_user_not_found(monkeypatch, tmp_path):
    monkeypatch.setenv("HASH_PEPPER", "p")
    monkeypatch.setattr("tortoise.transactions.in_transaction", lambda: _Tx(missing=True))
    assert asyncio.run(doc_delete.withdraw_user(1)) is False


class TestWithdrawAPI(TestCase):
    async def _post(self, body, mode="jwt", ok=True):
        app.dependency_overrides[current_user_id] = lambda: 1
        try:
            with patch.object(config, "AUTH_MODE", mode), \
                 patch("app.apis.v1.privacy_routers.withdraw_user", AsyncMock(return_value=ok)) as m:
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                    return await c.post("/api/v1/users/me/withdrawal", json=body), m
        finally:
            app.dependency_overrides.pop(current_user_id, None)

    async def test_demo_mode_is_blocked(self):
        r, m = await self._post({"confirm": "탈퇴"}, mode="demo")
        assert r.status_code == 403 and r.json()["error_code"] == "DEMO_MODE" and not m.called

    async def test_confirm_word_required(self):
        r, m = await self._post({"confirm": "네"})
        assert r.status_code == 400 and not m.called

    async def test_success_clears_cookie(self):
        r, m = await self._post({"confirm": "탈퇴"})
        assert r.status_code == 200 and r.json()["deleted"] is True and m.called
        assert "refresh_token" in r.headers.get("set-cookie", "")
