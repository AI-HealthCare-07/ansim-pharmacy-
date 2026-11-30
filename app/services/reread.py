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

LOCATE_MIN = 0.5  # 같은 줄을 찾는 기준(처음 읽은 글자 vs 다시 읽은 글자)


def _squash(t: str) -> str:
    return re.sub(r"\s+", "", t or "")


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
        if difflib.SequenceMatcher(None, base, _squash(name)).ratio() < LOCATE_MIN:
            continue
        m = await match_one(conn, {"name": name})
        if m["kind"] == "AUTO":
            return {**m, "read_name": name}
    return None
