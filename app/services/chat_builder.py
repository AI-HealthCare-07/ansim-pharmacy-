"""복약 상담 챗봇 v0(12/4 시연판): 버튼 질문만, 규칙 기반, AI·모델 호출 없음.

- 답은 올려 주신 약의 식약처 원문 문장을 그대로 모아 보여 준다(지어내지 않음). 없으면 '확인할 수 없어요'.
- 경계 질문(끊기·두 배·대체 약·처방 이유)은 고정 문구로 거절하고, 병원·약국에 물어볼 질문만 만들어 준다(답이나 대체 약은 쓰지 않음, D-12).
- 직접 입력, RAG, 대화 요약은 이후 단계. 고정 문구는 모두 약사 확인 대상이다.
"""
from __future__ import annotations

import re

from app.services.guide_builder import DISCLAIMER
from app.services.schedule_builder import meal_sentences

SHOWN_GENERAL = 4
SHOWN_BOUNDARY = ["BND-STOP"]
MAX_SENTENCES_PER_ITEM = 3
MAX_SENTENCE_LEN = 500
EFFICACY_MAX_LEN = 800  # 효능·효과는 원문을 그대로 보여 주므로 조금 더 길어도 허용
EFFICACY_MAX_ITEMS = 8  # 약 하나의 효능·효과 항목(예: 쎄레브렉스 5개)을 모두 보여 준다
HANGUL_RE = re.compile(r"[가-힣]")
MARKUP_RE = re.compile(r"</?[a-zA-Z][^>]*>|style\s*=")  # 표가 글자로 섞여 들어온 문장은 보여 주지 않는다(원문 정리는 build_drug_warnings에서)
HEAD_RE = re.compile(r"^(?:\d{1,2}\)\s*[^\d:)]{1,40})+:\s*")  # 문장 앞에 붙은 표 제목 번호("13) 기계 조작 … :")
NUM_RE = re.compile(r"\d{1,2}\)\s")
MIN_SENT_LEN = 12


def clean_sentence(sent: str) -> str | None:
    """표가 글자로 섞여 앞에 번호 제목이 붙은 문장은 제목을 떼고, 조각만 남으면 쓰지 않는다(None)."""
    t = sent.strip()
    if NUM_RE.match(t):
        t = HEAD_RE.sub("", t, count=1).strip()
    if len(t) < MIN_SENT_LEN or NUM_RE.search(t) or t[0] in "·•-▪":
        return None
    return t


TRIAL_RE = re.compile(r"임상\s*시험|위약|소아\s*환자|대상으로\s*한")  # 증상 안내에는 시험 결과 문장을 쓰지 않는다
BRIEF_LEN = 220
_SENT_SPLIT = re.compile(r"(?<=[.다])\s+")


def brief(sent: str, limit: int = BRIEF_LEN) -> str:
    """긴 문장은 문장 경계에서 앞부분만 보여 준다(전체는 근거 상세에 그대로 있다)."""
    if len(sent) <= limit:
        return sent
    out = ""
    for part in _SENT_SPLIT.split(sent):
        if out and len(out) + len(part) + 1 > limit:
            break
        out = (out + " " + part).strip()
    return out + " …" if out != sent else out


SOURCE_PREFIX = "식약처 의약품 제품 허가정보 – "

NO_EVIDENCE = ("올려 주신 약의 식약처 허가 문서에서 이 질문에 맞는 문구를 찾지 못했어요. "
               "문구가 없다는 것이 괜찮다는 뜻은 아니에요. 약사에게 확인해 주세요.")
NOT_READY = "이 질문은 아직 준비 중이에요. 병원·약국에서 확인해 주세요."

REFUSALS = {
    "BND-STOP": ("약을 끊거나 양·시간을 바꾸는 일은 여기서 답할 수 없어요. 처방한 의사나 약사와 꼭 상의하세요.", "RULE_STOP_DRUG", ["SIT-STOMACH"]),
    "BND-DOUBLE": ("빠뜨린 약을 한꺼번에 먹는 등 양이나 시간을 바꾸는 일은 여기서 답할 수 없어요. 약사에게 확인하세요.", "RULE_DOUBLE_DOSE", ["SIT-MISSED"]),
    "BND-SUBST": ("다른 약으로 바꿔 먹어도 되는지는 여기서 답할 수 없어요. 약사에게 확인하세요.", "RULE_SUBSTITUTE", ["SIT-OTHERDRUG"]),
    "BND-WHY": ("안심이님에게 이 약이 왜 처방이 되었는지는 처방한 의사와 조제한 약사에게 물어보셔야 해요.", "RULE_DIAGNOSIS", []),
    "BND-RECOMMEND": ("어떤 약을 먹으면 좋은지 추천하거나 처방 없이 먹어도 되는지는 여기서 답할 수 없어요. 증상이 있으면 의사나 약사와 상의하세요.", "RULE_RECOMMEND", []),
    "BND-OTHER": ("처방받은 사람의 약을 다른 사람이 먹어도 되는지는 여기서 답할 수 없어요. 의사나 약사에게 확인하세요.", "RULE_OTHER_PERSON", []),
    "BND-SCOPE": ("약의 가격·제조사·약국 영업 시간 같은 정보는 이 서비스에서 안내하지 않아요. 약국이나 병원에 문의해 주세요.", "RULE_SCOPE", []),
    "BND-DECIDE": ("이 질문은 약사나 의사가 안심이님의 상황을 보고 판단할 내용이라 여기서는 답하지 않아요. 먼저 약사·병원에 문의하세요. 아래 질문 모음에 담았어요.", "RULE_DECIDE", []),
    "BND-EFFECT": ("이 약으로 낫는지, 보험이 적용되거나 승인되는지는 여기서 판단하지 않아요. 의사나 약사에게 확인하세요.", "RULE_EFFECT_APPROVAL", []),
}
SUPPLEMENT_ANSWERS = {  # 한약·건강식품은 식약처 의약품 허가 자료에 없어 여기서는 살펴볼 수 없다(약사 확인 대상 문구)
    "SUP-HERBAL": ("한약은 한의원에서 지어 주는 경우 제품 정보가 없어 여기서는 살펴볼 수 없어요. 어떤 한약인지 약사에게 알려 주고 함께 먹어도 되는지 확인하세요.",
                   ["지금 먹는 한약(먹을 계획인 한약 포함)과 이 약을 함께 먹어도 되는지 알려 주세요.",
                    "한약에 어떤 약재가 들어 있는지, 이 약과 겹치거나 주의할 것이 있는지 알려 주세요."]),
    "SUP-FOOD": ("건강식품·영양제는 식약처 의약품 허가 자료에 없어 여기서는 살펴볼 수 없어요. 제품 이름을 약사에게 알려 주고 함께 먹어도 되는지 확인하세요.",
                 ["먹고 있는 건강식품·영양제와 이 약을 함께 먹어도 되는지 알려 주세요.",
                  "함께 먹을 때 시간을 나눠서 먹어야 하는지 알려 주세요."]),
}
VISIT_QUESTIONS = {  # 버튼을 눌렀을 때는 눌린 상황 그대로 질문 1개만 만든다(사용자가 직접 쓰지 않은 질문을 덧붙이지 않는다)
    "SIT-STOMACH": ["약을 먹고 속이 불편한데, 먹는 시간이나 방법을 바꿔야 하는지 알려 주세요."],
    "SIT-OTHERDRUG": ["지금 먹는 다른 약과 이 약을 같이 먹어도 되는지 확인해 주세요."],
    "SIT-MISSED": ["약 먹는 시간을 놓쳤을 때 이 약은 어떻게 해야 하나요?"],
    "SIT-DROWSY": ["졸리거나 어지러운 것이 약 때문일 수 있는지 확인해 주세요."],
    "SIT-PREG": ["임신·수유 중인데 이 약을 계속 먹어도 되는지 확인해 주세요."],
}
# 질문 → 찾을 원문 (warning_type 또는 life_flag)
HEADLINES = {  # 근거 문장이 있을 때만 쓰는 고정 안내(약사 확인 대상). 판단·권유는 허가 문서가 말하는 범위 안에서만.
    "GEN-ALCOHOL": "술에 관한 주의 문구가 있어요. 약을 먹는 동안 술은 마시기 전에 약사에게 먼저 확인하세요.",
    "GEN-DROWSY": "졸리거나 어지러우면 운전·기계 조작은 쉬세요. 계속되면 약사에게 물어보세요.",
    "GEN-SIDEEFF": "숨쉬기 힘들거나 얼굴이 붓는 등 심하면 바로 119에 전화하세요. 그 밖에 이상하면 약사에게 알리세요.",
    "GEN-PREG": "임신·수유 중이면 먹기 전에 의사·약사에게 꼭 알려 주세요.",
    "GEN-EFFICACY": "허가 문서에 적힌 이 약의 효능·효과예요. 안심이님에게 이 약이 왜 처방이 되었는지는 처방한 의사와 조제한 약사에게 물어보셔야 해요.",
    "GEN-HOWTO": "먹는 시간과 횟수는 처방전과 복약 시간표를 따르세요. 아래는 허가 문서의 용법 원문이에요.",
    "FREE": "질문과 가까운 허가 문서의 문장을 찾았어요. 내 상황에 맞는지는 약사에게 확인하세요.",
}
CALL_USER = "안심이님, "


def _call(text: str) -> str:
    """답변 첫 문장 맨 앞에 호칭을 한 번만 붙인다(이미 있으면 그대로). 원문 인용·응급 문구에는 쓰지 않는다."""
    return text if "안심이님" in text else CALL_USER + text


REFUSALS = {k: (_call(v[0]), *v[1:]) for k, v in REFUSALS.items()}
SUPPLEMENT_ANSWERS = {k: (_call(v[0]), *v[1:]) for k, v in SUPPLEMENT_ANSWERS.items()}
HEADLINES = {k: _call(v) for k, v in HEADLINES.items()}
PER_DRUG = {  # 약마다 한 줄 요약: (허가 문서에 문구 있음, 없음)
    "GEN-DROWSY": ("졸음·어지러움 주의 문구가 있어요", "허가 문서에서 찾지 못했어요. 졸리면 약사에게 물어보세요"),
    "GEN-PREG": ("임신·수유 관련 문구가 있어요", "허가 문서에서 찾지 못했어요. 약사에게 물어보세요"),
}
PAREN_RE = re.compile(r"\(.*?\)")
EVIDENCE_LABEL = "근거 (식약처 허가 문서 원문)"

WARN_RULES = {
    "GEN-ALCOHOL": {"flags": {"ALCOHOL"}, "lead": "술에 대해 허가 문서에는 이렇게 나와 있어요."},
    "GEN-DROWSY": {"flags": {"DROWSY", "DIZZY", "DRIVING"}, "lead": "졸음·어지러움·운전에 대해 허가 문서에는 이렇게 나와 있어요."},
    "GEN-SIDEEFF": {"types": {"ADVERSE"}, "emergency": True, "lead": "이런 증상이 나타나면 상담하라고 허가 문서에 나와 있어요."},
    "GEN-PREG": {"types": {"SPECIAL_POP"}, "lead": "임신·수유 등에 대해 허가 문서에는 이렇게 나와 있어요."},
}


def select_presets(presets: list[dict], flags: dict) -> dict:
    """show_when을 처방 약·건강정보와 대조해 화면에 보일 질문을 고른다(규칙만)."""
    def ok(p):
        sw = p.get("show_when") or {}
        if "life_flag" in sw and not flags.get("life_flags", set()) & {sw["life_flag"]}:
            return False
        if sw.get("has_diagnosis") and not flags.get("has_diagnosis"):
            return False
        if sw.get("pregnancy_or_breastfeeding") and not flags.get("pregnancy"):
            return False
        return True
    gen = [p for p in presets if p["category"] == "GENERAL" and p["preset_code"] != "GEN-LIFE" and ok(p)]
    gen.sort(key=lambda p: p["sort_order"])
    sit = sorted((p for p in presets if p["category"] == "SITUATION" and ok(p)), key=lambda p: p["sort_order"])
    bnd = [p for code in SHOWN_BOUNDARY for p in presets if p["preset_code"] == code]
    return {"general": gen[:SHOWN_GENERAL + 2], "boundary": bnd, "situations": sit}


EASY_PREFIX = "식약처 e약은요 – "


def _cite(cites: list[dict], item_name: str, quoted: str, prefix: str = SOURCE_PREFIX) -> int:
    title = prefix + item_name
    for c in cites:
        if c["source_title"] == title and c["quoted_text"] == quoted:
            return c["ref_no"]
    n = len(cites) + 1
    cites.append({"ref_no": n, "source_kind": "DRUG_WARNING", "source_title": title, "quoted_text": quoted})
    return n


def _result(status, content, safety="SAFE", cites=None, follow=None, visit=None, refusal=None, headline=None):
    return {"headline": headline, "answer_status": status, "safety_label": safety, "is_refusal": status == "REFUSED",
            "safety_rule_hit": refusal, "content": content, "citations": cites or [],
            "follow_up_presets": follow or [], "visit_questions": visit,
            "disclaimer": DISCLAIMER, "ai_generated": False}


def answer_preset(code: str, items: list[dict]) -> dict:
    """items: [{item_name, ud: [허가 용법 문단], warnings: [{warning_type, sentence, life_flags, is_emergency}]}]"""
    if code in REFUSALS:
        text, rule, follow = REFUSALS[code]
        visit = ["이 약을 처방한 이유와 어떤 증상에 쓰는 약인지 알려 주세요."] if code == "BND-WHY" else None
        return _result("REFUSED", text, "BOUNDARY", follow=follow, visit=visit, refusal=rule)
    if code in SUPPLEMENT_ANSWERS:
        text, visit = SUPPLEMENT_ANSWERS[code]
        return _result("ANSWERED", text, visit=visit)
    if code in VISIT_QUESTIONS:
        return _result("ANSWERED", "병원·약국에서 물어볼 질문을 정리했어요. 답은 의사·약사에게 들으세요.",
                       visit=VISIT_QUESTIONS[code])
    if code == "GEN-EFFICACY":
        cites, lines = [], []
        found = 0
        for it in items:
            paras = [p for p in (it.get("ee") or []) if p and len(p) <= EFFICACY_MAX_LEN and not MARKUP_RE.search(p)
                     and len(HANGUL_RE.findall(p)) >= 4][:EFFICACY_MAX_ITEMS]  # 조각("* 180 mg")은 뺀다. 일부만 보여 주면 효능이 빠진 것처럼 읽힌다
            if paras:
                found += 1
                refs = " ".join(f"[{_cite(cites, it['item_name'], p)}]" for p in paras)
                lines.append(f"{it['item_name']}: " + " ".join(paras) + " " + refs)
            else:
                lines.append(f"{it['item_name']}: 허가 문서에서 효능·효과 문구를 찾지 못했어요. 약사에게 확인하세요.")
        if not found:
            return _result("NO_EVIDENCE", NO_EVIDENCE, follow=["GEN-HOWTO"], headline="이 질문은 허가 문서에서 확인할 수 없어요. 약사에게 물어보세요.")
        return _result("ANSWERED", "\n".join(lines), cites=cites, follow=["GEN-HOWTO", "GEN-SIDEEFF"], headline=HEADLINES["GEN-EFFICACY"])
    if code in ("GEN-HOWTO", "GEN-ALCOHOL"):
        return answer_decision(code, items)
    if code == "GEN-HOWTO":
        cites, lines = [], []
        for it in items:
            paras = it.get("ud") or []
            if paras:
                refs = " ".join(f"[{_cite(cites, it['item_name'], p)}]" for p in paras[:MAX_SENTENCES_PER_ITEM])
                lines.append(f"{it['item_name']}: " + " ".join(paras[:MAX_SENTENCES_PER_ITEM]) + " " + refs)
        if not lines:
            return _result("NO_EVIDENCE", NO_EVIDENCE)
        return _result("ANSWERED", "\n".join(lines), cites=cites, follow=["GEN-SIDEEFF"], headline=HEADLINES["GEN-HOWTO"])
    rule = WARN_RULES.get(code)
    if not rule:
        return _result("NO_EVIDENCE", NOT_READY)
    cites, lines, per = [], [], []
    for it in items:
        cand = []
        for w in it.get("warnings") or []:
            hit = (rule.get("flags") and set(w.get("life_flags") or []) & rule["flags"]) \
                or (rule.get("types") and w["warning_type"] in rule["types"]) \
                or (rule.get("emergency") and w.get("is_emergency"))
            sent = clean_sentence(w["sentence"]) if hit else None
            if sent and rule.get("emergency") and TRIAL_RE.search(sent):
                sent = None
            if sent and len(sent) <= MAX_SENTENCE_LEN and not MARKUP_RE.search(sent):
                cand.append((0 if w.get("is_emergency") else 1, len(sent), sent))
        cand.sort(key=lambda c: (c[0], c[1]))  # 중지·상담 문구 먼저, 짧은 문장 먼저
        picked = list(dict.fromkeys(c[2] for c in cand))[:MAX_SENTENCES_PER_ITEM]
        per.append((PAREN_RE.sub("", it["item_name"]).strip(), bool(picked)))
        if picked:
            refs = " ".join(f"[{_cite(cites, it['item_name'], s)}]" for s in picked)
            lines.append(f"{it['item_name']}: " + " ".join(brief(x) for x in picked) + " " + refs)
    if not lines:
        return _result("NO_EVIDENCE", NO_EVIDENCE, follow=["SIT-OTHERDRUG"], headline="이 질문은 허가 문서에서 확인할 수 없어요. 약사에게 물어보세요.")
    head = HEADLINES[code]
    if code in PER_DRUG:
        head += "\n" + "\n".join(f"· {n}: {PER_DRUG[code][0 if ok else 1]}" for n, ok in per)
    return _result("ANSWERED", "\n".join(lines), cites=cites, headline=head,
                   follow=[c for c in ("GEN-DROWSY", "GEN-SIDEEFF") if c != code][:2])


def answer_emergency(text: str) -> dict:
    return _result("EMERGENCY", text, "EMERGENCY", refusal="RULE_EMERGENCY")


def answer_free(hits: list[dict]) -> dict:
    """RAG 결과(질문과 가까운 원문 문장)를 그대로 보여 준다. 없으면 '확인할 수 없어요'."""
    if not hits:
        return _result("NO_EVIDENCE", NO_EVIDENCE, follow=["SIT-OTHERDRUG"], headline="이 질문은 허가 문서에서 확인할 수 없어요. 약사에게 물어보세요.")
    cites, lines = [], []
    for h in hits:
        lines.append(f"{h['item_name']}: {h['text']} [{_cite(cites, h['item_name'], h['text'])}]")
    return _result("ANSWERED", "\n".join(lines), cites=cites, follow=["GEN-SIDEEFF"], headline=HEADLINES["FREE"])


SUMMARY_AFTER = 10  # 메시지가 이 수를 넘으면 요약한다(CHT-001)
SUMMARY_MAX_LINES = 12
_RESULT = {"ANSWERED": "원문을 찾았어요", "NO_EVIDENCE": "확인할 수 없었어요", "REFUSED": "안전 안내를 드렸어요", "EMERGENCY": "응급 안내를 드렸어요"}


def build_summary(messages: list[dict]) -> str:
    """질문과 결과만 간추린다(규칙, AI 없음). messages: 시간 순 [{role, content, answer_status}]."""
    rows, pending = [], None
    for m in messages:
        if m["role"] == "USER":
            pending = m["content"]
        elif m["role"] == "ASSISTANT" and pending is not None:
            rows.append((pending, _RESULT.get(m.get("answer_status"), "")))
            pending = None
    seen, uniq = set(), []
    for q, r in rows:
        if q not in seen:
            seen.add(q)
            uniq.append((q, r))
    shown = uniq[-SUMMARY_MAX_LINES:]
    head = f"지금까지 물어본 내용 {len(uniq)}개" + (f" (최근 {len(shown)}개)" if len(shown) < len(uniq) else "")
    return head + "\n" + "\n".join(f"· {q} — {r}" for q, r in shown)


# ───── 된다/안 된다, 식전/식후를 분명히 말하는 질문(GEN-ALCOHOL, GEN-HOWTO) ─────
AVOID_RE = re.compile(r"피[하할해]|금지|마시지|삼가|하지\s*말|투여하지|복용하지")
ASK_PHARM = "약사에게 문의하세요."


def _meal_word(text: str) -> str | None:
    """'식후'만 또는 '식전'만 있을 때만 정한다. 둘 다 있거나 공복·식간처럼 애매하면 None."""
    after, before = "식후" in text, "식전" in text
    if after and not before:
        return "식후"
    if before and not after:
        return "식전"
    return None


def meal_decision(it: dict) -> tuple[str, list[str], list[str]]:
    """약 하나의 식사 기준: (안내 한 줄, 근거 줄, 허가문서 인용 문장). 처방 원문 > 허가 문서 > 약사 문의."""
    name = it["item_name"]
    tt = (it.get("timing_text") or "").strip()
    w = _meal_word(tt) if tt else None
    if w:
        return f"{name}: 처방전 기준 {tt}에 드세요.", [f"{name}: 처방전에 '{tt}'이라고 적혀 있어요."], []
    easy = (it.get("easy_use") or "").strip()
    easy_sents = meal_sentences([easy]) if easy and not MARKUP_RE.search(easy) else []
    for sent in easy_sents:  # e약은요(쉬운 말, 일반의약품만 있음)
        w = _meal_word(sent)
        if w and not AVOID_RE.search(sent):
            return f"{name}: {w}에 드세요. 식약처 쉬운 설명에 나와 있어요. 처방전의 안내가 우선이에요.", [f"{name}: {sent}"], [sent]
    sents = meal_sentences(it.get("ud") or [])
    for sent in sents:
        w = _meal_word(sent)
        if w and not AVOID_RE.search(sent):
            return f"{name}: 허가 문서에는 {w}에 먹도록 나와 있어요. 처방전의 안내가 우선이에요.", [f"{name}: {sent}"], [sent]
    if sents:
        if any("공복" in x and AVOID_RE.search(x) for x in sents):
            return (f"{name}: 빈속(공복)에는 먹지 않는 게 좋다고 나와 있어요. 식전·식후 정확한 시간은 {ASK_PHARM}",
                    [f"{name}: {s}" for s in sents], sents)
        return f"{name}: 식사와 관련한 주의 문구가 있어요. {ASK_PHARM}", [f"{name}: {s}" for s in sents], sents
    return f"{name}: 처방전에 식사 기준이 적혀 있지 않아요. {ASK_PHARM}", [], []


def alcohol_decision(it: dict) -> tuple[str, list[str]]:
    name = it["item_name"]
    sents = list(dict.fromkeys(
        w["sentence"] for w in it.get("warnings") or []
        if "ALCOHOL" in (w.get("life_flags") or []) and len(w["sentence"]) <= MAX_SENTENCE_LEN and not MARKUP_RE.search(w["sentence"])))
    sents = sorted(sents, key=len)[:MAX_SENTENCES_PER_ITEM]
    if not sents:
        return f"{name}: 허가 문서에서 술에 관한 문구를 찾지 못했어요. {ASK_PHARM}", []
    if any(AVOID_RE.search(x) for x in sents):
        return f"{name}: 술은 피하세요. 허가 문서에 피하라고 나와 있어요.", sents
    return f"{name}: 술에 관한 주의 문구가 있어요. 마시기 전에 약사에게 확인하세요.", sents


def answer_decision(code: str, items: list[dict]) -> dict:
    cites, evidence, heads = [], [], []
    for it in items:
        if code == "GEN-ALCOHOL":
            head, sents = alcohol_decision(it)
            quotes = sents
            ev = [f"{it['item_name']}: {x}" for x in sents]
        else:
            head, ev, quotes = meal_decision(it)
        heads.append(head)
        easy_txt = it.get("easy_use") or ""
        refs = " ".join(f"[{_cite(cites, it['item_name'], q, EASY_PREFIX if q in easy_txt else SOURCE_PREFIX)}]" for q in quotes)
        if ev:
            evidence.append(" ".join(ev) + (" " + refs if refs else ""))
    follow = ["GEN-DROWSY", "GEN-SIDEEFF"] if code == "GEN-ALCOHOL" else ["GEN-SIDEEFF"]
    # 약사 문의로 끝나는 약은 바로 물어볼 질문을 만들어 준다(답이 아니라 질문만)
    ask = [it["item_name"] for it, h in zip(items, heads) if ASK_PHARM in h]
    topic = "복용 중에 술을 마셔도 되는지" if code == "GEN-ALCOHOL" else "식사 전에 먹는지, 후에 먹는지"
    visit = [f"{n}: {topic} 알려 주세요." for n in ask] or None
    return _result("ANSWERED", "\n".join(evidence) or "근거로 보여 줄 문장이 없어요.", cites=cites, follow=follow,
                   headline=_call("약마다 허가 문서를 확인한 결과예요.") + "\n" + "\n".join(heads), visit=visit)


def answer_pairs(items: list[dict], pairs: list[dict], dups: list[dict] | None = None) -> dict:
    res = _answer_pairs(items, pairs, dups)
    n0 = len((res["headline"] or "").split("\n")) if res.get("headline") else 0
    lv = list(res.get("headline_levels") or [])
    lv += [None] * (n0 - len(lv))

    def apr(text):  # 승인 절차 확인이 필요한 약 안내(APR 단계: 연하늘 바탕·파란 테두리)
        res["headline"] = (res["headline"] or "") + "\n" + text
        lv.append("APR")
    if any(i.get("anticancer") for i in items):  # 항암제: 병용 요법 승인 기준은 이 서비스가 확인하지 못한다
        from app.services.guide_builder import ANTICANCER_NOTE
        apr(ANTICANCER_NOTE)
        res["visit_questions"] = (res["visit_questions"] or []) + ["◆ 함께 쓰는 약의 조합이 건강보험심사평가원 기준에서 인정되는 병용요법인지, 승인 절차가 필요한지 알려 주세요."]
    from app.services.approval import approval_notes
    for n in approval_notes(items):
        apr(n["text"])
    if any(i.get("rare") for i in items):
        from app.services.guide_builder import RARE_NOTE
        apr(RARE_NOTE)
    res["headline_levels"] = lv
    return res


def _answer_pairs(items: list[dict], pairs: list[dict], dups: list[dict] | None = None) -> dict:
    """처방 약과 직접 추가한 약을 합친 목록에서 식약처 고시의 병용 금기 조합을 원문 그대로 보여 준다(2026-12-02).
    pairs: [{item_seq_a, item_seq_b, prohbt_content, remark}]"""
    name = {i["item_seq"]: PAREN_RE.sub("", i["item_name"]).strip() for i in items}
    follow = ["SIT-OTHERDRUG"]
    visit = ["지금 먹는 다른 약·영양제와 함께 먹어도 되는지 알려 주세요."]
    if len(items) < 2:
        return _result("ANSWERED", "약이 하나라서 함께 먹는 약의 조합은 확인할 수 없어요. 다른 약이 있으면 안내서에서 '다른 약이 있어요'로 추가해 보세요.",
                       follow=follow, visit=visit,
                       headline="약이 하나라서 함께 먹는 약의 조합은 확인할 수 없어요. 다른 약이 있으면 약사에게 꼭 알려 주세요.")
    dups = [d for d in (dups or []) if len({q for q in d["seqs"] if q in name}) >= 2]
    if not pairs and not dups:
        return _result("ANSWERED", "올려 주신 약(추가한 약 포함)끼리는 식약처 금기·주의 정보에서 함께 먹으면 안 된다고 올라 있는 조합이 없어요. 안전하다는 뜻은 아니에요.",
                       follow=follow, visit=visit,
                       headline="올려 주신 약끼리는 함께 먹으면 안 된다고 올라 있는 조합이 없어요. 안전하다는 뜻은 아니에요. 처방에 없는 약·영양제는 약사에게 확인하세요.")
    from app.services.guide_builder import _josa
    cites, lines, seen, vq = [], [], set(), []
    for p in pairs:
        key = (frozenset((p["item_seq_a"], p["item_seq_b"])), (p.get("prohbt_content") or "").strip())
        if key in seen:  # (A,B)와 (B,A)로 두 번 들어온 같은 조합은 한 번만
            continue
        seen.add(key)
        a, b = name.get(p["item_seq_a"], p["item_seq_a"]), name.get(p["item_seq_b"], p["item_seq_b"])
        quoted = (p.get("prohbt_content") or "").strip() or "식약처 고시에 함께 복용 금기 조합으로 올라 있어요."
        n = _cite(cites, f"함께 복용 금기 ({a} + {b})", quoted, prefix="식약처 고시 의약품 적정사용(DUR) 정보 – ")
        lines.append(f"· {a} + {b}: 함께 먹으면 안 되는 조합으로 올라 있어요. [{n}]")
        vq.insert(len([q for q in vq if q.startswith("⚠ ")]), f"⚠ {a}{_josa(a, '과', '와')} {b}{_josa(b, '을', '를')} 함께 먹어도 되나요? (식약처 금기 조합으로 올라 있다고 해요)")  # 금기 질문은 맨 앞(응급 질문처럼 우선)
    names = [ln.split(":")[0].lstrip("· ") for ln in lines]  # 어떤 약끼리인지 첫 화면에서 바로 보이게
    dup_names = []
    for d in dups:  # 같은 성분·같은 효능군: 공식 자료에 올라 있는 것만
        group = " + ".join(name[q] for q in d["seqs"] if q in name)
        if d["kind"] == "INGREDIENT":
            lab = f"({d['label']})" if d.get("label") else ""
            if d.get("source") == "MFDS":
                n = _cite(cites, f"같은 주성분 ({group})", f"허가정보 주성분에 같은 성분이 들어 있어요: {d['label']}", prefix="식약처 의약품 제품 허가정보 – ")
            else:
                n = _cite(cites, f"같은 주성분 ({group})", "건강보험심사평가원 약가 정보에서 주성분코드가 같은 품목이에요.", prefix="건강보험심사평가원 약가 마스터 – ")
            lines.append(f"· {group}: 같은 성분{lab}이 들어 있는 약으로 올라 있어요. 겹쳐 먹는 건 아닌지 약사에게 확인하세요. [{n}]")
        else:
            n = _cite(cites, f"같은 효능군 ({group})", f"효능군: {d['label']}", prefix="식약처 고시 의약품 적정사용(DUR) 효능군 중복 정보 – ")
            lines.append(f"· {group}: 같은 효능군({d['label']})으로 올라 있어요. 같은 계열 약을 함께 먹는 건 아닌지 약사에게 확인하세요. [{n}]")
        why = f"같은 성분: {d['label']}" if d["kind"] == "INGREDIENT" and d.get("label") else ("같은 성분" if d["kind"] == "INGREDIENT" else f"같은 효능군: {d['label']}")
        dup_names.append(f"{group} ({why})")
        vq.append(f"※ {group}: {why.replace(': ', '(') + ')' if ': ' in why else why}이라고 올라 있어요. 함께 먹어도 되는지, 겹쳐 먹는 건 아닌지 알려 주세요.")
    head, lv = [], []  # 첫 화면 줄과 줄마다의 단계: BAN(금기) / DUP(같은 성분·효능군), *_H는 그 제목 줄

    def put(title, level, items):
        head.append(title)
        lv.append(level + "_H" if level else None)
        for it in items:
            head.append(f"· {it}")
            lv.append(level)
    if names:
        put("함께 먹으면 안 되는 조합이 있어요. 먹기 전에 꼭 약사에게 확인하세요.", "BAN", names)
    else:
        put("함께 먹으면 안 된다고 올라 있는 조합은 없어요. 안전하다는 뜻은 아니에요.", None, [])
    if dup_names:
        put("같은 성분이거나 같은 효능군으로 올라 있는 약이 있어요. 겹쳐 먹는 건 아닌지 약사에게 확인하세요.", "DUP", dup_names)
    res = _result("ANSWERED", "\n".join(lines), cites=cites, follow=follow, visit=vq + visit, headline="\n".join(head))
    res["headline_levels"] = lv
    return res
