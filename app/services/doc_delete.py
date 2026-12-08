"""서류 삭제와 건강정보 동의 철회. DB 함수가 기록·연쇄 삭제를 하고, 돌려받은 원본 파일 경로를 여기서 지운다."""
from __future__ import annotations

import os


def _pepper() -> str:
    pepper = os.getenv("HASH_PEPPER")
    if not pepper:
        raise RuntimeError("HASH_PEPPER_NOT_SET")
    return pepper


def _unlink(paths) -> int:
    from app.services import purge
    return sum(1 for p in paths if p and purge.delete_file(p, purge.UPLOAD_ROOT))


async def delete_document(uid: int, document_id) -> bool:
    """서류 한 건(안내서·시간표·대화방 포함)을 지운다. 본인 서류가 아니거나 없으면 False."""
    from tortoise.transactions import in_transaction
    pepper = _pepper()
    try:
        async with in_transaction() as tx:
            await tx.execute_query_dict("SELECT set_config('app.hash_pepper', $1, true)", [pepper])
            rows = await tx.execute_query_dict("SELECT fn_delete_document($1, $2) AS p", [uid, document_id])
            path = rows[0]["p"] if rows else None
    except Exception as e:  # noqa: BLE001
        if "DOCUMENT_NOT_FOUND" in str(e):
            return False
        raise
    _unlink([path])
    return True


async def withdraw_health_consent(uid: int) -> int:
    """건강 민감정보 동의를 전체 철회한다: 모든 서류·문서 없는 대화방·건강 프로필을 지운다. 지운 서류 수를 돌려준다."""
    from tortoise.transactions import in_transaction
    from app.repositories.document_repository import CONSENT_TERMS_VERSION
    pepper = _pepper()
    async with in_transaction() as tx:
        await tx.execute_query_dict("SELECT set_config('app.hash_pepper', $1, true)", [pepper])
        n = (await tx.execute_query_dict("SELECT count(*) AS n FROM documents WHERE user_id = $1", [uid]))[0]["n"]
        rows = await tx.execute_query_dict("SELECT fn_withdraw_health_consent($1, $2) AS p", [uid, CONSENT_TERMS_VERSION])
        paths = (rows[0]["p"] if rows else None) or []
    _unlink(paths)
    return int(n)


async def withdraw_user(uid: int) -> bool:
    """회원 탈퇴: 회원 정보와 모든 기록을 지운다(fn_withdraw_user). 회원이 없으면 False."""
    from tortoise.transactions import in_transaction
    pepper = _pepper()
    try:
        async with in_transaction() as tx:
            await tx.execute_query_dict("SELECT set_config('app.hash_pepper', $1, true)", [pepper])
            rows = await tx.execute_query_dict("SELECT fn_withdraw_user($1) AS p", [uid])
            paths = (rows[0]["p"] if rows else None) or []
    except Exception as e:  # noqa: BLE001
        if "USER_NOT_FOUND" in str(e):
            return False
        raise
    _unlink(paths)
    return True
