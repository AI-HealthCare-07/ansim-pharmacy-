from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from pathlib import Path

from fastapi.responses import FileResponse, ORJSONResponse, JSONResponse

from app.apis.v1 import v1_routers
from app.core.db.databases import initialize_tortoise

app = FastAPI(
    default_response_class=ORJSONResponse, docs_url="/api/docs", redoc_url="/api/redoc", openapi_url="/api/openapi.json"
)
initialize_tortoise(app)

app.include_router(v1_routers)


@app.on_event("startup")
async def warm_embedding_model():
    """직접 물어보기의 첫 질문이 느리지 않게, 서버가 켜질 때 모델을 미리 올려 둔다(실패해도 서버는 계속 켜진다)."""
    import asyncio

    from app.services import retrieval

    async def _warm():
        try:
            await asyncio.to_thread(retrieval._load)
        except Exception:  # noqa: BLE001
            pass

    asyncio.create_task(_warm())


@app.get("/app", include_in_schema=False)
async def review_page():
    """확인·수정 화면(시연용 한 장)."""
    return FileResponse(Path(__file__).parent / "static" / "review.html")


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={
            "error_code": "VALIDATION_ERROR",
            "message": "요청 값이 올바르지 않습니다.",
            "details": exc.errors(),
        },
    )


@app.on_event("startup")
async def warm_ocr_engine():
    """첫 사진 읽기가 느리지 않게, 글자 읽기 엔진도 서버가 켜질 때 미리 만든다(실패해도 서버는 계속 켜진다)."""
    import asyncio

    from app.services.ocr import get_engine

    async def _warm():
        try:
            await asyncio.to_thread(get_engine, False)
        except Exception:  # noqa: BLE001
            pass

    asyncio.create_task(_warm())
