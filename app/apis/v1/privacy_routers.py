"""서류 삭제(USR-006)와 건강정보 동의 철회(U2). 지우면 되돌릴 수 없다."""
import uuid

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from pydantic import BaseModel

from app.core import config
from app.dependencies.security import CurrentUserId
from app.services.doc_delete import delete_document, withdraw_health_consent, withdraw_user

privacy_router = APIRouter(tags=["privacy"])


def _err(status: int, code: str, msg: str):
    return JSONResponse(status_code=status, content={"error_code": code, "message": msg})


@privacy_router.delete("/documents/{document_id}")
async def remove_document(uid: CurrentUserId, document_id: uuid.UUID):
    """서류 한 건과 그에 딸린 안내서·시간표·대화방, 원본 사진을 지운다."""
    try:
        ok = await delete_document(uid, document_id)
    except RuntimeError:
        return _err(503, "SERVER_NOT_READY", "서버 설정이 끝나지 않아 지금은 지울 수 없어요. 잠시 뒤 다시 시도해 주세요.")
    if not ok:
        return _err(404, "NOT_FOUND", "문서를 찾을 수 없어요.")
    return {"document_id": str(document_id), "deleted": True, "message": "서류와 관련 기록을 지웠어요."}


@privacy_router.delete("/users/me/health-consent")
async def withdraw_consent(uid: CurrentUserId):
    """건강 민감정보 동의를 철회하고, 올린 모든 서류와 관련 기록을 지운다."""
    try:
        n = await withdraw_health_consent(uid)
    except RuntimeError:
        return _err(503, "SERVER_NOT_READY", "서버 설정이 끝나지 않아 지금은 처리할 수 없어요. 잠시 뒤 다시 시도해 주세요.")
    return {"deleted_documents": n, "message": "건강정보 동의를 철회하고 올린 서류와 관련 기록을 모두 지웠어요."}


class _WithdrawBody(BaseModel):
    confirm: str = ""


@privacy_router.post("/users/me/withdrawal")
async def withdraw_account(uid: CurrentUserId, body: _WithdrawBody):
    """회원 탈퇴: 회원 정보와 모든 기록을 지운다. '탈퇴'라고 입력해야 진행한다."""
    if config.AUTH_MODE == "demo":
        return _err(403, "DEMO_MODE", "시연 모드에서는 탈퇴할 수 없어요.")
    if body.confirm.strip() != "탈퇴":
        return _err(400, "CONFIRM_REQUIRED", "탈퇴하려면 '탈퇴'라고 입력해 주세요.")
    try:
        ok = await withdraw_user(uid)
    except RuntimeError:
        return _err(503, "SERVER_NOT_READY", "서버 설정이 끝나지 않아 지금은 처리할 수 없어요. 잠시 뒤 다시 시도해 주세요.")
    if not ok:
        return _err(404, "NOT_FOUND", "회원 정보를 찾을 수 없어요.")
    resp = JSONResponse(content={"deleted": True, "message": "탈퇴했어요. 회원 정보와 모든 기록을 지웠어요."})
    resp.delete_cookie(key="refresh_token", domain=config.COOKIE_DOMAIN or None)
    return resp
