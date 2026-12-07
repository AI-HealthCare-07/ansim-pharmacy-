from httpx import ASGITransport, AsyncClient
from starlette import status
from tortoise.contrib.test import TestCase

from app.main import app


class TestLoginAPI(TestCase):
    async def test_login_success(self):
        # 먼저 사용자 등록
        signup_data = {
            "email": "login_test@example.com",
            "password": "Password123!",
            "name": "로그인테스터",
            "gender": "F",
            "birth_date": "1995-05-05",
        }
        login_data = {"email": "login_test@example.com", "password": "Password123!"}

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json=signup_data)

            # 로그인 시도
            response = await client.post("/api/v1/auth/login", json=login_data)
        assert response.status_code == status.HTTP_200_OK
        assert "access_token" in response.json()
        # 쿠키 검증 대신 응답 헤더 확인
        assert any("refresh_token" in header for header in response.headers.get_list("set-cookie"))

    async def test_login_invalid_credentials(self):
        login_data = {"email": "nonexistent@example.com", "password": "WrongPassword123!"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/api/v1/auth/login", json=login_data)

        # AuthService.authenticate 에서 실패 시 HTTP_400_BAD_REQUEST 발생
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    async def test_login_wrong_password_and_logout(self):
        signup_data = {
            "email": "logout_test@example.com",
            "password": "Password123!",
            "name": "로그아웃테스터",
            "gender": "M",
            "birth_date": "1960-03-03",
        }
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            await client.post("/api/v1/auth/signup", json=signup_data)
            bad = await client.post("/api/v1/auth/login", json={"email": signup_data["email"], "password": "Wrong123!"})
            assert bad.status_code == status.HTTP_400_BAD_REQUEST
            # 이메일은 대소문자를 가리지 않는다
            ok = await client.post("/api/v1/auth/login", json={"email": "LOGOUT_test@example.com", "password": "Password123!"})
            assert ok.status_code == status.HTTP_200_OK
            out = await client.post("/api/v1/auth/logout")
        assert out.status_code == status.HTTP_200_OK
        assert any("refresh_token" in h for h in out.headers.get_list("set-cookie"))
