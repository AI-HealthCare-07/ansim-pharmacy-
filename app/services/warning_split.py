"""허가 '사용상의 주의사항' XML을 항목(ARTICLE) 제목으로 6가지 유형에 나누고 문단 원문을 그대로 돌려준다.

원칙: 문장을 지어내지 않는다. 제목이 규칙에 맞지 않으면 건너뛴다(추정 분류 금지).
유형: CONTRAINDICATION, CAUTION, ADVERSE, DAILY_LIFE, INTERACTION, SPECIAL_POP (schema.sql drug_warnings)
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

_TAG_RE = re.compile(r"</?(?:sup|sub|br|b|i|u|span|strong|em)\b[^>]*>", re.I)
_NUM_RE = re.compile(r"^\s*\d+\s*[\.\)]\s*")
# 표가 글자로 섞여 들어온 문단(<tbody> 등): 문장으로 쓸 수 없어 건너뛴다(2026-12-02)
_TABLE_RE = re.compile(r"</?(?:table|thead|tbody|tfoot|tr|td|th|colgroup|col|caption)\b|style\s*=", re.I)
# 응급 표시는 문장 단위로: 항목 제목이 '즉각 중지하고 상의'여도 문장에 행동 표현이 있어야 한다(2026-12-02)
_EMERG_CUE_RE = re.compile(r"중지|중단|즉시|바로|응급|119|쇼크|아나필락시|호흡곤란|숨")
_EMERG_SKIP_RE = re.compile(r"과량|과다\s*투여|투여했을\s*때|투여\s*중단\s*후|복용\s*중단\s*후")
LIFE_FLAGS = {
    "DROWSY": ("졸음", "졸리", "졸림"),
    "DIZZY": ("어지러", "어지럼"),
    "DRIVING": ("운전", "기계조작", "기계 조작", "기계를 조작"),
    "ALCOHOL": ("음주", "알코올", "술"),
}


def classify_title(title: str) -> tuple[str, bool] | None:
    """항목 제목 -> (유형, 응급 문구 여부). 규칙에 없으면 None."""
    t = re.sub(r"\s+", "", _NUM_RE.sub("", title or ""))
    if not t:
        return None
    if "복용을즉각중지" in t or "중지하고" in t:
        return "CAUTION", True
    if "의약을복용하지말것" in t:                      # 이 약을 복용하는 동안 다음 의약을 복용하지 말 것
        return "INTERACTION", False
    if "하지말것" in t:                                # 투여하지 말 것 / 복용하지 말 것
        return "CONTRAINDICATION", False
    if "신중히투여" in t or "복용하기전에" in t and "상의" in t:
        return "CAUTION", False
    if "이상반응" in t or "부작용" in t or "이상사례" in t:
        return "ADVERSE", False
    if t.startswith("일반적주의"):
        return "DAILY_LIFE", False
    if "상호작용" in t or "병용" in t:
        return "INTERACTION", False
    if any(k in t for k in ("임부", "수유부", "소아", "고령자", "노인")):
        return "SPECIAL_POP", False
    return None


def life_flags(sentence: str) -> list[str]:
    s = sentence.replace(" ", "")
    return [k for k, words in LIFE_FLAGS.items() if any(w.replace(" ", "") in s for w in words)]


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub("", text or ""))).strip()


@dataclass
class Warning:
    article_seq: int
    sentence_seq: int
    article_title: str
    warning_type: str
    is_emergency: bool
    sentence: str
    life_flags: list[str]


def split_nb(xml_text: str) -> tuple[list[Warning], int]:
    """(경고 목록, 규칙에 안 맞아 건너뛴 항목 수). XML이 깨졌으면 ValueError."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise ValueError("XML을 읽을 수 없어요") from e
    out, skipped = [], 0
    for seq, art in enumerate(root.iter("ARTICLE"), start=1):
        title = _clean(art.get("title") or "")
        cls = classify_title(title)
        if cls is None:
            skipped += 1
            continue
        wtype, emergency = cls
        n = 0
        for p in art.iter("PARAGRAPH"):
            raw = html.unescape("".join(p.itertext()))
            if _TABLE_RE.search(raw) or any(c.tag.lower() in ("table", "tbody", "tr", "td") for c in p.iter() if c is not p):
                continue
            sentence = _clean(raw)
            if not sentence:
                continue
            n += 1
            is_em = emergency and bool(_EMERG_CUE_RE.search(sentence)) and not _EMERG_SKIP_RE.search(sentence)
            out.append(Warning(seq, n, title, wtype, is_em, sentence,
                               life_flags(sentence) if wtype == "DAILY_LIFE" else []))
    return out, skipped
