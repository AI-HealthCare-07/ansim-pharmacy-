"""병용·사용 승인을 따로 확인해야 할 수 있는 약 안내(2026-12-02).

항암제(분류번호 042x·ATC L01)와 희귀의약품은 허가 자료로 구분하고, 사전승인·산정특례 중증질환 약제·항암요법 공고 대상은
`approval_check_drugs` 표(일부 목록)와 약 이름으로 맞춘다. 이 서비스는 승인 여부를 판정하지 않고 "따로 확인이 필요할 수 있다"고만 알린다.
문구는 약사 확인 대상이다.
"""
from __future__ import annotations

PRIOR_NOTE = ("건강보험에서 사전 신청·승인을 받아야 쓸 수 있는 약으로 올라 있어요. 이 서비스는 승인 여부를 확인하지 못하니, "
              "병원·약국에서 승인 상태와 함께 쓰는 약을 확인하세요.")
SEVERE_NOTE = ("중증질환(산정특례) 약제로 올라 있어요. 사용 조건과 건강보험 적용 기준이 따로 있을 수 있고, 이 서비스는 그 기준을 확인하지 못해요. "
               "의사·약사에게 확인하세요.")
COMBO_NOTE = ("항암요법 공고에 병용 요법 기준이 올라 있는 약이에요. 이 서비스는 그 기준을 확인하지 못해요. 의사·약사에게 확인하세요.")

CATEGORY_NOTES = {"PRIOR_APPROVAL": ("사전승인 약제 안내", PRIOR_NOTE), "SEVERE_DISEASE": ("중증질환 약제 안내", SEVERE_NOTE),
                  "ANTICANCER_COMBO": ("항암요법 병용 안내", COMBO_NOTE)}
CATEGORY_LABEL = {"PRIOR_APPROVAL": "사전승인", "SEVERE_DISEASE": "중증질환", "ANTICANCER_COMBO": "항암요법 병용"}

SQL_CATS = ("SELECT DISTINCT category FROM approval_check_drugs "
            "WHERE (match_kind = 'PRODUCT_NAME' OR match_kind = 'INGREDIENT') AND position(match_value in $1) > 0")


async def approval_cats(conn, item_name: str | None) -> list[str]:
    """약 이름(제품명·괄호 안 성분명 포함)이 목록과 맞으면 분류 코드를 돌려준다. 표가 없거나 오류면 빈 목록."""
    if not item_name:
        return []
    try:
        rows = await conn.execute_query_dict(SQL_CATS, [item_name])
    except Exception:  # noqa: BLE001
        return []
    return sorted({r["category"] for r in rows})


def approval_notes(items: list[dict]) -> list[dict]:
    """안내서·상담에 보여 줄 분류별 안내. [{category,title,text,drugs}]"""
    out = []
    for cat, (title, text) in CATEGORY_NOTES.items():
        drugs = [it["item_name"] for it in items if cat in (it.get("approval") or [])]
        if drugs:
            out.append({"category": cat, "title": title, "text": text, "drugs": drugs})
    return out
