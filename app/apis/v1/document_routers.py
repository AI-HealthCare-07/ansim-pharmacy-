from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

from app.dependencies.security import CurrentUserId
from app.services.documents import MAX_BYTES, UploadError, save_upload


document_router = APIRouter(prefix="/documents", tags=["documents"])


@document_router.post("", status_code=201)
async def upload_document(uid: CurrentUserId,
    request: Request,
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    consent_document_processing: bool = Form(False),
    consent_health_sensitive: bool = Form(False),
):
    raw = await file.read(MAX_BYTES + 1)  # 20MB를 넘는지만 알면 되므로 그 이상은 읽지 않는다
    try:
        return await save_upload(
            user_id=uid, doc_type=doc_type, filename=file.filename, raw=raw,
            consent_document_processing=consent_document_processing,
            consent_health_sensitive=consent_health_sensitive,
            user_agent=request.headers.get("user-agent"),
        )
    except UploadError as e:
        return JSONResponse(status_code=e.status, content={"error_code": e.code, "message": e.message})


import json as _json
import uuid as _uuid

from app.repositories import document_repository as _repo
from app.services.ai_errors import classify_error
from app.services.structuring import StructuringError, structure_ocr
from app.services.matching import match_document

STRUCT_ERR_STATUS = {"PII_RESIDUAL": 422, "NO_API_KEY": 503, "STRUCTURE_INVALID": 502}


@document_router.post("/{document_id}/structure")
async def structure_document(uid: CurrentUserId, document_id: _uuid.UUID):
    row = await _repo.get_for_structure(document_id, uid)
    if row is None:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    if row.get("source_track") != "A_PDF_PARSE" and row.get("owner_check") not in ("CONFIRMED_AUTO", "CONFIRMED_SELF"):
        return JSONResponse(status_code=403, content={"error_code": "OWNER_NOT_CONFIRMED",
                            "message": "본인 서류인지 확인한 뒤에 정리할 수 있어요."})  # 확인 전에는 글자를 AI로 보내지 않는다
    if row.get("source_track") == "A_PDF_PARSE":
        return await _structure_pdf_table(document_id, row)
    raw = row["ocr_raw"]
    raw = _json.loads(raw) if isinstance(raw, str) else raw
    if not raw or row["status"] not in ("EXTRACTED", "STRUCTURED", "MATCHED"):
        return JSONResponse(status_code=409, content={
            "error_code": "NOT_READY", "message": "글자 읽기가 끝난 문서만 정리할 수 있어요."})
    import logging as _lg
    import time as _t
    _t0 = _t.perf_counter()
    try:
        doc, usage = await structure_ocr(raw["lines"])
        _lg.getLogger("uvicorn.error").warning("시간: AI 약 정리 %.1f초", _t.perf_counter() - _t0)
    except StructuringError as e:
        return JSONResponse(status_code=STRUCT_ERR_STATUS.get(e.code, 500),
                            content={"error_code": e.code, "message": e.message})
    except Exception as e:
        import logging
        info = classify_error(e)
        logging.getLogger(__name__).exception("structure failed (%s): %s", info.code, document_id)  # 실제 원인은 로그에만 남긴다
        return JSONResponse(status_code=info.status, content={"error_code": info.code, "message": info.message})
    data = doc.model_dump(mode="json")
    await _enrich_diagnoses(data["diagnoses"])
    await _repo.save_structured(document_id, _json.dumps(data, ensure_ascii=False), doc.visit_date,
                                _json.dumps(data["diagnoses"], ensure_ascii=False))
    _t1 = _t.perf_counter()
    items = await match_document(document_id, data["drugs"])
    _lg.getLogger("uvicorn.error").warning("시간: 약 찾기 %.1f초", _t.perf_counter() - _t1)
    return {"document_id": str(document_id), "status": "MATCHED", "structured": data, "items": items, "usage": usage,
            "timing": {"ai_sec": round(_t1 - _t0, 2), "match_sec": round(_t.perf_counter() - _t1, 2)}}


_PDF_DRUG_KEYS = ("name", "edi_code", "dose_per_time", "dose_unit", "times_per_day", "total_days", "timing")


async def _structure_pdf_table(document_id, row):
    """글자가 든 PDF(심평원 처방조제정보 표)는 AI 없이 표를 직접 읽는다."""
    from pathlib import Path
    from starlette.concurrency import run_in_threadpool
    from app.services.pdf_table import UnsupportedPdf, parse_prescription_pdf

    if row["status"] not in ("UPLOADED", "STRUCTURED", "MATCHED"):
        return JSONResponse(status_code=409, content={
            "error_code": "NOT_READY", "message": "이 문서는 지금 정리할 수 없어요."})
    try:
        parsed = await run_in_threadpool(lambda: parse_prescription_pdf(Path(row["storage_path"]).read_bytes()))
    except UnsupportedPdf:
        return JSONResponse(status_code=422, content={
            "error_code": "PDF_UNSUPPORTED",
            "message": "이 PDF는 아직 읽지 못해요. 처방 내용이 보이는 화면이나 종이를 사진으로 올려 주세요."})
    except Exception:
        import logging
        logging.getLogger(__name__).exception("pdf parse failed: %s", document_id)
        return JSONResponse(status_code=422, content={
            "error_code": "PDF_UNSUPPORTED", "message": "PDF를 읽는 중 문제가 생겼어요. 사진으로 올려 주세요."})
    drugs = [{k: d.get(k) for k in _PDF_DRUG_KEYS} for d in parsed["drugs"]]
    history = {d["name"]: {"last_date": d["last_date"], "prescription_count": d["prescription_count"]} for d in parsed["drugs"]}
    from datetime import date as _date
    visit = _date.fromisoformat(parsed["visit_date"]) if parsed["visit_date"] else None
    data = {"doc_kind": "MEDICAL_RECORD", "visit_date": parsed["visit_date"], "drugs": drugs,
            "diagnoses": parsed["diagnoses"], "visits": parsed.get("visits") or [], "unclear": [], "history": history, "row_count": parsed["row_count"]}
    await _enrich_diagnoses(data["diagnoses"])
    await _enrich_diagnoses(data["visits"])  # 사전의 공식 병명(띄어쓰기 있음)을 붙인다
    await _repo.save_structured(document_id, _json.dumps(data, ensure_ascii=False), visit,
                                _json.dumps(data["diagnoses"], ensure_ascii=False))
    try:  # 같은 사람 비교용 지문(PDF 글자에 이름·생년월일이 있을 때만. 해시만 저장한다)
        import pymupdf
        from app.core import config
        from app.services.pii_mask import identity_fp
        with pymupdf.open(stream=Path(row["storage_path"]).read_bytes(), filetype="pdf") as pdf:
            await _repo.save_patient_fp(document_id, identity_fp([ln for pg in pdf for ln in pg.get_text().splitlines()], config.SECRET_KEY))
    except Exception:
        pass
    await _repo.mark_pdf_table_parse(document_id)
    items = await match_document(document_id, drugs)
    return {"document_id": str(document_id), "status": "MATCHED", "structured": data, "items": items, "usage": None}


from pydantic import BaseModel as _BaseModel, Field as _Field

from app.services.structuring import KCD_RE as _KCD_RE
from app.services.kcd import enrich_diagnoses as _enrich_diagnoses


class DiagnosisEdit(_BaseModel):
    kcd_code: str | None = _Field(None, max_length=10)
    name: str | None = _Field(None, max_length=100)


class DiagnosesEditRequest(_BaseModel):
    diagnoses: list[DiagnosisEdit] = _Field(max_length=20)


@document_router.patch("/{document_id}/diagnoses")
async def edit_diagnoses(uid: CurrentUserId, document_id: _uuid.UUID, body: DiagnosesEditRequest):
    items = []
    for d in body.diagnoses:
        code = (d.kcd_code or "").strip().upper().replace(" ", "") or None
        if code and not _KCD_RE.match(code):
            return JSONResponse(status_code=400, content={
                "error_code": "INVALID_KCD", "message": f"상병코드 형식이 맞지 않아요: {code} (예: I10.9)"})
        name = (d.name or "").strip() or None
        if code or name:
            items.append({"kcd_code": code, "name": name, "kcd_autocorrected": False, "user_edited": True})
    await _enrich_diagnoses(items)
    row = await _repo.update_diagnoses(document_id, uid, _json.dumps(items, ensure_ascii=False))
    if row is None:
        return JSONResponse(status_code=409, content={
            "error_code": "NOT_EDITABLE", "message": "정리가 끝났고 아직 확정하지 않은 문서만 고칠 수 있어요."})
    return {"document_id": str(document_id), "status": row["status"], "diagnoses": items}


@document_router.get("/{document_id}/same-person/{other_id}")
async def same_person_check(uid: CurrentUserId, document_id: _uuid.UUID, other_id: _uuid.UUID):
    """두 서류가 같은 사람의 것인지(SAME/LIKELY/UNKNOWN/DIFFERENT). 이름·생년월일 원본이 아니라 해시 지문만 비교한다."""
    from app.services.pii_mask import same_person
    a, ok_a = await _repo.get_patient_fp(document_id, uid)
    b, ok_b = await _repo.get_patient_fp(other_id, uid)
    if not (ok_a and ok_b):
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    return {"verdict": same_person(a, b)}


@document_router.get("/{document_id}/member-check")
async def member_check(uid: CurrentUserId, document_id: _uuid.UUID):
    """서류의 이름·생년월일이 로그인한 회원 본인과 맞는지(SAME/LIKELY/DIFFERENT/UNKNOWN). 해시 지문만 비교한다."""
    from tortoise import connections
    from app.core import config
    from app.services.pii_mask import member_fp, member_match
    fp, ok = await _repo.get_patient_fp(document_id, uid)
    if not ok:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    rows = await connections.get("default").execute_query_dict("SELECT name, birth_year FROM users WHERE user_id = $1", [uid])
    if not rows:
        return {"verdict": "UNKNOWN"}
    verdict = member_match(member_fp(rows[0]["birth_year"], rows[0]["name"], config.SECRET_KEY), fp)
    from app.services import owner_gate
    from app.services.doc_delete import delete_document
    conn = connections.get("default")
    cur = (await conn.execute_query_dict("SELECT owner_check FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, uid]))[0]["owner_check"]
    if cur == "PENDING" or verdict == "DIFFERENT":  # 다른 사람으로 보이면 언제든 막는다(PDF는 정리 뒤에야 이름이 읽힌다)
        nxt = owner_gate.after_upload(verdict)
        if nxt == "BLOCKED":  # 다른 사람 서류로 보이면 읽어 둔 내용과 원본을 바로 지운다
            await delete_document(uid, document_id)
            return {"verdict": verdict, "owner_check": "BLOCKED", "deleted": True}
        if nxt != cur:
            await conn.execute_query_dict(
                "UPDATE documents SET owner_check = $3, owner_confirmed_at = now() WHERE document_id = $1 AND user_id = $2", [document_id, uid, nxt])
        cur = nxt
    return {"verdict": verdict, "owner_check": cur}


class _OwnerAnswer(_BaseModel):
    is_mine: bool


@document_router.post("/{document_id}/owner-check")
async def owner_check(uid: CurrentUserId, document_id: _uuid.UUID, body: _OwnerAnswer):
    """'내 서류예요' 답변을 서버에 기록한다. 아니라고 하거나 다른 사람으로 보이면 서류를 지운다."""
    from tortoise import connections
    from app.core import config
    from app.services import owner_gate
    from app.services.doc_delete import delete_document
    from app.services.pii_mask import member_fp, member_match
    conn = connections.get("default")
    rows = await conn.execute_query_dict("SELECT owner_check FROM documents WHERE document_id = $1 AND user_id = $2", [document_id, uid])
    if not rows:
        return JSONResponse(status_code=404, content={"error_code": "NOT_FOUND", "message": "문서를 찾을 수 없어요."})
    fp, _ = await _repo.get_patient_fp(document_id, uid)
    me = await conn.execute_query_dict("SELECT name, birth_year FROM users WHERE user_id = $1", [uid])
    verdict = member_match(member_fp(me[0]["birth_year"], me[0]["name"], config.SECRET_KEY), fp) if me else "UNKNOWN"
    nxt = owner_gate.after_answer(rows[0]["owner_check"], verdict, body.is_mine)
    if nxt == "BLOCKED":
        await delete_document(uid, document_id)
        return {"owner_check": "BLOCKED", "deleted": True}
    await conn.execute_query_dict(
        "UPDATE documents SET owner_check = $3, owner_confirmed_at = now() WHERE document_id = $1 AND user_id = $2", [document_id, uid, nxt])
    return {"owner_check": nxt, "deleted": False}

@document_router.get("/member-info")
async def member_info(uid: CurrentUserId):
    """화면 위쪽에 보여 줄 로그인 회원 정보(이름·성별·출생 연도). 서류와 비교하는 기준이 이 회원이다."""
    from tortoise import connections
    rows = await connections.get("default").execute_query_dict(
        "SELECT name, birth_year, gender, email FROM users WHERE user_id = $1", [uid])
    if not rows:
        return {"name": None, "gender": None, "gender_label": "확인 안 됨", "birth_year": None, "email_masked": None}
    r = rows[0]
    g = str(r["gender"] or "").upper()
    label = "남성" if g in ("M", "MALE") else "여성" if g in ("F", "FEMALE") else "확인 안 됨"
    em = str(r["email"] or "")
    local, _, dom = em.partition("@")
    masked = (local[:2] + "***@" + dom) if dom else None  # 같은 이름의 다른 계정과 구분하도록 이메일 앞부분만 보여 준다
    return {"name": r["name"], "gender": g or None, "gender_label": label, "birth_year": r["birth_year"], "email_masked": masked}
