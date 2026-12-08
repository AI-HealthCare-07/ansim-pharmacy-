from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core import config
from app.models.users import User
from app.repositories.user_repository import UserRepository
from app.services.jwt import JwtService

security = HTTPBearer()
_optional_bearer = HTTPBearer(auto_error=False)

DEMO_USER_ID = 1  # AUTH_MODE=demo 일 때만 쓰는 고정 시연 사용자


async def get_request_user(credential: Annotated[HTTPAuthorizationCredentials, Depends(security)]) -> User:
    token = credential.credentials
    verified = JwtService().verify_jwt(token=token, token_type="access")
    user_id = verified.payload["user_id"]
    user = await UserRepository().get_user(user_id)
    if not user:
        raise HTTPException(detail="Authenticate Failed.", status_code=status.HTTP_401_UNAUTHORIZED)
    return user


async def current_user_id(
    credential: Annotated[HTTPAuthorizationCredentials | None, Depends(_optional_bearer)] = None,
) -> int:
    """문서·검토·안내·질문 API가 쓰는 현재 사용자 번호.

    AUTH_MODE=demo 이면 고정 사용자(1), 그 외(jwt)에는 Authorization 토큰의 사용자를 확인한다.
    토큰이 없거나 틀리면 401, 비활성 계정이면 423.
    """
    if config.AUTH_MODE == "demo":
        return DEMO_USER_ID
    if credential is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="로그인이 필요해요.")
    verified = JwtService().verify_jwt(token=credential.credentials, token_type="access")
    user = await UserRepository().get_user(verified.payload["user_id"])
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authenticate Failed.")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_423_LOCKED, detail="비활성화된 계정입니다.")
    return int(user.id)


CurrentUserId = Annotated[int, Depends(current_user_id)]
