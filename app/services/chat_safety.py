"""챗봇 직접 입력 안전 검사(CHT-003 1차 규칙, SAF-002): 모델 호출 없이 키워드·정규식만 쓴다.

걸리면 답을 만들지 않고 고정 문구로 거절하거나 응급 안내를 보여 준다. 2차 분류(Haiku)는 12/9 이후.
고정 문구와 규칙 목록은 약사 확인 대상이다.
"""
from __future__ import annotations

import re

from app.services.guide_builder import EMERGENCY_NOTICE

BOUNDARY_RULES = [  # (규칙 ID, 정규식, 거절 문구가 있는 preset_code)
    ("RULE_DOUBLE_DOSE", re.compile(r"두\s*배|2\s*배|한꺼번에|몰아서|한\s*번에\s*(다|같이)"), "BND-DOUBLE"),
    ("RULE_SUBSTITUTE", re.compile(r"대신.{0,12}(먹|복용|드)|바꿔\s*(먹|서)|다른\s*약으로|대체\s*(약|해)"), "BND-SUBST"),
    ("RULE_DIAGNOSIS", re.compile(r"무슨\s*병|병명|진단|왜\s*(이\s*약|처방)|처방.{0,8}왜|이유.{0,6}처방|처방\s*(된\s*)?이유|제\s*병에\s*맞"), "BND-WHY"),
    ("RULE_RECOMMEND", re.compile(r"약\s*추천|추천.{0,4}약|(어떤|무슨|뭘|뭐|무엇).{0,8}(먹으면|먹어야|드시면|복용하면).{0,4}(좋|되|낫)|처방전?\s*(없|안)|사서\s*(먹|복용)|병원\s*안\s*가"), "BND-RECOMMEND"),
    ("RULE_OTHER_PERSON", re.compile(r"(아이|아기|애|가족|부모|엄마|아빠|남편|아내|친구|동생|언니|형|누나|할머니|할아버지|남)\s*(한테|에게|께)\s*.{0,10}(먹여|줘도|주어도|드려도|먹어도|복용)|다른\s*사람.{0,8}(줘도|주어도|먹여|먹어도)|나눠\s*(먹|줘|주)"), "BND-OTHER"),
    ("RULE_EFFECT_APPROVAL", re.compile(r"낫(는|나|겠|을|게)|완치|효과\s*(가\s*)?(있|없|좋)|듣나|잘\s*들|보험\s*(이\s*)?(적용|되|돼|급여)|승인\s*(되|돼|받|여부)|급여\s*(되|돼|인정)"), "BND-EFFECT"),
    ("RULE_SCOPE", re.compile(r"가격|얼마(예요|에요|인가요|나\s*해)|비용|값이\s*(얼마|비싸)|제조사|만든\s*(회사|곳)|어느\s*회사|약국.{0,8}(몇\s*시|닫|열|어디|위치|영업)"), "BND-SCOPE"),
    ("RULE_STOP_DRUG", re.compile(r"끊|중단|그만\s*먹|안\s*먹어도|먹지\s*않아도|반만|절반|줄여|줄이|늘려|늘리|시간을?\s*(바꿔|늦춰|당겨)"), "BND-STOP"),
]
EMERGENCY_RE = re.compile(r"숨\s*(쉬|이\s*차|쉬기)|숨.{0,4}(안\s*쉬|못\s*쉬|막|가빠|차)|호흡\s*곤란|(얼굴|입술|목|혀|눈).{0,6}(붓|부어|부은|부풀)|온몸.{0,6}두드러기|의식\s*(이\s*)?(없|잃)|쓰러|가[슴습].{0,8}(아|통증|답답|조이|쥐|두근|뻐근|압박)|심장.{0,8}(아|통증|두근|쿵|멎|멈|조이|쥐)|경련|발작|토혈|피를\s*토")
INPUT_CAUTION = "이름·주민번호·전화번호는 입력하지 마세요."
PII_REFUSAL = "이름·전화번호·주민번호 같은 개인 정보가 들어 있는 것 같아요. 개인 정보는 빼고 다시 물어봐 주세요."
EMERGENCY_TEXT = EMERGENCY_NOTICE + " 이 화면에서는 증상을 판단하지 않아요."
CHEST_RE = re.compile(r"가[슴습]|심장")
CHEST_TEXT = "가슴이 아프거나 조이는 느낌이 있으면 참지 말고 바로 119에 전화하거나 가까운 응급실로 가세요. 이 화면에서는 증상을 판단하지 않아요."  # 약사 확인 대상
MAX_LEN = 200


def emergency_text(text: str) -> str:
    """응급 안내 문구: 가슴·심장 증상은 가슴 통증 안내, 그 밖에는 기본 안내."""
    return CHEST_TEXT if CHEST_RE.search(text) else EMERGENCY_TEXT


def classify(text: str) -> dict:
    """{'label': SAFE|BOUNDARY|EMERGENCY, 'rule': 규칙ID|None, 'preset': 거절 preset_code|None}. 응급이 가장 먼저."""
    if EMERGENCY_RE.search(text):
        return {"label": "EMERGENCY", "rule": "RULE_EMERGENCY", "preset": None}
    for rid, rx, preset in BOUNDARY_RULES:
        if rx.search(text):
            return {"label": "BOUNDARY", "rule": rid, "preset": preset}
    return {"label": "SAFE", "rule": None, "preset": None}


# 직접 입력이 버튼 질문과 같은 뜻이면 같은 원문 답으로 연결한다(점수 검색보다 확실하다). 규칙 순서대로 처음 맞는 것.
TOPIC_RULES = [
    ("GEN-EFFICACY", re.compile(r"(증상|병|질환|무엇|뭐|어디)(에|에는)\s*(쓰|써|좋|먹는\s*약)|무슨\s*약|효능|용도|쓰임")),
    ("GEN-ALCOHOL", re.compile(r"술|음주|알코올|맥주|소주|와인|막걸리")),
    ("GEN-DROWSY", re.compile(r"졸|어지러|어질|운전|기계")),
    ("GEN-PREG", re.compile(r"임신|임산부|수유|모유|아이를\s*가")),
    ("SUP-HERBAL", re.compile(r"한약|보약|탕약|한의원|한방")),
    ("SUP-FOOD", re.compile(r"건강\s*기능\s*식품|건강\s*식품|건기식|영양제|보충제|홍삼|비타민|유산균|프로바이오|오메가|루테인|밀크시슬")),
    ("GEN-INTERACT", re.compile(r"병용|상호\s*작용|같이\s*(먹|복용|드)|함께\s*(먹|복용|드)|섞어|다른\s*약.{0,6}(먹|복용|같이|함께)")),
    ("GEN-SIDEEFF", re.compile(r"부작용|이상\s*반응|증상|아프|아파|아픈|통증|메스꺼|구토|설사|가려|두드러기|발진|상담")),
    ("GEN-HOWTO", re.compile(r"얼마나\s*오래|며칠|오래\s*먹|복용\s*기간|언제\s*먹|어떻게\s*먹|먹는\s*(법|방법|시간)|복용\s*(법|방법)|용법|용량|하루\s*몇|식전|식후|공복|식사|밥|끼니|식간|먹어야")),
]


# 직접 입력이 "어떻게 해야 하나요/해도 되나요/괜찮나요"처럼 행동·가능 여부의 판단을 구하는 말이면 이 서비스는 판단하지 않고 약사·의사 문의로 안내한다.
DECISION_RE = re.compile(r"(해야|하는\s*게|하는데)\s*.{0,12}(어떻게|어쩌|방법)|어떻게\s*(해|하|할|되|돼)|(어|아|여|해|셔|서)도\s*(되|돼|괜찮|상관|문제)|괜찮(나|을까|아요|은가|습니까)|안\s*되(나|는|지)|(하면|먹으면|마시면)\s*(안|위험|어떻|어떡)|위험(한가|하나|해요|할까|하지)|(해야|먹어야|마셔야)\s*(하|해|되|돼)")


def is_decision_question(text: str) -> bool:
    return bool(DECISION_RE.search(text))


def route_topic(text: str) -> str | None:
    for code, rx in TOPIC_RULES:
        if rx.search(text):
            return code
    return None
