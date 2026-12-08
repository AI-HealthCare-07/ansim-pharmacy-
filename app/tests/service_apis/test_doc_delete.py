import asyncio
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from tortoise.contrib.test import TestCase

from app.dependencies.security import current_user_id
from app.main import app
from app.services import doc_delete


class _Tx:
    def __init__(self, path=None, missing=False, paths=()):
        self.path, self.missing, self.paths, self.calls = path, missing, list(paths), []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def execute_query_dict(self, sql, params=None):
        self.calls.append(sql)
        if "fn_delete_document" in sql:
            if self.missing:
                raise Exception("DOCUMENT_NOT_FOUND")
            return [{"p": self.path}]
        if "fn_withdraw_health_consent" in sql:
            return [{"p": self.paths}]
        if "count(*)" in sql:
            return [{"n": 2}]
        return []


def _setup(monkeypatch, tmp_path, tx):
    monkeypatch.setenv("HASH_PEPPER", "p")
    monkeypatch.setattr("tortoise.transactions.in_transaction", lambda: tx)
    monkeypatch.setattr("app.services.purge.UPLOAD_ROOT", tmp_path)


def test_delete_removes_file_and_sets_pepper(monkeypatch, tmp_path):
    f = tmp_path / "a.png"
    f.write_bytes(b"x")
    tx = _Tx(path=str(f))
    _setup(monkeypatch, tmp_path, tx)
    assert asyncio.run(doc_delete.delete_document(1, uuid4())) is True
    assert not f.exists() and "set_config" in tx.calls[0]


def test_delete_missing_document_is_false(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, _Tx(missing=True))
    assert asyncio.run(doc_delete.delete_document(1, uuid4())) is False


def test_delete_requires_pepper(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, _Tx())
    monkeypatch.delenv("HASH_PEPPER")
    with pytest.raises(RuntimeError):
        asyncio.run(doc_delete.delete_document(1, uuid4()))


def test_file_outside_upload_root_is_never_deleted(monkeypatch, tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("keep")
    root = tmp_path / "uploads"
    root.mkdir()
    _setup(monkeypatch, root, _Tx(path=str(outside)))
    assert asyncio.run(doc_delete.delete_document(1, uuid4())) is True
    assert outside.exists()


def test_withdraw_counts_and_deletes_files(monkeypatch, tmp_path):
    a, b = tmp_path / "a.png", tmp_path / "b.png"
    a.write_bytes(b"1"); b.write_bytes(b"2")
    _setup(monkeypatch, tmp_path, _Tx(paths=[str(a), str(b)]))
    assert asyncio.run(doc_delete.withdraw_health_consent(1)) == 2
    assert not a.exists() and not b.exists()


class TestPrivacyAPI(TestCase):
    async def _call(self, method, path, **patches):
        app.dependency_overrides[current_user_id] = lambda: 1
        try:
            with patch("app.apis.v1.privacy_routers.delete_document", AsyncMock(return_value=patches.get("doc", True))), \
                 patch("app.apis.v1.privacy_routers.withdraw_health_consent", AsyncMock(return_value=3)):
                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
                    return await c.request(method, path)
        finally:
            app.dependency_overrides.pop(current_user_id, None)

    async def test_delete_document_ok_and_404(self):
        r = await self._call("DELETE", f"/api/v1/documents/{uuid4()}")
        assert r.status_code == 200 and r.json()["deleted"] is True
        r = await self._call("DELETE", f"/api/v1/documents/{uuid4()}", doc=False)
        assert r.status_code == 404 and r.json()["error_code"] == "NOT_FOUND"

    async def test_withdraw_health_consent(self):
        r = await self._call("DELETE", "/api/v1/users/me/health-consent")
        assert r.status_code == 200 and r.json()["deleted_documents"] == 3
