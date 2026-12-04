"""DOC-004: 구조화된 약을 의약품 DB에 연결한다(구조화가 끝나면 서버가 이어서 실행).

세 갈래 규칙(11/26 결정 Q2 C):
  ① 보험코드(EDI)가 하나의 약과 일치하고 OCR 이름과 어느 정도 닮았으면 -> confirmed_by='AUTO'
  ①-2 (2026-11-30 추가) 처방전 이름을 정규화(fn_norm_drug_name: 공백·괄호 제거, 단위 통일)했을 때
       현재 유통 품목 하나의 정규화 이름과 "정확히 같으면" -> confirmed_by='AUTO'. 유사도가 아니라 동일 여부만 본다.
       같은 이름의 품목이 둘 이상이면(제조사 다름 등) 자동 확인하지 않는다. 손글씨·흐린 글자는 이름이 달라져 여기서 빠진다.
  ①-3 (2026-11-30 추가) 처방전 이름 끝의 용량(예: 100mg)을 뗀 기본 이름이 공식 품목명과 정확히 같고,
       그 공식 이름에 숫자(용량)가 없으며, 해당 품목이 하나뿐이면 -> confirmed_by='AUTO'.
       이때 처방전의 용량은 품목명으로 검증하지 못한다(후보에 strength_unchecked=true로 남긴다).
  ①-4 (2026-11-30 추가) 용량 바로 앞의 제형 표기(정·캡슐)만 다르고 이름·용량이 같으면(예: 처방전 노바스크5mg,
       공식 노바스크정5밀리그람) 하나로 특정될 때 -> confirmed_by='AUTO'. 제형 표기가 둘 중 한쪽에만 있을 때만 허용한다.
  ①-5 (2026-12-02 추가) 처방전에 성분명이 적힌 경우(예: 디멘히드리네이트정 50mg). 공식 품목명은 "보나링에이정(디멘히드리네이트)"처럼
       상품명(성분명)이라 이름 검색에 걸리지 않는다. 이름에서 용량·제형을 뗀 성분명이 괄호 안에 든 유통 품목이 하나뿐이면
       -> confirmed_by='AUTO'(후보에 ingredient_name_match=true, 용량은 검증하지 못함). 둘 이상이면 후보로만 둔다.
  ② 이름 검색 1등이 0.7 이상이고 2등과 0.15 이상 차이 나면 -> 1등만 미리 선택(confirmed_by는 비움)
  ③ 그 밖 -> 미리 선택 없이 후보(최대 3개)만 둔다. 사용자가 고르거나 "잘 모르겠어요"(UNKNOWN)

사용자가 이미 결정한 줄(USER/UNKNOWN)이 있는 문서는 약 목록을 건드리지 않는다.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal

from tortoise.transactions import in_transaction

AUTO_NAME_MIN = 0.3      # EDI로 찾은 약 이름이 OCR 이름과 이 값 미만으로 닮으면 숫자 오독으로 보고 자동 확인에서 뺀다
PRESELECT_MIN = 0.7      # 이름 검색 1등이 이 점수 이상이어야 미리 선택
LOOSE_MIN = 0.45         # [잘 모르겠어요]를 눌렀을 때만 쓰는 느슨한 기준(2026-12-01): 1등이 이 점수 이상이고
LOOSE_GAP = 0.05         # 2등과 이 값 이상 차이 나면 자동으로 고른다(화면에 어떤 약으로 골랐는지 알리고 다시 고를 수 있게 한다)
PRESELECT_GAP = 0.15     # 1등과 2등의 점수 차이가 이 값 이상이어야 미리 선택
MAX_CANDIDATES = 3

_HAS_CODE = """EXISTS (SELECT 1 FROM v_item_ingredients i
                         WHERE i.item_seq = m.item_seq AND i.main_ingredient_code IS NOT NULL)"""

SQL_EDI = f"""
SELECT m.item_seq::text AS item_seq, m.item_name, m.entp_name, m.item_ingr_name AS ingredient,
       {_HAS_CODE} AS has_ingr_code,
       similarity(fn_norm_drug_name($1), fn_norm_drug_name(m.item_name))::float AS name_sim
  FROM fn_match_by_edi($2) s JOIN medicines m ON m.item_seq = s.item_seq
"""

SQL_NAME = f"""
SELECT m.item_seq::text AS item_seq, m.item_name, m.entp_name, m.item_ingr_name AS ingredient,
       {_HAS_CODE} AS has_ingr_code,
       s.score::float AS score
  FROM fn_search_medicines($1, 10) s JOIN medicines m ON m.item_seq = s.item_seq
 ORDER BY s.score DESC, length(m.item_name)
"""

SQL_NAME_EXACT = f"""
SELECT m.item_seq::text AS item_seq, m.item_name, m.entp_name, m.item_ingr_name AS ingredient,
       {_HAS_CODE} AS has_ingr_code
  FROM medicines m
 WHERE fn_norm_drug_name(m.item_name) = fn_norm_drug_name($1)
   AND EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = m.item_seq)
 LIMIT 3
"""

SQL_NAME_BASE = f"""
SELECT m.item_seq::text AS item_seq, m.item_name, m.entp_name, m.item_ingr_name AS ingredient,
       {_HAS_CODE} AS has_ingr_code
  FROM medicines m
 WHERE fn_norm_drug_name(m.item_name) = regexp_replace(fn_norm_drug_name($1), '[0-9]+(\\.[0-9]+)?(mg|mcg|g|ml|iu)?$', '')
   AND fn_norm_drug_name(m.item_name) !~ '[0-9]'
   AND length(fn_norm_drug_name(m.item_name)) >= 2
   AND fn_norm_drug_name($1) ~ '[0-9]+(\\.[0-9]+)?(mg|mcg|g|ml|iu)?$'
   AND EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = m.item_seq)
 LIMIT 3
"""

SQL_NAME_FORM = f"""
SELECT m.item_seq::text AS item_seq, m.item_name, m.entp_name, m.item_ingr_name AS ingredient,
       {_HAS_CODE} AS has_ingr_code
  FROM medicines m
 WHERE m.item_name LIKE left($1, 2) || '%'
   AND regexp_replace(fn_norm_drug_name(m.item_name), '(캡슐|정)(?=[0-9])', '') =
       regexp_replace(fn_norm_drug_name($1), '(캡슐|정)(?=[0-9])', '')
   AND fn_norm_drug_name($1) ~ '[0-9]'
   AND EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = m.item_seq)
 LIMIT 3
"""

SQL_NAME_INGR = f"""
SELECT m.item_seq::text AS item_seq, m.item_name, m.entp_name, m.item_ingr_name AS ingredient,
       {_HAS_CODE} AS has_ingr_code
  FROM medicines m
 WHERE m.item_name LIKE '%(' || $1 || ')%'
   AND EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = m.item_seq)
 ORDER BY m.item_name
 LIMIT 6
"""

SQL_NAME_PREFIXED = f"""
SELECT m.item_seq::text AS item_seq, m.item_name, m.entp_name, m.item_ingr_name AS ingredient,
       {_HAS_CODE} AS has_ingr_code
  FROM medicines m,
       LATERAL (SELECT regexp_replace(fn_norm_drug_name($1), '[0-9]+(\\.[0-9]+)?(mg|mcg|g|ml|iu)?$', '') AS b,
                       fn_norm_drug_name(m.item_name) AS n) q
 WHERE length(q.b) >= 3
   AND q.n LIKE '%' || q.b
   AND length(q.n) > length(q.b)
   AND m.entp_name LIKE left(q.n, length(q.n) - length(q.b)) || '%'
   AND EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = m.item_seq)
 ORDER BY m.item_name
 LIMIT 3
"""

_DOSE_TAIL = re.compile(r"[0-9]+(\.[0-9]+)?(mg|mcg|g|ml|iu|밀리그람|밀리그램|마이크로그램)?$", re.I)
_FORM_TAIL = re.compile(r"(서방정|장용정|구강붕해정|캡슐|정|액|시럽)$")


def ingredient_base(name: str) -> str | None:
    """성분명 처방 이름에서 용량·제형을 뗀 성분명(예: '디멘히드리네이트정 50mg' -> '디멘히드리네이트'). 너무 짧으면 None."""
    n = re.sub(r"\s+", "", name or "")
    n = _DOSE_TAIL.sub("", n)
    n = _FORM_TAIL.sub("", n)
    n = _DOSE_TAIL.sub("", n)
    return n if len(n) >= 4 and re.fullmatch(r"[가-힣A-Za-z]+", n) else None


_OCR_FIXES = [("캡슬", "캡슐"), ("켑슐", "캡슐"), ("갭슐", "캡슐"), ("캡술", "캡슐"), ("캡숄", "캡슐")]


def name_variants(name: str) -> list[str]:
    """글자 읽기에서 흔한 오류를 바로잡은 이름 후보(원래 이름이 맨 앞). 예: '세레브렉스캡슬200mg' -> '세레브렉스캡슐200mg', '쎄레브렉스캡슐200mg'.
    첫 글자의 된소리(쎄/세, 씨/시 등)는 읽는 쪽에서 구분하기 어려워 양쪽을 모두 시도한다."""
    base = (name or "").strip()
    out = [base]
    fixed = base
    for a, b in _OCR_FIXES:
        fixed = fixed.replace(a, b)
    if fixed != base:
        out.append(fixed)
    for v in list(out):
        if v[:1] in _TENSE:
            alt = _TENSE[v[0]] + v[1:]
            if alt not in out:
                out.append(alt)
    return out


_TENSE = {"세": "쎄", "쎄": "세", "시": "씨", "씨": "시", "사": "싸", "싸": "사"}


SQL_INSERT_ITEM = """
INSERT INTO document_items (document_id, line_no, raw_drug_name, raw_edi_code, drug_name, edi_code,
    dose_per_time, dose_unit, times_per_day, total_days, timing_text,
    matched_item_seq, match_method, match_score, match_candidates, needs_review, confirmed_by)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12::item_seq_t, $13, $14, $15::jsonb, $16, $17)
"""

SQL_SELECT_ITEMS = """
SELECT item_id, line_no, drug_name, edi_code, dose_per_time, dose_unit, times_per_day, total_days,
       timing_text, matched_item_seq::text AS matched_item_seq, match_method, match_score,
       match_candidates, needs_review, confirmed_by, ai_excluded
  FROM document_items WHERE document_id = $1 ORDER BY line_no
"""


def _cand(r: dict, score: float, edi_match: bool = False) -> dict:
    return {
        "item_seq": r["item_seq"], "item_name": r["item_name"], "entp_name": r["entp_name"],
        "ingredient": r["ingredient"], "has_ingr_code": bool(r["has_ingr_code"]),
        "score": round(float(score), 3), "edi_match": edi_match,
    }


async def match_loose(conn, name: str) -> dict | None:
    """[잘 모르겠어요] 용. 엄격한 규칙으로 못 찾았을 때 이름이 가장 닮은 약 하나를 고른다. 못 고르면 None."""
    name = (name or "").strip()
    if len(name) < 2:
        return None
    cands, seen = [], set()
    for r in await conn.execute_query_dict(SQL_NAME, [name]):
        c = _cand(r, r["score"])
        if c["item_seq"] not in seen:
            seen.add(c["item_seq"])
            cands.append(c)
    cands.sort(key=lambda c: -c["score"])
    if not cands or cands[0]["score"] < LOOSE_MIN:
        base = ingredient_base(name)  # 성분명 처방: 같은 성분의 유통 품목이 하나뿐이면 그 약
        rows = await conn.execute_query_dict(SQL_NAME_INGR, [base]) if base else []
        if len(rows) == 1:
            c = {**_cand(rows[0], 1.0), "loose_match": True, "ingredient_name_match": True, "strength_unchecked": True}
            return {"matched_item_seq": c["item_seq"], "match_method": "NAME_TRGM", "match_score": 1.0,
                    "candidates": [c], "confirmed_by": "AUTO", "needs_review": False, "kind": "AUTO", "loose": True}
        return None
    if len(cands) > 1 and cands[0]["score"] - cands[1]["score"] < LOOSE_GAP:
        return None
    c = {**cands[0], "loose_match": True}
    return {"matched_item_seq": c["item_seq"], "match_method": "NAME_TRGM", "match_score": c["score"],
            "candidates": [c], "confirmed_by": "AUTO", "needs_review": False, "kind": "AUTO", "loose": True}


async def match_one(conn, drug: dict) -> dict:
    """약 한 줄을 연결한다. conn은 execute_query_dict(sql, values)를 가진 연결."""
    name = (drug.get("name") or "").strip()
    edi = drug.get("edi_code")

    edi_rows = await conn.execute_query_dict(SQL_EDI, [name, edi]) if edi else []
    if len(edi_rows) == 1 and edi_rows[0]["name_sim"] >= AUTO_NAME_MIN:
        c = _cand(edi_rows[0], 1.0, edi_match=True)
        return {"matched_item_seq": c["item_seq"], "match_method": "EDI_EXACT", "match_score": 1.0,
                "candidates": [c], "confirmed_by": "AUTO", "needs_review": False, "kind": "AUTO"}

    for nm in name_variants(name):
        if len(nm) < 2:
            continue
        exact = await conn.execute_query_dict(SQL_NAME_EXACT, [nm])
        if len(exact) == 1:  # 이름이 공식 품목명과 정확히 같고 후보가 하나뿐일 때만
            c = _cand(exact[0], 1.0)
            if nm != name:
                c["name_corrected"] = True  # 글자 읽기 오류를 바로잡은 이름으로 연결했다
            # match_method 제약(EDI_EXACT/NAME_TRGM/USER_SELECTED/NONE) 때문에 NAME_TRGM을 쓰고, 점수 1.0과 AUTO로 구분한다
            return {"matched_item_seq": c["item_seq"], "match_method": "NAME_TRGM", "match_score": 1.0,
                    "candidates": [c], "confirmed_by": "AUTO", "needs_review": False, "kind": "AUTO"}

        base = await conn.execute_query_dict(SQL_NAME_BASE, [nm])
        if len(base) == 1:
            c = _cand(base[0], 1.0)
            if nm != name:
                c["name_corrected"] = True  # 글자 읽기 오류를 바로잡은 이름으로 연결했다
            c["strength_unchecked"] = True  # 처방전 용량은 품목명으로 검증하지 못했다
            return {"matched_item_seq": c["item_seq"], "match_method": "NAME_TRGM", "match_score": 1.0,
                    "candidates": [c], "confirmed_by": "AUTO", "needs_review": False, "kind": "AUTO"}

        form = await conn.execute_query_dict(SQL_NAME_FORM, [nm])
        if len(form) == 1:
            c = _cand(form[0], 1.0)
            if nm != name:
                c["name_corrected"] = True  # 글자 읽기 오류를 바로잡은 이름으로 연결했다
            c["form_unchecked"] = True  # 제형 표기(정/캡슐)가 처방전과 공식 이름 중 한쪽에만 있다
            return {"matched_item_seq": c["item_seq"], "match_method": "NAME_TRGM", "match_score": 1.0,
                    "candidates": [c], "confirmed_by": "AUTO", "needs_review": False, "kind": "AUTO"}

    ingr_rows = []
    base = ingredient_base(name)
    if base:
        ingr_rows = await conn.execute_query_dict(SQL_NAME_INGR, [base])
        if len(ingr_rows) == 1:
            c = _cand(ingr_rows[0], 1.0)
            c["ingredient_name_match"] = True  # 처방전에 성분명이 적혀 있어 같은 성분의 유통 품목으로 연결했다
            c["strength_unchecked"] = True
            return {"matched_item_seq": c["item_seq"], "match_method": "NAME_TRGM", "match_score": 1.0,
                    "candidates": [c], "confirmed_by": "AUTO", "needs_review": False, "kind": "AUTO"}

    by_seq: dict[str, dict] = {}
    for r in ingr_rows:  # 같은 성분의 품목이 여럿이면 후보로만 둔다(미리 선택하지 않음)
        c = _cand(r, 0.8)
        c["ingredient_name_match"] = True
        by_seq[c["item_seq"]] = c
    for r in edi_rows:  # 같은 보험코드에 품목이 여럿이거나 이름이 너무 다르면 자동 확인하지 않고 후보로만 둔다
        by_seq[r["item_seq"]] = _cand(r, r["name_sim"], edi_match=True)
    for nm in name_variants(name):
        if len(nm) < 2:
            continue
        for r in await conn.execute_query_dict(SQL_NAME, [nm]):
            c = _cand(r, r["score"])
            old = by_seq.get(c["item_seq"])
            if old is not None:
                c["edi_match"] = old["edi_match"]
            if old is None or c["score"] > old["score"]:
                by_seq[c["item_seq"]] = c

    for nm in name_variants(name):  # 제조사 이름이 앞에 붙은 공식 품목명(예: 록소닌정 -> 동화록소닌정, 제조사 동화약품)은 후보로만 둔다
        if len(nm) < 2:
            continue
        for r in await conn.execute_query_dict(SQL_NAME_PREFIXED, [nm]):
            c = _cand(r, 0.6)
            c["maker_prefix_match"] = True
            old = by_seq.get(c["item_seq"])
            if old is None or c["score"] > old["score"]:
                by_seq[c["item_seq"]] = c

    cands = sorted(by_seq.values(), key=lambda c: -c["score"])[:MAX_CANDIDATES]
    pre = None
    if cands and cands[0]["score"] >= PRESELECT_MIN and (
            len(cands) == 1 or cands[0]["score"] - cands[1]["score"] >= PRESELECT_GAP):
        pre = cands[0]
    return {
        "matched_item_seq": pre["item_seq"] if pre else None,
        "match_method": "NAME_TRGM" if cands else "NONE",
        "match_score": pre["score"] if pre else None,
        "candidates": cands, "confirmed_by": None, "needs_review": True,
        "kind": "PRESELECTED" if pre else ("CANDIDATES" if cands else "NO_CANDIDATE"),
    }


def _dec(v):
    return None if v is None else Decimal(str(v))


async def match_document(document_id, drugs: list[dict]) -> list[dict]:
    """구조화된 약 목록을 document_items에 저장하고 매칭한다. 문서 상태를 MATCHED로 바꾼다."""
    async with in_transaction() as conn:
        decided = await conn.execute_query_dict(
            "SELECT 1 FROM document_items WHERE document_id = $1 AND confirmed_by IN ('USER', 'UNKNOWN') LIMIT 1",
            [document_id])
        if not decided:  # 사용자가 이미 고른 줄이 있으면 목록을 그대로 둔다
            await conn.execute_query_dict("DELETE FROM document_items WHERE document_id = $1", [document_id])
            for no, d in enumerate(drugs, start=1):
                m = await match_one(conn, d)
                await conn.execute_query_dict(SQL_INSERT_ITEM, [
                    document_id, no, d.get("name"), d.get("edi_code"), (d.get("name") or "(이름 없음)"),
                    d.get("edi_code"), _dec(d.get("dose_per_time")), d.get("dose_unit"),
                    d.get("times_per_day"), d.get("total_days"), d.get("timing"),
                    m["matched_item_seq"], m["match_method"], _dec(m["match_score"]),
                    json.dumps(m["candidates"], ensure_ascii=False), m["needs_review"], m["confirmed_by"],
                ])
        await conn.execute_query_dict(
            "UPDATE documents SET status = 'MATCHED' WHERE document_id = $1 AND status IN ('STRUCTURED', 'MATCHED')",
            [document_id])
        rows = await conn.execute_query_dict(SQL_SELECT_ITEMS, [document_id])

    for r in rows:
        if isinstance(r["match_candidates"], str):
            r["match_candidates"] = json.loads(r["match_candidates"])
    return rows
