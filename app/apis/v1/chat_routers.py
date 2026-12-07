"""복약 상담 챗봇 API(12/4 시연판): 버튼 질문만, 규칙 기반. AI·모델 호출 없음(services/chat_builder.py)."""
from __future__ import annotations

import asyncio
import json
import re
import uuid

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from tortoise import connections

from app.dependencies.security import CurrentUserId
from app.services import easy_words, retrieval
AI_EASY_CODES = {"GEN-DROWSY", "GEN-SIDEEFF", "GEN-PREG"}
from app.services.dup_check import load_dups
from app.services.chat_builder import SUMMARY_AFTER, answer_emergency, answer_free, answer_pairs, answer_preset, build_summary, select_presets
from app.services.chat_safety import MAX_LEN, PII_REFUSAL, classify, emergency_text, is_decision_question, route_topic
from app.services.pii_mask import find_residual_pii, mask_lines
from app.services.approval import approval_cats
from app.services.guide_builder import DISCLAIMER, is_anticancer, permit_paragraphs

chat_router = APIRouter(prefix="/chat", tags=["chat"])

SQL_ITEMS = """
SELECT di.matched_item_seq::text AS item_seq, m.item_name, di.timing_text
  FROM document_items di JOIN medicines m ON m.item_seq = di.matched_item_seq
 WHERE di.document_id = $1 AND di.ai_excluded IS NOT TRUE ORDER BY di.line_no
"""
SQL_WARN = """
SELECT warning_type, sentence, life_flags, is_emergency
  FROM drug_warnings WHERE item_seq = $1::item_seq_t ORDER BY article_seq, sentence_seq
"""
SQL_UD = "SELECT ud_doc_data AS ud, ee_doc_data AS ee FROM medicine_permit_detail WHERE item_seq = $1"
SQL_PAIRS = "SELECT * FROM fn_dur_pairs_for_items($1::text[])"


SQL_SKIPPED = """
SELECT drug_name FROM document_items
 WHERE document_id = $1 AND (matched_item_seq IS NULL OR ai_excluded IS TRUE) ORDER BY line_no
"""


async def _skipped_note(conn, document_id) -> tuple[list[str], str | None]:
    """연결하지 못했거나 AI 안내를 받지 않기로 한 약. 답에서 빠지므로 빠졌다고 알린다."""
    names = [r["drug_name"] for r in await conn.execute_query_dict(SQL_SKIPPED, [document_id])]
    if not names:
        return [], None
    return names, f"{len(names)}개 약({', '.join(names)})은 연결하지 못했거나 안내에서 빼서 이 답에 들어 있지 않아요. 이 약들은 약사에게 확인하세요."


async def _answer(conn, code: str, items: list[dict]) -> dict:
    """버튼·키워드 질문의 답. 병용 질문만 DUR 조합을 따로 조회한다."""
    if code == "GEN-INTERACT":
        seqs = [i["item_seq"] for i in items]
        pairs = await conn.execute_query_dict(SQL_PAIRS, [seqs]) if len(seqs) >= 2 else []
        return answer_pairs(items, pairs, await load_dups(conn, seqs))
    return answer_preset(code, items)


class SessionIn(BaseModel):
    document_id: uuid.UUID
    extra_item_seqs: list[str] = []   # 안내서에서 직접 추가한 다른 약(저장하지 않고 요청마다 받는다)


class MessageIn(BaseModel):
    preset_code: str | None = None
    content: str | None = None
    extra_item_seqs: list[str] = []


def _err(code: str, msg: str, status: int = 404):
    return JSONResponse(status_code=status, content={"error_code": code, "message": msg})


SEQ_RE = re.compile(r"^\d{6,12}$")


async def _item_dict(conn, item_seq: str, item_name: str, timing_text, added: bool = False) -> dict:
    ud = await conn.execute_query_dict(SQL_UD, [item_seq])
    easy = await conn.execute_query_dict(
        "SELECT use_method_qesitm, efcy_qesitm FROM medicines WHERE item_seq = $1::item_seq_t", [item_seq])
    cls = await conn.execute_query_dict("SELECT class_no, class_name FROM medicines WHERE item_seq = $1::item_seq_t", [item_seq])
    try:
        fl = await conn.execute_query_dict("SELECT rare_drug_yn, atc_code FROM medicine_permit_flags WHERE item_seq = $1", [item_seq])
    except Exception:  # noqa: BLE001
        fl = []
    fl = fl[0] if fl else {}
    return {"item_seq": item_seq, "item_name": item_name, "timing_text": timing_text, "added": added,
            "anticancer": (bool(cls) and is_anticancer(cls[0]["class_no"], cls[0]["class_name"], fl.get("atc_code"))) or is_anticancer(None, None, fl.get("atc_code")),
            "rare": fl.get("rare_drug_yn") == "Y",
            "approval": await approval_cats(conn, item_name),
            "easy_use": (easy[0]["use_method_qesitm"] or "").strip() if easy else "",
            "ud": permit_paragraphs(ud[0]["ud"]) if ud else [],
            "ee": (permit_paragraphs(ud[0]["ee"], True) if ud else []) or ([(easy[0]["efcy_qesitm"] or "").strip()] if easy and (easy[0]["efcy_qesitm"] or "").strip() else []),
            "warnings": await conn.execute_query_dict(SQL_WARN, [item_seq])}


async def _load_items(conn, document_id, extra_seqs: list[str] | None = None) -> list[dict]:
    items, seen = [], set()
    for r in await conn.execute_query_dict(SQL_ITEMS, [document_id]):
        if r["item_seq"] in seen:
            continue
        seen.add(r["item_seq"])
        items.append(await _item_dict(conn, r["item_seq"], r["item_name"], r["timing_text"]))
    for q in (extra_seqs or [])[:20]:  # 직접 추가한 다른 약: 번호 형식만 받아 이름은 DB에서 찾는다
        if not SEQ_RE.match(q or "") or q in seen:
            continue
        m = await conn.execute_query_dict("SELECT item_name FROM medicines WHERE item_seq = $1::item_seq_t", [q])
        if m:
            seen.add(q)
            items.append(await _item_dict(conn, q, m[0]["item_name"], None, added=True))
    return items


@chat_router.post("/sessions", status_code=201)
async def create_session(uid: CurrentUserId, body: SessionIn):
    conn = connections.get("default")
    doc = await conn.execute_query_dict(
        "SELECT diagnoses FROM documents WHERE document_id = $1 AND user_id = $2 AND owner_check IN ('CONFIRMED_AUTO','CONFIRMED_SELF')", [body.document_id, uid])
    if not doc:
        return _err("NOT_FOUND", "문서를 찾을 수 없어요.")
    items = await _load_items(conn, body.document_id, body.extra_item_seqs)
    if not items:
        return _err("NO_MEDICINE", "연결된 약이 없어서 상담을 시작할 수 없어요. 약을 먼저 확인해 주세요.", 409)
    life = {f for it in items for w in it["warnings"] for f in (w["life_flags"] or [])}
    has_dx = bool(doc[0]["diagnoses"]) and doc[0]["diagnoses"] not in ("[]", "null")
    presets = await conn.execute_query_dict(
        "SELECT preset_code, category, question_text, show_when, sort_order FROM chat_preset_questions WHERE is_active")
    for p in presets:
        if isinstance(p["show_when"], str):
            p["show_when"] = json.loads(p["show_when"])
    sel = select_presets(presets, {"life_flags": life, "has_diagnosis": has_dx, "pregnancy": False})
    snap = {"items": [{"item_seq": i["item_seq"], "name": i["item_name"]} for i in items]}
    shown = [p["preset_code"] for k in ("general", "boundary", "situations") for p in sel[k]]
    row = await conn.execute_query_dict(
        "INSERT INTO chat_sessions (user_id, document_id, context_snapshot, recommended_presets) "
        "VALUES ($1, $2, $3::jsonb, $4::text[]) RETURNING session_id",
        [uid, body.document_id, json.dumps(snap, ensure_ascii=False), shown])
    cut = lambda ps: [{k: p[k] for k in ("preset_code", "category", "question_text")} for p in ps]  # noqa: E731
    skipped, skipped_note = await _skipped_note(conn, body.document_id)
    return {"session_id": str(row[0]["session_id"]), "context": snap, "disclaimer": DISCLAIMER, "skipped_note": skipped_note,
            "presets": cut(sel["general"] + sel["boundary"]), "situations": cut(sel["situations"])}


@chat_router.post("/sessions/{session_id}/messages")
async def post_message(uid: CurrentUserId, session_id: uuid.UUID, body: MessageIn):
    import time
    _t0 = time.perf_counter()
    conn = connections.get("default")
    ses = await conn.execute_query_dict(
        "SELECT document_id FROM chat_sessions WHERE session_id = $1 AND user_id = $2", [session_id, uid])
    if not ses:
        return _err("NOT_FOUND", "대화방을 찾을 수 없어요.")
    items = await _load_items(conn, ses[0]["document_id"], body.extra_item_seqs)
    _t1 = time.perf_counter()
    mode, preset, counts = "PRESET", body.preset_code, {}
    if preset:
        pq = await conn.execute_query_dict(
            "SELECT question_text FROM chat_preset_questions WHERE preset_code = $1 AND is_active", [preset])
        if not pq:
            return _err("NOT_FOUND", "없는 질문이에요.")
        question = pq[0]["question_text"]
        ans = await _answer(conn, preset, items)
    else:
        mode = "FREE_TEXT"
        raw = (body.content or "").strip()
        if not raw:
            return _err("EMPTY", "질문을 입력해 주세요.", 422)
        if len(raw) > MAX_LEN:
            return _err("TOO_LONG", f"질문은 {MAX_LEN}자까지 입력할 수 있어요.", 422)
        lines, counts = mask_lines([raw])
        question = lines[0]
        if find_residual_pii(question):  # 가려지지 않은 식별정보가 남으면 저장하지 않는다
            return _err("PII_FOUND", PII_REFUSAL, 422)
        sf = classify(question)
        if sf["label"] == "EMERGENCY":
            ans = answer_emergency(emergency_text(question))
        elif sf["label"] == "BOUNDARY":
            ans = answer_preset(sf["preset"], items)
            ans["safety_rule_hit"] = sf["rule"]
        elif is_decision_question(question) and route_topic(question) in (None, "GEN-DROWSY"):
            # "졸려도 운전해야 하는데 어떻게 하나요"처럼 행동·가능 여부의 판단을 구하는 질문: 판단하지 않고 약사·의사 문의로 안내한다
            ans = answer_preset("BND-DECIDE", items)
            ans["safety_rule_hit"] = "RULE_DECIDE"
        elif route_topic(question):  # 버튼 질문과 같은 뜻이면 같은 원문 답으로 연결
            ans = await _answer(conn, route_topic(question), items)
        else:
            ans = answer_free(await asyncio.to_thread(retrieval.rank, question, retrieval.build_passages(items)))
        if ans["safety_label"] != "EMERGENCY" and route_topic(question) not in ("GEN-HOWTO", "GEN-EFFICACY"):
            # 직접 입력한 질문은 (사용법·효능 같은 단순 질문을 뺀) 모두 약사·의사에게 물어볼 질문 모음에 그대로 담는다
            mine = f"「{question.strip().rstrip('?？.。 ')}」에 대해 알려 주세요."
            ans["visit_questions"] = (ans.get("visit_questions") or []) + [mine]
    _t2 = time.perf_counter()
    import logging
    logging.getLogger("uvicorn.error").warning("쉬운 말 단계: preset=%s status=%s cites=%s", preset, ans["answer_status"], len(ans["citations"]))
    if ans["answer_status"] == "ANSWERED" and ans["citations"] and ans["headline"] \
            and preset in AI_EASY_CODES:  # 버튼 질문만 쉬운 말로 옮긴다. 직접 입력한 질문은 원문 그대로 보여 준다(문장이 어색해지는 것을 막는다)
        # 졸음·증상·임신 답: 원문 문장을 쉬운 말 한 줄씩으로 옮긴다(검사에 걸리면 규칙 안내 그대로)
        by: dict[str, list[str]] = {}
        for c in ans["citations"]:
            by.setdefault(c["source_title"].split(" – ", 1)[-1], []).append(c["quoted_text"])
        easy = await easy_words.simplify(question, [{"name": re.sub(r"\(.*?\)", "", n).strip(), "sentences": v[:2]}
                                                    for n, v in by.items()])
        if easy:
            ans["headline"] = ans["headline"].split("\n")[0] + "\n" + "\n".join(easy)
            ans["ai_generated"] = True
    _t3 = time.perf_counter()
    u = await conn.execute_query_dict(
        "INSERT INTO chat_messages (session_id, role, input_mode, preset_code, content, pii_mask_counts) "
        "VALUES ($1, 'USER', $2, $3, $4, $5::jsonb) RETURNING message_id",
        [session_id, mode, preset, question, json.dumps(counts)])
    a = await conn.execute_query_dict(
        "INSERT INTO chat_messages (session_id, role, content, safety_label, safety_rule_hit, is_refusal, answer_status, "
        "follow_up_presets, visit_questions) VALUES ($1, 'ASSISTANT', $2, $3, $4, $5, $6, $7::text[], $8::jsonb) RETURNING message_id",
        [session_id, ans["content"], ans["safety_label"], ans["safety_rule_hit"], ans["is_refusal"], ans["answer_status"],
         ans["follow_up_presets"], json.dumps(ans["visit_questions"], ensure_ascii=False) if ans["visit_questions"] else None])
    mid = a[0]["message_id"]
    for c in ans["citations"]:
        await conn.execute_query(
            "INSERT INTO evidence_citations (message_id, ref_no, source_kind, source_title, quoted_text) VALUES ($1,$2,$3,$4,$5)",
            [mid, c["ref_no"], c["source_kind"], c["source_title"], c["quoted_text"]])
    summary = None
    cnt = await conn.execute_query_dict("SELECT message_count FROM chat_sessions WHERE session_id = $1", [session_id])
    if cnt and cnt[0]["message_count"] > SUMMARY_AFTER:  # 10개 넘으면 요약(지금은 규칙, 이후 AI 요약으로 바꿀 수 있다)
        msgs = await conn.execute_query_dict(
            "SELECT role, content, answer_status FROM chat_messages WHERE session_id = $1 ORDER BY message_id", [session_id])
        summary = build_summary(msgs)
        await conn.execute_query(
            "UPDATE chat_sessions SET summary = $2, summarized_upto_msg_id = $3 WHERE session_id = $1", [session_id, summary, mid])
    _, skipped_note = await _skipped_note(conn, ses[0]["document_id"])
    logging.getLogger("uvicorn.error").warning(
        "시간: 상담 약 정보 %.2f초 / 답 만들기 %.2f초 / 쉬운 말(AI) %.2f초 / 저장 %.2f초 / 합계 %.2f초 (약 %d개)",
        _t1 - _t0, _t2 - _t1, _t3 - _t2, time.perf_counter() - _t3, time.perf_counter() - _t0, len(items))
    return {"user_message_id": u[0]["message_id"], "question_text": question, "summary": summary,
            "assistant": {"message_id": mid, "skipped_note": skipped_note, **ans}}
