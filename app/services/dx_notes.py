"""서류에 적힌 병명과 관련된 주의 문구를 약의 허가 문서(식약처)에서 찾아 원문 그대로 보여 준다.

규칙(코드로 고정): 병명 → 검색어는 아래 표로만 정한다. 찾은 문장은 원문을 그대로 쓰고, 해석·판단·권유는 하지 않는다.
주의·금기 문장(CAUTION, CONTRAINDICATION)만 대상으로 한다. 문장이 없으면 "찾지 못했어요"이고 안전하다는 뜻이 아니다.
"""
from __future__ import annotations

import re

# (상병코드 앞부분 정규식, 병명 글자 정규식, 검색어)  — 코드나 병명 글자 중 하나가 맞으면 해당 검색어를 쓴다.
RULES = [
    (r"^I1[0-5]", r"고혈압", ["고혈압", "혈압상승"]),
    (r"^E1[0-4]", r"당뇨", ["당뇨", "혈당"]),
    (r"^N40", r"전립선", ["전립선", "배뇨", "요폐"]),
    (r"^N1[7-9]|^N2[0-9]", r"신부전|신장|콩팥", ["신장", "신기능", "신부전"]),
    (r"^K7[0-7]", r"간염|간경|간질환|지방간", ["간장애", "간기능", "간질환"]),
    (r"^K2[5-7]", r"궤양", ["궤양", "위장관 출혈", "위장출혈"]),
    (r"^K29", r"위염", ["위염", "위궤양", "소화성", "위장관"]),
    (r"^I[2-5]\d", r"심부전|협심|심근|부정맥|심장", ["심부전", "심장", "심근", "허혈성", "부정맥"]),
    (r"^J4[5-6]", r"천식", ["천식"]),
    (r"^H40", r"녹내장", ["녹내장"]),
    (r"^G40|^R56", r"간질|뇌전증|경련", ["간질", "뇌전증", "경련"]),
    (r"^E78", r"고지혈|이상지질", ["고지혈", "지질"]),
    (r"^E0[0-7]", r"갑상선", ["갑상선"]),
    (r"^M81", r"골다공", ["골다공", "골절"]),
    (r"^F3[2-3]", r"우울", ["우울", "자살"]),
]
CLEAN = re.compile(r"^\((?:양방|한방)\)")


def keywords_for(dx: dict) -> list[str]:
    code = (dx.get("kcd_code") or "").upper().replace(".", "")
    name = CLEAN.sub("", dx.get("name") or "").strip()
    out: list[str] = []
    for code_rx, name_rx, kws in RULES:
        if (code and re.match(code_rx, code)) or (name and re.search(name_rx, name)):
            out += [k for k in kws if k not in out]
    return out


def clean_name(dx: dict) -> str:
    return CLEAN.sub("", dx.get("name") or "").strip()
