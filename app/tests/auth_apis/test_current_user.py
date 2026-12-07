"""문서·검토·안내·질문 API가 쓰는 current_user_id: 토큰의 사용자만 인정하고, demo 모드에서만 고정 사용자."""
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from tortoise.contrib.test import TestCase

from app.dependencies.security import DEMO_USER_ID, current_user_id
from app.models.users import User
from app.services.jwt import JwtService


def _bearer(token) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=str(token))


class TestCurrentUserId(TestCase):
    async def _user(self, email: str, status: str = "ACTIVE") -> User:
        return await User.create(email=email, hashed_password="x", name="테스터", gender="M", birth_year=1960, status=status)

    async def test_jwt_mode_returns_token_owner(self):
        a = await self._user("a@example.com")
        b = await self._user("b@example.com")
        with patch("app.dependencies.security.config.AUTH_MODE", "jwt"):
            assert await current_user_id(_bearer(JwtService().create_access_token(a))) == a.id
            assert await current_user_id(_bearer(JwtService().create_access_token(b))) == b.id

    async def test_jwt_mode_without_token_is_401(self):
        with patch("app.dependencies.security.config.AUTH_MODE", "jwt"):
            try:
                await current_user_id(None)
            except HTTPException as e:
                assert e.status_code == 401
            else:
                raise AssertionError("401 이어야 해요")

    async def test_jwt_mode_bad_token_is_rejected(self):
        with patch("app.dependencies.security.config.AUTH_MODE", "jwt"):
            try:
                await current_user_id(_bearer("not-a-token"))
            except HTTPException as e:
                assert e.status_code in (400, 401)
            else:
                raise AssertionError("거절돼야 해요")

    async def test_refresh_token_is_not_accepted_as_access(self):
        u = await self._user("r@example.com")
        refresh = JwtService().create_refresh_token(u)
        with patch("app.dependencies.security.config.AUTH_MODE", "jwt"):
            try:
                await current_user_id(_bearer(refresh))
            except HTTPException as e:
                assert e.status_code in (400, 401)
            else:
                raise AssertionError("리프레시 토큰으로는 들어올 수 없어요")

    async def test_locked_account_is_423(self):
        u = await self._user("l@example.com", status="LOCKED")
        with patch("app.dependencies.security.config.AUTH_MODE", "jwt"):
            try:
                await current_user_id(_bearer(JwtService().create_access_token(u)))
            except HTTPException as e:
                assert e.status_code == 423
            else:
                raise AssertionError("423 이어야 해요")

    async def test_demo_mode_is_fixed_user(self):
        with patch("app.dependencies.security.config.AUTH_MODE", "demo"):
            assert await current_user_id(None) == DEMO_USER_ID
