"""활성 품목으로 연결되지 않은 약 이름에 대해, 공식 허가 목록의 상태만 알려 준다.

- 약을 고르지 않는다. 후보로도 올리지 않는다. 성분·주의 정보도 붙이지 않는다.
- 공식 이름(괄호·공백 제거, 단위 통일)이 처방전 이름과 정확히 같은 품목만 본다.
- cancel_name이 비어 있으면 '정상'으로 보지 않고 "상태가 적혀 있지 않다"고만 알린다.
"""
from __future__ import annotations

SQL_OFFICIAL_STATUS = """
SELECT coalesce(nullif(m.cancel_name, ''), '') AS cancel_name, count(*)::int AS n
  FROM medicines m
 WHERE fn_norm_drug_name(m.item_name) = fn_norm_drug_name($1)
   AND NOT EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = m.item_seq)
 GROUP BY 1
"""

_NOTES = {
    "유효기간만료": "허가 목록에는 있지만 유효기간이 만료된 약이에요.",
    "취하": "허가 목록에는 있지만 취하된 약이에요.",
    "폐업": "허가 목록에는 있지만 허가가 취소되거나 폐업 처리된 약이에요.",
    "취소": "허가 목록에는 있지만 허가가 취소되거나 폐업 처리된 약이에요.",
    "행정(취소)": "허가 목록에는 있지만 허가가 취소되거나 폐업 처리된 약이에요.",
    "": "공식 자료에 이 약의 허가 상태가 적혀 있지 않아요.",
}
_MIXED = "허가 목록에 같은 이름의 약이 여러 개 있고, 상태가 서로 달라요."


async def official_status(conn, drug_name: str | None) -> dict | None:
    """활성 품목이 없을 때만 호출한다. 해당 품목이 없으면 None."""
    name = (drug_name or "").strip()
    if len(name) < 2:
        return None
    rows = await conn.execute_query_dict(SQL_OFFICIAL_STATUS, [name])
    if not rows:
        return None
    statuses = {r["cancel_name"]: r["n"] for r in rows}
    if len(statuses) == 1:
        (st,) = statuses
        note = _NOTES.get(st) or "허가 목록에는 있지만 지금은 정상 상태가 아니에요."
    else:
        note = _MIXED
    return {"statuses": [s or "(상태 없음)" for s in statuses], "note": note}
