"""서류 한 건을 DB 함수(fn_delete_document)로 지우고, 원본 파일도 지운다. 막힌 서류와 삭제 API가 함께 쓴다."""
from __future__ import annotations

import os


async def delete_document(uid: int, document_id) -> bool:
    from tortoise import connections
    from tortoise.transactions import in_transaction
    from app.services.purge import delete_file
    pepper = os.getenv("HASH_PEPPER")
    if not pepper:
        raise RuntimeError("HASH_PEPPER_NOT_SET")
    path = None
    try:
        async with in_transaction() as tx:
            await tx.execute_query_dict("SELECT set_config('app.hash_pepper', $1, true)", [pepper])
            rows = await tx.execute_query_dict("SELECT fn_delete_document($1, $2) AS p", [uid, document_id])
            path = rows[0]["p"] if rows else None
    except Exception as e:  # noqa: BLE001
        if "DOCUMENT_NOT_FOUND" in str(e):
            return False
        raise
    if path:
        delete_file(path)
    return True
