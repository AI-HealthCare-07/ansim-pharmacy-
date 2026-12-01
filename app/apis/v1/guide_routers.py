"""안내서 API(12/4 시연판): 확인한 약의 공식 자료 원문을 모아 보여 준다. AI·모델 호출 없음.

- G2 상당: GET /documents/{document_id}/guide  (저장 없이 그때그때 조립. guides 테이블·AI 풀어쓰기는 12/4 이후)
- 확인(약 연결)이 끝난 줄만 쓴다: matched_item_seq 있음, 'AI 안내 제외'가 아님.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from tortoise import connections

from app.apis.v1.document_routers import DEMO_USER_ID
from app.apis.v1.review_routers import medicine_status
from app.services.guide_builder import assemble_guide
from app.services.inactive_status import official_status
from app.services.guide_builder import permit_paragraphs
from app.services.schedule_builder import build_schedule, build_table

guide_router = APIRouter(prefix="/documents", tags=["guides"])

SQL_ITEMS = """
SELECT item_id, line_no, drug_name, matched_item_seq::text AS item_seq, ai_excluded, confirmed_by
  FROM document_items WHERE document_id = $1 ORDER BY line_no
"""
SQL_MED = """
SELECT m.item_name, m.entp_name, d.ee_doc_data AS ee, d.ud_doc_data AS ud, d.storage_method AS storage, d.change_date
  FROM medicines m LEFT JOIN medicine_permit_detail d ON d.item_seq = m.item_seq::text
 WHERE m.item_seq = $1::item_seq_t
"""
SQL_WARN = """
SELECT warning_type, article_title, sentence, is_emergency, life_flags
  FROM drug_warnings WHERE item_seq = $1::item_seq_t ORDER BY article_seq, sentence_seq
"""
SQL_SCHEDULE_ITEMS = """
SELECT di.item_id, di.drug_name, di.matched_item_seq::text AS item_seq, m.item_name, di.dose_per_time, di.dose_unit, di.times_per_day,
       di.total_days, di.timing_text, di.include_in_analysis
  FROM document_items di LEFT JOIN medicines m ON m.item_seq = di.matched_item_seq
 WHERE di.document_id = $1 ORDER BY di.line_no
"""
SQL_DUR_ITEMS = "SELECT dur_type, prohbt_content, remark, notification_date FROM fn_dur_items_for_medicine($1::text)"
SQL_PAIRS = "SELECT * FROM fn_dur_pairs_for_items($1::text[])"


@guide_router.get("/{document_id}/guide")
async def get_guide(document_id: uuid.UUID, other_meds: str | None = None):
    conn = connections.get("default")
    doc = await conn.execute_query_dict(
        "SELECT status FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, DEMO_USER_ID])
    if not doc:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    rows = await conn.execute_query_dict(SQL_ITEMS, [document_id])
    items, skipped = [], []
    for r in rows:
        if r["ai_excluded"]:
            skipped.append({"drug_name": r["drug_name"], "reason": "AI 안내를 받지 않기로 하신 약이에요"})
            continue
        if not r["item_seq"]:
            st = await official_status(conn, r["drug_name"])  # 약을 고르지 않고 공식 허가 상태만 알린다
            why = (st["note"] + " 오래된 문서라면 지금은 약 정보를 확인할 수 없어요." if st
                   else "우리가 가진 약 정보에서 이 이름의 약을 찾지 못했어요.")
            skipped.append({"drug_name": r["drug_name"], "reason": "연결된 약이 없어서 안내할 수 없어요. " + why})
            continue
        med = await conn.execute_query_dict(SQL_MED, [r["item_seq"]])
        if not med:
            skipped.append({"drug_name": r["drug_name"], "reason": "공식 자료에서 이 약을 찾지 못했어요"})
            continue
        m = med[0]
        warnings = await conn.execute_query_dict(SQL_WARN, [r["item_seq"]])
        dur_items = await conn.execute_query_dict(SQL_DUR_ITEMS, [r["item_seq"]])
        items.append({
            "item_id": r["item_id"], "drug_name": r["drug_name"], "item_seq": r["item_seq"],
            "item_name": m["item_name"], "entp_name": m["entp_name"], "ee": m["ee"], "ud": m["ud"],
            "storage": m["storage"], "change_date": m["change_date"],
            "warnings": warnings, "dur_items": dur_items,
            "status": await medicine_status(conn, r["item_seq"]),
        })
    pairs = []
    seqs = [i["item_seq"] for i in items]
    if len(seqs) >= 2:
        pairs = await conn.execute_query_dict(SQL_PAIRS, [seqs])
    return {"document_id": str(document_id), **assemble_guide(items, pairs, skipped, other_meds if other_meds in ("yes", "no", "later") else None)}


@guide_router.get("/{document_id}/schedule")
async def get_schedule(document_id: uuid.UUID):
    """복약 시간표(규칙만, 저장 없음). AI 안내를 받지 않기로 한 약도 시간표에는 들어간다(D-14)."""
    conn = connections.get("default")
    doc = await conn.execute_query_dict(
        "SELECT status FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, DEMO_USER_ID])
    if not doc:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    rows = await conn.execute_query_dict(SQL_SCHEDULE_ITEMS, [document_id])
    vd = await conn.execute_query_dict("SELECT visit_date FROM documents WHERE document_id = $1", [document_id])
    seqs = sorted({r["item_seq"] for r in rows if r["item_seq"] and r.get("include_in_analysis") is not False})
    pair_rows, usage = [], {}
    if len(seqs) >= 2:
        pair_rows = await conn.execute_query_dict(SQL_PAIRS, [seqs])
    for r in rows:
        if r["item_seq"] and r.get("include_in_analysis") is not False:
            d = await conn.execute_query_dict("SELECT ud_doc_data AS ud FROM medicine_permit_detail WHERE item_seq = $1", [r["item_seq"]])
            usage[r["item_id"]] = permit_paragraphs(d[0]["ud"]) if d else []
    table = build_table(rows, vd[0]["visit_date"] if vd else None, pair_rows, usage)
    return {"document_id": str(document_id), **build_schedule(rows), "table": table}
