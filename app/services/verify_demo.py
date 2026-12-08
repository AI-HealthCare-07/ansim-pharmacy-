"""본인확인 시연(가상). 실제 본인확인이 아니며 VERIFY_MODE=demo 일 때만 동작한다.

- 인증은 5분 안에 끝내야 하고, 5번까지 틀릴 수 있다. 전화번호·카드·ID는 저장하지 않는다.
- 진행 상태는 서버 메모리에만 둔다(시연용).
"""
from __future__ import annotations

import re
import secrets
import time
from dataclasses import dataclass

EXPIRE_SECONDS = 300
MAX_ATTEMPTS = 5
METHODS = ("phone", "card", "ipin")
DEMO_PHONE_RE = re.compile(r"^010-0000-\d{4}$")
DEMO_IPIN_ID = "demo-ipin"
DEMO_IPIN_PW = "demo-1234"


class VerifyError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


@dataclass
class _Session:
    method: str
    created: float
    code: str | None = None
    attempts: int = 0
    verified: bool = False


_STORE: dict[str, _Session] = {}


def _now() -> float:
    return time.time()


def reset() -> None:
    _STORE.clear()


def start(method: str, phone: str | None = None) -> dict:
    if method not in METHODS:
        raise VerifyError("VERIFY_METHOD", "지원하지 않는 인증 방법이에요.")
    s = _Session(method=method, created=_now())
    info: dict = {"method": method, "expires_in": EXPIRE_SECONDS, "demo": True,
                  "notice": "시연용 · 실제 본인확인이 아닙니다"}
    if method == "phone":
        if not phone or not DEMO_PHONE_RE.match(phone):
            raise VerifyError("PHONE_NOT_DEMO", "시연용 가상 번호(010-0000-0000 형식)만 쓸 수 있어요.")
        s.code = f"{secrets.randbelow(10**6):06d}"
        info["demo_code"] = s.code  # 문자를 보내지 않으므로 화면에 보여 준다(시연 전용)
    elif method == "card":
        info["issuer"] = "가상카드(시연)"
    else:
        info["demo_id"], info["demo_password"] = DEMO_IPIN_ID, DEMO_IPIN_PW
    verify_id = secrets.token_urlsafe(16)
    _STORE[verify_id] = s
    info["verify_id"] = verify_id
    return info


def _get(verify_id: str) -> _Session:
    s = _STORE.get(verify_id)
    if s is None:
        raise VerifyError("VERIFY_NOT_FOUND", "인증을 처음부터 다시 해 주세요.", 404)
    if _now() - s.created > EXPIRE_SECONDS:
        _STORE.pop(verify_id, None)
        raise VerifyError("VERIFY_EXPIRED", "시간이 지났어요. 인증을 다시 시작해 주세요.", 410)
    return s


def confirm(verify_id: str, code: str | None = None, approve: bool | None = None,
            ipin_id: str | None = None, ipin_password: str | None = None) -> dict:
    s = _get(verify_id)
    if s.method == "phone":
        ok = bool(code) and secrets.compare_digest(code.encode(), (s.code or "").encode())
    elif s.method == "card":
        ok = approve is True
    else:
        ok = ipin_id == DEMO_IPIN_ID and ipin_password == DEMO_IPIN_PW
    if not ok:
        s.attempts += 1
        if s.attempts >= MAX_ATTEMPTS:
            _STORE.pop(verify_id, None)
            raise VerifyError("VERIFY_TOO_MANY", "여러 번 틀렸어요. 인증을 처음부터 다시 해 주세요.", 429)
        left = MAX_ATTEMPTS - s.attempts
        raise VerifyError("VERIFY_WRONG", f"확인되지 않았어요. {left}번 더 해 볼 수 있어요.")
    s.verified = True
    return {"verified": True, "verify_token": verify_id, "demo": True}


def consume(verify_token: str) -> bool:
    """가입 같은 다음 단계에서 인증이 끝났는지 한 번만 확인한다."""
    s = _STORE.get(verify_token)
    if s is None or not s.verified or _now() - s.created > EXPIRE_SECONDS:
        return False
    _STORE.pop(verify_token, None)
    return True
