"""원본 사진·PDF의 보관 기한(24시간) 삭제.

- DB에서 기한(purge_after)이 지난 문서는 fn_purge_original()로 경로와 글자 원문을 비우고 파일을 지운다.
- 업로드 폴더 안에서 DB 어디에도 없는 하루 넘은 파일(고아 파일)도 지운다.
- 업로드 폴더 밖의 경로는 지우지 않는다. apply=False이면 아무것도 지우지 않고 개수만 센다.
"""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from app.services.documents import UPLOAD_ROOT

log = logging.getLogger(__name__)
MAX_AGE_SECONDS = 24 * 3600


def inside_root(path: Path, root: Path = UPLOAD_ROOT) -> bool:
    try:
        return root.resolve() in path.resolve().parents
    except OSError:
        return False


def delete_file(path_str: str, root: Path = UPLOAD_ROOT) -> bool:
    p = Path(path_str)
    if not inside_root(p, root):
        return False
    p.unlink(missing_ok=True)
    return True


def find_orphans(root: Path, known: set[str], now: float | None = None, max_age: int = MAX_AGE_SECONDS) -> list[Path]:
    now = time.time() if now is None else now
    if not root.exists():
        return []
    out = []
    for p in root.rglob("*"):
        if p.is_file() and str(p.resolve()) not in known and now - p.stat().st_mtime > max_age:
            out.append(p)
    return out


async def purge_expired(apply: bool = True, limit: int = 200, root: Path = UPLOAD_ROOT) -> dict:
    from tortoise import connections
    from tortoise.transactions import in_transaction

    conn = connections.get("default")
    rows = await conn.execute_query_dict(
        "SELECT document_id FROM documents WHERE original_deleted_at IS NULL AND storage_path IS NOT NULL"
        " AND purge_after < now() ORDER BY purge_after LIMIT $1", [limit])
    result = {"expired_documents": len(rows), "files_deleted": 0, "orphans": 0, "orphans_deleted": 0, "applied": apply}
    if apply and rows:
        pepper = os.getenv("HASH_PEPPER")
        if not pepper:
            raise RuntimeError("HASH_PEPPER_NOT_SET")
        for r in rows:
            try:
                async with in_transaction() as tx:
                    await tx.execute_query_dict("SELECT set_config('app.hash_pepper', $1, true)", [pepper])
                    out = await tx.execute_query_dict("SELECT fn_purge_original($1) AS path", [r["document_id"]])
            except Exception as e:  # noqa: BLE001
                log.warning("원본 삭제 실패 %s: %s", r["document_id"], type(e).__name__)
                continue
            path = out[0]["path"] if out else None
            if path and delete_file(path, root):
                result["files_deleted"] += 1
    known_rows = await conn.execute_query_dict("SELECT storage_path FROM documents WHERE storage_path IS NOT NULL")
    known = {str(Path(k["storage_path"]).resolve()) for k in known_rows}
    orphans = find_orphans(root, known)
    result["orphans"] = len(orphans)
    if apply:
        for p in orphans:
            if delete_file(str(p), root):
                result["orphans_deleted"] += 1
    return result
