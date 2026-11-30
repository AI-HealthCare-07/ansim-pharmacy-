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
