from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core import config
from app.core.config import Env
from app.services import verify_demo

verify_router = APIRouter(prefix="/auth/verify", tags=["verify-demo"])


class StartRequest(BaseModel):
    method: str
    phone: str | None = None


class ConfirmRequest(BaseModel):
    verify_id: str
    code: str | None = None
    approve: bool | None = None
    ipin_id: str | None = None
    ipin_password: str | None = None


def _enabled() -> bool:
    return config.VERIFY_MODE == "demo" and config.ENV != Env.PROD


def _err(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error_code": code, "message": message})


@verify_router.post("/start")
async def start(req: StartRequest):
    if not _enabled():
        return _err("VERIFY_DISABLED", "본인확인 시연이 꺼져 있어요.", 404)
    try:
        return verify_demo.start(req.method, req.phone)
    except verify_demo.VerifyError as e:
        return _err(e.code, e.message, e.status)


@verify_router.post("/confirm")
async def confirm(req: ConfirmRequest):
    if not _enabled():
        return _err("VERIFY_DISABLED", "본인확인 시연이 꺼져 있어요.", 404)
    try:
        return verify_demo.confirm(req.verify_id, req.code, req.approve, req.ipin_id, req.ipin_password)
    except verify_demo.VerifyError as e:
        return _err(e.code, e.message, e.status)


@verify_router.get("/mode")
async def mode():
    return {"demo": _enabled()}
