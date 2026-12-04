"""서류에 적힌 병명이 약의 허가 효능·효과 문구(식약처) 안에 있는지 찾아 원문 그대로 돌려준다.

규칙: 병명에서 꾸밈말(본태성·급성 등)을 뺀 핵심어를 효능·효과 원문에서 찾는다. 찾으면 그 문장을 그대로 보여 주고,
못 찾으면 '근거를 찾지 못했어요'라고만 한다. 적합 여부·복용 권유·판단은 하지 않는다. 못 찾았다고 해서 맞지 않는다는 뜻도 아니다.
"""
from __future__ import annotations

import re

_PAREN = re.compile(r"\([^)]*\)")
_MOD = re.compile(r"^(?:본태성|일차성|원발성|이차성|급성|만성|기타|상세불명의|상세불명)\s*")
_SPLIT = re.compile(r"(?<=[.。])\s+|\n+|[•·ㆍ※]|\s*\d+\)\s*")
# 병명 핵심어 → 효능·효과 문구에서 함께 찾을 말(코드로 고정한 표)
SYNONYMS = {"당뇨병": ["당뇨"], "위궤양": ["위궤양", "궤양"], "십이지장궤양": ["십이지장궤양", "궤양"],
            "골관절염": ["골관절염", "관절염"]}


def core_terms(dx: dict) -> list[str]:
    """병명(서류 글자·공식 병명)에서 꾸밈말을 빼고 찾을 말을 만든다."""
    out: list[str] = []
    for raw in (dx.get("name"), dx.get("kcd_name")):
        n = re.sub(r"^\((?:양방|한방)\)", "", raw or "")
        n = _PAREN.sub("", n).strip()
        for _ in range(3):
            n2 = _MOD.sub("", n).strip()
            if n2 == n:
                break
            n = n2
        n = re.sub(r"\s+", "", n)
        if len(n) >= 2:
            for t in SYNONYMS.get(n, [n]):
                if t not in out:
                    out.append(t)
    return out


def _has_term(text: str, term: str) -> bool:
    """핵심어가 다른 병명의 일부(관절주위염의 '위염' 등)가 아니라 그 병명으로 들어 있는지 본다."""
    start = 0
    while True:
        i = text.find(term, start)
        if i < 0:
            return False
        if not (term.startswith("위") and i > 0 and text[i - 1] == "주"):  # 주위염(관절주위염·치주위염)은 위염이 아니다
            return True
        start = i + 1


def efficacy_sentences(ee: str | None, terms: list[str], limit: int = 3) -> list[str]:
    """효능·효과 원문에서 핵심어가 들어 있는 문장을 그대로 고른다."""
    if not ee or not terms:
        return []
    found: list[str] = []
    for s in _SPLIT.split(ee):
        s = (s or "").strip()
        if 2 <= len(s) <= 300 and any(_has_term(s.replace(" ", ""), t) for t in terms) and s not in found:
            found.append(s)
        if len(found) >= limit:
            break
    return found
