"""AI 호출·DB 연결 실패를 원인별로 나눠, 사용자에게 보일 문구와 상태 코드를 정한다.

- 사용자에게는 이해하기 쉬운 문구만 보이고, 키·내부 주소 같은 내용은 말하지 않는다.
- 실제 원인(예외 종류와 메시지)은 운영 로그에 남긴다.
- anthropic·asyncpg 모듈을 직접 가져오지 않고 예외 클래스 이름으로 가려서, 라이브러리가 없어도 동작하고 시험하기 쉽다.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorInfo:
    code: str
    status: int
    message: str


AI_CONNECTION = ErrorInfo("AI_CONNECTION", 503, "AI 서비스에 연결하지 못했어요. 인터넷 연결을 확인하고 잠시 뒤 다시 시도해 주세요.")
AI_CONFIG = ErrorInfo("AI_CONFIG", 503, "서비스 설정에 문제가 있어요. 운영자에게 알려 주세요.")
AI_QUOTA = ErrorInfo("AI_QUOTA", 503, "서비스 이용 한도에 도달했어요. 운영자에게 알려 주세요.")
AI_BUSY = ErrorInfo("AI_BUSY", 503, "지금 이용이 많아요. 잠시 뒤 다시 시도해 주세요.")
DB_UNAVAILABLE = ErrorInfo("DB_UNAVAILABLE", 503, "서비스 점검 중이에요. 잠시 뒤 다시 시도해 주세요.")
AI_UNAVAILABLE = ErrorInfo("AI_UNAVAILABLE", 502, "AI 응답을 받지 못했어요. 잠시 뒤 다시 시도해 주세요.")

_CONNECTION = {"APIConnectionError", "APITimeoutError", "ConnectError", "ConnectTimeout", "ReadTimeout", "TimeoutError"}
_CONFIG = {"AuthenticationError", "PermissionDeniedError", "NotFoundError"}
_BUSY = {"RateLimitError", "InternalServerError", "OverloadedError", "ServiceUnavailableError"}
_DB = {"ConnectionRefusedError", "PostgresConnectionError", "CannotConnectNowError", "ConnectionDoesNotExistError",
       "OperationalError", "InterfaceError", "ConnectionFailure"}


def _names(exc: BaseException) -> set[str]:
    return {c.__name__ for c in type(exc).__mro__}


def classify_error(exc: BaseException) -> ErrorInfo:
    """예외를 원인별 안내로 바꾼다. 알 수 없으면 일반 안내(AI_UNAVAILABLE)."""
    names = _names(exc)
    if names & _DB:
        return DB_UNAVAILABLE
    if names & _CONFIG:
        return AI_CONFIG
    if names & _BUSY:
        return AI_BUSY
    if "BadRequestError" in names and "credit" in str(exc).lower():
        return AI_QUOTA
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and status >= 500:
        return AI_BUSY
    if names & _CONNECTION:
        return AI_CONNECTION
    return AI_UNAVAILABLE
