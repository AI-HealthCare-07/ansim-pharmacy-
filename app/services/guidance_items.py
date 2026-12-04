"""복약지도서에 담을 정보 항목과 우리 데이터의 대응(순수 규칙 모듈, DB 없음).

근거: 약사법 제24조제4항, 약사법 시행규칙 제15조의6제1항(2026.11.18 개정본, 보건복지부령 제1210호)
 1 의약품의 명칭(성상 포함) 2 용법·용량 3 효능·효과 4 부작용(상호작용·운전/기계조작 등 일상생활 위험 포함)
 5 저장방법 6 의약품 부작용 피해구제절차 안내
- 규칙상 이 항목들은 '약사가 필요하다고 판단하는 정보'이며, 이 서비스의 안내는 약사 지도를 대신하지 않는다.
- 항목마다 근거 데이터가 있을 때만 보여 준다. 없으면 '확인할 수 없어요'로 표시한다(추정·생성 금지).
- 항목 6(피해구제 절차)은 고정 안내 문구이며 출처는 2026-12-02 확인했고, 법제처 정본 대조 전에는 운영하지 않는다(relief_text_verified).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GuidanceItem:
    key: str
    label: str
    legal_no: int           # 시행규칙 제15조의6제1항 호 번호
    source_fields: tuple    # 근거가 되는 데이터 필드(medicines / medicine_permit_detail)


ITEMS: tuple = (
    GuidanceItem("name_chart", "의약품의 명칭(성상 포함)", 1, ("item_name", "chart")),
    GuidanceItem("usage", "용법·용량", 2, ("ud_doc_id", "ud_doc_data")),
    GuidanceItem("efficacy", "효능·효과", 3, ("ee_doc_id", "ee_doc_data")),
    GuidanceItem("adverse", "부작용(상호작용·운전·기계조작 등 위험 포함)", 4, ("nb_doc_id", "nb_doc_data")),
    GuidanceItem("storage", "저장방법", 5, ("storage_method",)),
    GuidanceItem("relief", "의약품 부작용 피해구제절차 안내", 6, ()),
)


def availability(record: dict, *, relief_text_verified: bool = False) -> dict:
    """record: 한 약의 필드 값 dict. 항목 key → '있음' / '확인할 수 없어요' 를 돌려준다."""
    out = {}
    for it in ITEMS:
        if it.key == "relief":
            out[it.key] = "있음" if relief_text_verified else "확인할 수 없어요"
            continue
        has = any(str(record.get(f) or "").strip() for f in it.source_fields)
        out[it.key] = "있음" if has else "확인할 수 없어요"
    return out


# 항목 6 고정 안내 문구(초안). 근거: 약사법 제86조의4제1항(피해구제급여는 의약품안전관리원의 장에게 신청).
# 출처 확인(2026-12-02): 한국의약품안전관리원 '의약품 부작용 피해구제' 소개 페이지
# (https://www.drugsafe.or.kr/iwt/ds/ko/damagerelief/EgovDamageRelief.do). 암·특수질병 치료 약, 국가예방접종, 고의·중과실 등
# 제외 대상이 있어 "신청할 수 있어요"처럼 단정하지 않고 "대상인지 확인하세요"로 쓴다.
# 상담 전화는 같은 페이지에서 1644-6223과 02-1644-6223으로 달리 적혀 있어 번호는 넣지 않는다(확인되면 추가).
# 법제처 정본 대조가 끝나면 availability(..., relief_text_verified=True)로 켠다.
RELIEF_NOTICE_DRAFT = (
    "약 때문에 생긴 부작용으로 피해를 입었다면 한국의약품안전관리원에 피해구제를 신청할 수 있는지 문의해 보세요. "
    "대상과 신청 방법은 한국의약품안전관리원에서 확인하세요."
)
