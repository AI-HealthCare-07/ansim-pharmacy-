"""'잘 모르겠어요'를 누르면 같은 사진을 한 번 더 읽어 본다(2026-11-30 결정).

- 글자 읽기 설정을 바꿔(방향 판별 끔/켬) 사진을 다시 읽는다.
- 처음 읽은 약 이름과 닮은 줄을 "같은 줄 찾기"에만 쓴다(약을 고르는 근거가 아니다).
- 약은 matching.match_one 의 자동 확인 규칙(정확 일치·하나로 특정)으로만 고른다. 유사도로 고르지 않는다.
- 찾으면 AUTO로 확정한다(2026-11-30 사용자 결정: 자동 선택이 가능하면 "잘 모르겠어요"보다 자동 선택이 우선). 못 찾으면 아무것도 바꾸지 않는다.
"""
from __future__ import annotations

import difflib
import re

from app.services.matching import match_one

LOCATE_MIN = 0.6  # 같은 줄을 찾는 기준(핵심 이름끼리 비교. 0.5는 트원스타↔무코스타처럼 "스타"만 같아도 통과해서 0.6으로 올림, 2026-12-04)


def _squash(t: str) -> str:
    return re.sub(r"\s+", "", t or "")


_STRENGTH = re.compile(r"[0-9][0-9.,/]*\s*(mg|mcg|g|ml|iu|㎎|밀리그램|밀리그람|마이크로그램|%)?", re.I)
_FORM = re.compile(r"(필름코팅정|서방정|장용정|구강붕해정|연질캡슐|경질캡슐|캡슐|캡슬|캡술|정|시럽|현탁액|액|산|과립|환)$")


def _core(t: str) -> str:
    """이름에서 괄호·용량·단위·제형을 뗀 핵심 이름(예: '지르텍정10mg' -> '지르텍').
    정·mg·숫자처럼 거의 모든 약에 들어 있는 글자가 닮음 점수를 채우지 못하게 한다."""
    n = re.sub(r"\([^)]*\)", "", _squash(t))
    n = _STRENGTH.sub("", n)
    return _FORM.sub("", n)


def _name_part(line: str) -> str:
    """줄에서 약 이름 부분만 남긴다(뒤의 복용법 문구 앞까지)."""
    return re.split(r"\s{2,}|[·|]", line.strip())[0].strip()


async def find_by_reread(conn, drug_name: str, lines: list[str]) -> dict | None:
    """다시 읽은 줄들 중 같은 줄을 찾아 자동 확인 규칙으로 약을 찾는다. 못 찾으면 None."""
    base = _squash(drug_name)
    if len(base) < 2:
        return None
    seen: set[str] = set()
    for line in lines:
        name = _name_part(line)
        if len(_squash(name)) < 2 or name in seen:
            continue
        seen.add(name)
        cb, cn = _core(base), _core(name)
        if len(cb) < 2 or len(cn) < 2 or difflib.SequenceMatcher(None, cb, cn).ratio() < LOCATE_MIN:
            continue  # 용량·제형(정, mg)만 닮은 줄은 같은 줄이 아니다
        m = await match_one(conn, {"name": name})
        if m["kind"] == "AUTO":
            return {**m, "read_name": name}
    return None
