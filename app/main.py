from dotenv import load_dotenv

load_dotenv()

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


def _register_db_handlers() -> None:
    """DB가 꺼져 있을 때 "오류 500" 대신 점검 안내를 보여 준다(원인은 로그에 남긴다)."""
    import logging

    from app.services.ai_errors import DB_UNAVAILABLE

    async def _db_down(request: Request, exc: Exception):
        logging.getLogger(__name__).error("DB 연결 실패: %s: %s", type(exc).__name__, exc)
        return JSONResponse(status_code=DB_UNAVAILABLE.status,
                            content={"error_code": DB_UNAVAILABLE.code, "message": DB_UNAVAILABLE.message})

    classes: list[type[Exception]] = [ConnectionRefusedError]
    try:
        from asyncpg.exceptions import PostgresConnectionError
        classes.append(PostgresConnectionError)
    except ImportError:
        pass
    try:
        from tortoise.exceptions import OperationalError
        classes.append(OperationalError)
    except ImportError:
        pass
    for cls in classes:
        app.add_exception_handler(cls, _db_down)


_register_db_handlers()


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


def _safe_errors(errors):
    """pydantic 오류 안의 예외 객체(ctx.error)를 문자열로 바꿔 JSON으로 보낼 수 있게 한다."""
    out = []
    for e in errors:
        e = dict(e)
        if isinstance(e.get("ctx"), dict):
            e["ctx"] = {k: (str(v) if isinstance(v, Exception) else v) for k, v in e["ctx"].items()}
        out.append(e)
    return out


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=400,
        content={
            "error_code": "VALIDATION_ERROR",
            "message": "요청 값이 올바르지 않습니다.",
            "details": _safe_errors(exc.errors()),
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

@app.on_event("startup")
async def warm_drug_search():
    """약 이름 검색(직접 추가 칸)의 첫 입력이 느리지 않게, 서버가 켜질 때 DB 검색을 한 번 미리 돌려 둔다(실패해도 서버는 계속 켜진다)."""
    import asyncio

    async def _warm():
        try:
            from tortoise import connections

            from app.services.matching import SQL_NAME, SQL_NAME_INGR

            await asyncio.sleep(1)  # DB 연결이 준비된 뒤
            conn = connections.get("default")
            for q in ("타이레놀", "아세트아미노펜"):
                await conn.execute_query_dict(SQL_NAME, [q])
            await conn.execute_query_dict(SQL_NAME_INGR, ["아세트아미노펜"])
            await conn.execute_query_dict(SQL_NAME_INGR, ["한약재"])  # 못 찾는 경우의 느린 경로도 데워 둔다
        except Exception:  # noqa: BLE001
            pass

    asyncio.create_task(_warm())


@app.on_event("startup")
async def start_purge_loop():
    """원본 사진·PDF를 24시간 뒤 지운다. 10분마다 기한이 지난 것을 찾는다(실패해도 서버는 계속 켜진다)."""
    import asyncio
    import logging

    from app.services import purge

    async def _loop():
        await asyncio.sleep(30)
        while True:
            try:
                r = await purge.purge_expired(apply=True)
                if r["files_deleted"] or r["orphans_deleted"]:
                    logging.getLogger(__name__).info("원본 정리: %s", r)
            except Exception as e:  # noqa: BLE001
                logging.getLogger(__name__).warning("원본 정리 실패(%s): %s", type(e).__name__, e)
            await asyncio.sleep(600)

    asyncio.create_task(_loop())
