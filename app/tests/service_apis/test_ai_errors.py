from app.services.ai_errors import (
    AI_BUSY,
    AI_CONFIG,
    AI_CONNECTION,
    AI_QUOTA,
    AI_UNAVAILABLE,
    DB_UNAVAILABLE,
    classify_error,
)


# anthropic·asyncpg 예외를 흉내 내는 시험용 예외(이름만 같으면 같은 원인으로 본다)
class APIConnectionError(Exception): ...
class APITimeoutError(APIConnectionError): ...
class AuthenticationError(Exception): ...
class RateLimitError(Exception): ...
class BadRequestError(Exception): ...
class PostgresConnectionError(Exception): ...


class _Status500(Exception):
    status_code = 529


def test_connection_error_is_ai_connection():
    assert classify_error(APIConnectionError("Connection error.")) is AI_CONNECTION
    assert classify_error(APITimeoutError("timeout")) is AI_CONNECTION


def test_bad_key_is_config_and_hides_key():
    info = classify_error(AuthenticationError("invalid x-api-key sk-ant-secret"))
    assert info is AI_CONFIG
    assert "sk-ant" not in info.message and "API" not in info.message


def test_rate_limit_and_overloaded_are_busy():
    assert classify_error(RateLimitError("429")) is AI_BUSY
    assert classify_error(_Status500("overloaded")) is AI_BUSY


def test_credit_balance_is_quota_but_other_bad_request_is_not():
    assert classify_error(BadRequestError("Your credit balance is too low")) is AI_QUOTA
    assert classify_error(BadRequestError("invalid request")) is AI_UNAVAILABLE


def test_db_down_is_db_unavailable():
    assert classify_error(ConnectionRefusedError(61, "Connection refused")) is DB_UNAVAILABLE
    assert classify_error(PostgresConnectionError("closed")) is DB_UNAVAILABLE


def test_unknown_error_is_generic():
    assert classify_error(ValueError("x")) is AI_UNAVAILABLE


def test_messages_are_distinct_and_503_except_generic():
    msgs = {i.message for i in (AI_CONNECTION, AI_CONFIG, AI_QUOTA, AI_BUSY, DB_UNAVAILABLE, AI_UNAVAILABLE)}
    assert len(msgs) == 6
    assert AI_UNAVAILABLE.status == 502 and AI_CONNECTION.status == 503
