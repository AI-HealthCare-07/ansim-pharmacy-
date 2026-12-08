"""확인한 약마다 공식 자료의 원문 문장을 모아 안내서를 만든다(AI 없음, 순수 규칙 모듈).

원칙(2026-11-27·11-30 결정)
- 문장을 새로 쓰지 않는다. 허가정보 본문·주의 문장·의약품 정보(DUR) 원문 그대로 보여 준다.
- 근거가 없는 항목은 '확인할 수 없어요'. 항목이 없어도 '안전하다'고 쓰지 않는다.
- 진단과 약을 짝짓거나 처방이 맞는지 판정하지 않는다(D-12).
- 사용자 화면에는 'DUR'을 쓰지 않는다(D-23).
- 최종 문구(면책·응급)는 약사 확인 대상이다.
"""
from __future__ import annotations

import re

MARKUP_RE = re.compile(r"</?[a-zA-Z][^>]*>|style\s*=")  # 표가 글자로 섞여 들어온 문단(<tbody> 등)
TABLE_NOTE = "표로 된 내용은 여기에 옮기지 않았어요. 허가 원문이나 약사에게 확인해 주세요."
# 응급 카드 규칙(허용 목록 방식): 아래 둘 중 하나일 때만 올린다. 그 밖의 "중지·상담" 문구는 약별 이상반응에서 보여 준다.
#  - STRONG: 119급 증상을 직접 말하는 문장(호흡곤란·쇽·아나필락시·의식소실 등)
#  - ACTION: "즉시/바로" 하라는 행동 문장(즉시 중지하고 의사와 상의 등)
# "관찰하다가 이상이 있으면 중지" 같은 경과관찰 문장은 MONITOR로 제외한다(2026-12-03 쌍화탕 사례).
EMERG_STRONG_RE = re.compile(r"119|응급|쇼크|쇽|아나필락시|호흡\s*곤란|숨\s*쉬기|숨이\s*차|의식\s*(소실|저하|을\s*잃)")
EMERG_ACTION_RE = re.compile(r"(즉시|바로).{0,25}(중지|중단|복용하지|투여하지|진찰|상담|의사|병원)|(중지|중단).{0,12}(즉시|바로)")
EMERG_MONITOR_RE = re.compile(
    r"관찰을?\s*(충분히|잘)|충분히\s*관찰|경과를?\s*관찰|정기적으로|주의\s*깊게"      # 경과관찰 후 중지
    r"|적절한\s*처치|처치를\s*(한|하)"                                            # 의료진용 처치 지시
    r"|장기(간)?(에\s*걸쳐)?\s*[가-힣 ]{0,10}(투여|사용)"                                        # 장기 사용 시 감작 등(급성 응급 아님)
    r"|빈도\s*:|기타\s*[:：]|위세척|투석|다음과\s*같은|이와\s*같은|^(등과|창백|하고[,\s]|나타나는\s*경우|또한|만일)|(면역계|신경계|소화기계|호흡기계|혈액계|간담도계|비뇨기계|피부)[^.]{0,12}[,:]")  # 이상반응 계통별 나열


def is_emergency_card_sentence(text: str) -> bool:
    if len(text) < 12:  # "호흡곤란" 같은 낱말 조각은 카드 문장으로 쓰지 않는다
        return False
    return bool(EMERG_STRONG_RE.search(text) or EMERG_ACTION_RE.search(text)) and not EMERG_MONITOR_RE.search(text)
EMERG_MAX_LEN = 200
EMERG_SKIP_RE = re.compile(r"과량|과다\s*투여|투여했을\s*때|투여\s*중단\s*후|복용\s*중단\s*후")  # 응급 행동이 아닌 문장(과량 처치법, 끊은 뒤 증상)
NUM_HEAD_RE = re.compile(r"^\s*\d+\)\s*")
import xml.etree.ElementTree as ET

from app.services.warning_split import _clean

UNAVAILABLE = "확인할 수 없어요"
# 고정 문구: docs/wireframe_5screens_초안.md 9-2 (약사 확인 대상)
EMERGENCY_NOTICE = "숨쉬기 힘들거나 얼굴·입술·목이 붓거나 온몸에 두드러기가 나면 바로 119에 전화하거나 가까운 응급실로 가세요."
DISCLAIMER = ("이 내용은 식약처·건강보험심사평가원 자료를 그대로 모아 보여 드리는 참고 정보예요. 진단이나 처방을 대신하지 않으며, "
              "약을 끊거나 양을 바꾸는 일은 반드시 의사·약사와 상의하세요.")
SERVICE_SCOPE = "안심약국은 올려 주신 처방의 약만 살펴봐요. 다른 약은 병원·약국에서 함께 확인해 주세요. 진단이나 처방, 약사의 복약지도를 대신하지 않아요."
OFF_LABEL_NOTE = "처방 이유가 궁금하면 의사·약사에게 물어보세요. 임의로 끊지 마세요."
CHECK_SCOPE_NOTES = [
    "올려 주신 처방의 약끼리만 확인했어요. 다른 병원 약이나 사서 드시는 약이 있으면 약사에게 함께 보여주세요.",
    "영양제·건강기능식품은 식약처 금기·주의 정보에 없어서 여기서 살펴볼 수 없어요.",
]
NO_ALERT = "올려 주신 약끼리는 식약처 금기·주의 정보에서 확인된 항목이 없어요. 함께 먹어도 안전하다는 뜻은 아니에요."
OTHER_MEDS_QUESTION = {"text": "다른 병원 약이나 사서 드시는 약·영양제가 있나요?",
                       "choices": [{"value": "yes", "label": "있어요"}, {"value": "no", "label": "없어요"}, {"value": "later", "label": "다음에"}],
                       "note": "답은 저장하지 않고, 아래 질문을 만드는 데만 써요."}
NO_WARNING = "공식 주의 문구 없음 (복용 후 몸 상태를 확인하세요)"
# 허가 정보 6유형 표시 순서·이름(와이어프레임 화면 3: 임신·수유·고령자가 맨 위)
TYPE_LABELS = {
    "SPECIAL_POP": "임신·수유·고령자", "CONTRAINDICATION": "먹으면 안 되는 경우",
    "CAUTION": "신중히 먹어야 하는 경우", "ADVERSE": "주요 부작용",
    "DAILY_LIFE": "일상생활 주의", "INTERACTION": "함께 먹는 약·음식",
}
TYPE_ORDER = tuple(TYPE_LABELS)
DUR_LABELS = {  # 와이어프레임 DurBadge 라벨. DB(dur_api_items.dur_type)에는 한글 유형명이 들어 있다. 모르는 유형은 '주의 항목'
    "병용금기": "함께 복용 금기", "임부금기": "임부 금기", "노인주의": "고령자 주의", "특정연령대금기": "연령 주의",
    "용량주의": "용량 주의", "투여기간주의": "먹는 기간 주의", "효능군중복": "같은 효능 약 중복", "분할주의": "나누거나 부수면 안 되는 약",
    "CONCOMITANT": "함께 복용 금기", "PREGNANCY": "임부 금기", "ELDERLY": "고령자 주의", "AGE": "연령 주의",
    "DOSE": "용량 주의", "PERIOD": "먹는 기간 주의", "DUPLICATE": "같은 효능 약 중복", "SPLIT": "나누거나 부수면 안 되는 약",
}
ANTICANCER_NOTE = ("항암제는 함께 쓰는 약의 조합(병용 요법)에 건강보험 승인·공고 절차가 따로 있어요. 어떤 병용에 승인이 필요한지 이 서비스는 확인하지 못해요. "
                   "'함께 먹으면 안 되는 조합이 없다'는 결과가 병용해도 된다는 뜻이 아니니, 담당 의사·약사에게 승인 절차를 먼저 확인하세요.")  # 약사 확인 대상


RARE_NOTE = ("희귀의약품으로 지정된 약이에요. 사용·건강보험 적용 기준이 일반 약과 다를 수 있고, 함께 쓰는 약에 따로 확인할 것이 있을 수 있어요. "
             "이 서비스는 그 기준을 확인하지 못하니 의사·약사에게 확인하세요.")  # 약사 확인 대상


from app.services.approval import CATEGORY_LABEL, approval_notes  # noqa: E402


def is_anticancer(class_no, class_name, atc_code=None) -> bool:
    """의약품 분류번호가 042x(항악성종양제·종양치료제; DB에는 '04210'처럼 앞에 0이 붙어 있다)이거나 분류명에 '종양'이 들어 있으면 항암제로 본다."""
    return bool(re.match(r"0?42", str(class_no or "").strip()) or "종양" in str(class_name or "")
                or str(atc_code or "").upper().startswith("L01"))  # ATC L01 = 항악성종양제


DUR_NO_TEXT = "식약처 고시에 올라 있는 항목이에요. 구체적인 내용은 약사에게 확인해 주세요."  # 약사 확인 대상


def permit_paragraphs(xml_text: str | None, include_titles: bool = False) -> list[str]:
    """허가 본문 XML(효능·용법)을 문단 원문 목록으로. 비었거나 읽을 수 없으면 빈 목록.

    include_titles=True: 효능·효과처럼 내용이 ARTICLE 제목(title)에만 적힌 약(예: 쎄레브렉스·리리카)도
    제목을 문서 순서대로 함께 읽는다. 용법·주의 본문에는 쓰지 않는다(제목이 소제목이라 섞이면 안 된다).
    """
    if not (xml_text or "").strip():
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    out, had_table = [], False
    for p in root.iter():
        if p.tag == "ARTICLE" and include_titles:
            t = _clean(p.get("title") or "")
            if t and not MARKUP_RE.search(t) and t not in out:
                out.append(t)
            continue
        if p.tag != "PARAGRAPH":
            continue
        s = _clean("".join(p.itertext()))
        if s and MARKUP_RE.search(s):
            had_table = True  # 표 태그가 섞인 문단은 보여 주지 않고 한 줄로만 알린다
        elif s:
            out.append(s)
    if had_table:
        out.append(TABLE_NOTE)
    return out


class _Cites:
    def __init__(self):
        self.items: list[dict] = []

    def add(self, source_kind: str, title: str, base_date: str | None, quoted: str | None = None) -> int:
        for c in self.items:
            if c["source_kind"] == source_kind and c["source_title"] == title:
                return c["ref_no"]
        n = len(self.items) + 1
        self.items.append({"ref_no": n, "source_kind": source_kind, "source_title": title,
                           "base_date": base_date, "quoted_text": quoted})
        return n


PAREN_RE_G = re.compile(r"\(.*?\)")


def _josa(word: str, with_final: str, without_final: str) -> str:
    """마지막 글자에 받침이 있으면 with_final, 없으면 without_final(한글이 아니면 without_final)."""
    ch = (word or " ")[-1]
    if "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28:
        return with_final
    return without_final


def _fmt_date(s) -> str | None:
    s = re.sub(r"\D", "", str(s or ""))
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 else None


def assemble_guide(items: list[dict], pairs: list[dict], skipped: list[dict] | None = None,
                   other_meds: str | None = None, dups: list[dict] | None = None) -> dict:
    """items: [{item_id, drug_name, item_seq, item_name, entp_name, ee, ud, storage, change_date,
                warnings:[{warning_type, article_title, sentence, is_emergency, life_flags}],
                dur_items:[{dur_type, prohbt_content, remark, notification_date}], status:{...}|None}]
       pairs: [{item_seq_a, item_seq_b, prohbt_content, remark, notification_date}]
       other_meds: 첫 확인 때의 짧은 질문 답('yes'|'no'|'later'|None). 저장하지 않고 이번 질문 목록에만 쓴다(D-16)."""
    cites = _Cites()
    out_items = []
    for it in items:
        title = f"식약처 의약품 제품 허가정보 – {it['item_name']}"
        base = _fmt_date(it.get("change_date"))
        ee, ud = permit_paragraphs(it.get("ee"), True), permit_paragraphs(it.get("ud"))
        storage = (it.get("storage") or "").strip()
        sec = {
            "efficacy": {"paragraphs": ee, "ref": cites.add("PERMIT", title, base) if ee else None},
            "usage": {"paragraphs": ud, "ref": cites.add("PERMIT", title, base) if ud else None},
            "storage": {"text": storage or None, "ref": cites.add("PERMIT", title, base) if storage else None},
        }
        for k in ("efficacy", "usage"):
            if not sec[k]["paragraphs"]:
                sec[k]["unavailable"] = UNAVAILABLE
        if not storage:
            sec["storage"]["unavailable"] = UNAVAILABLE
        by_type: dict[str, list] = {t: [] for t in TYPE_ORDER}
        for w in it.get("warnings") or []:
            if MARKUP_RE.search(w["sentence"] or ""):
                continue
            if w["warning_type"] in by_type:
                by_type[w["warning_type"]].append({
                    "text": w["sentence"], "article": w.get("article_title"),
                    "emergency": bool(w.get("is_emergency")), "life_flags": list(w.get("life_flags") or [])})
        warn_ref = cites.add("PERMIT_WARNING", title + " – 사용상의 주의사항", base) if any(by_type.values()) else None
        warnings = [{"type": t, "label": TYPE_LABELS[t], "sentences": by_type[t],
                     "empty_note": None if by_type[t] else NO_WARNING} for t in TYPE_ORDER]
        has_warn = any(by_type.values())
        dur, seen_dur = [], set()
        for d in it.get("dur_items") or []:
            t = d.get("dur_type")
            text = (d.get("prohbt_content") or "").strip() or None
            remark = (d.get("remark") or "").strip() or None
            if (t, text, remark) in seen_dur:  # 성분마다 같은 문구가 반복되는 것은 한 번만
                continue
            seen_dur.add((t, text, remark))
            ref = cites.add("DUR_ITEM", f"식약처 고시 의약품 적정사용(DUR) 정보 – {it['item_name']}", _fmt_date(d.get("notification_date")))
            dur.append({"type": t, "label": DUR_LABELS.get(t, "주의 항목"),
                        "text": text, "remark": remark, "ref": ref,
                        "by_ingredient": bool(d.get("by_ingredient"))})
        out_items.append({
            "item_id": it.get("item_id"), "drug_name": it["drug_name"], "item_seq": it["item_seq"],
            "item_name": it["item_name"], "entp_name": it.get("entp_name"), "sections": sec,
            "warnings": warnings, "warnings_ref": warn_ref,
            "no_warnings_note": None if has_warn else UNAVAILABLE,
            "dur_items": dur,
            "dur_no_text_note": DUR_NO_TEXT if any(not d["text"] and not d["remark"] for d in dur) else None,
            "dur_note": ("이 약에 이어진 금기·주의 정보가 없어요. 안전하다는 뜻은 아니에요." if not dur else None),
            "status": it.get("status"), "added": bool(it.get("added")), "ingredient_match": bool(it.get("ingredient_match")), "anticancer": bool(it.get("anticancer")), "rare": bool(it.get("rare")),
            "approval": list(it.get("approval") or []),
        })
    emergency = []  # 허가 원문 중 '중지하고 상의' 류 문장을 맨 위 응급 카드에 원문 그대로(짧게: 약마다 1건, 전체 3건)
    seen_em: set[str] = set()
    for it in out_items:
        picked = [sent for w in it["warnings"] for sent in w["sentences"]
                  if sent["emergency"] and is_emergency_card_sentence(sent["text"]) and len(sent["text"]) <= EMERG_MAX_LEN
                  and not EMERG_SKIP_RE.search(sent["text"]) and sent["text"] not in seen_em]
        picked.sort(key=lambda x: (0 if (EMERG_ACTION_RE.search(x["text"]) or "나타" in x["text"]) else 1, len(x["text"])))  # 행동·증상 문장을 먼저, 그다음 짧은 것
        for sent in picked[:1]:
            seen_em.add(sent["text"])
            emergency.append({"item_name": it["item_name"], "text": NUM_HEAD_RE.sub("", sent["text"]),
                              "article": sent.get("article"), "ref": it["warnings_ref"]})
    emergency = emergency[:3]
    name_of = {it["item_seq"]: it["item_name"] for it in items}
    out_pairs = []
    seen_pairs = set()
    for p in pairs:
        key = (frozenset((p["item_seq_a"], p["item_seq_b"])), (p.get("prohbt_content") or "").strip())
        if key in seen_pairs:  # (A,B)와 (B,A)로 두 번 들어온 같은 조합은 한 번만 보여 준다
            continue
        seen_pairs.add(key)
        ref = cites.add("DUR_PAIR", "식약처 고시 의약품 적정사용(DUR) 정보 – 함께 복용 금기", _fmt_date(p.get("notification_date")))
        out_pairs.append({"drug_a": name_of.get(p["item_seq_a"], p["item_seq_a"]),
                          "drug_b": name_of.get(p["item_seq_b"], p["item_seq_b"]),
                          "text": (p.get("prohbt_content") or "").strip() or None,
                          "remark": (p.get("remark") or "").strip() or None, "ref": ref})
    ask = []
    for p in out_pairs:
        ask.append({"question": f"{p['drug_a']}{_josa(p['drug_a'], '과', '와')} {p['drug_b']}{_josa(p['drug_b'], '을', '를')} 함께 먹어도 되나요?",
                    "reason": "식약처 금기·주의 정보에 함께 먹으면 안 되는 조합으로 올라 있어요.", "level": "BAN"})
    out_dups = []
    for d in dups or []:  # 같은 성분·같은 효능군: 공식 자료에 올라 있는 것만(dup_check)
        if d.get("kind") == "SAMEDRUG":  # 같은 약이 서로 다른 서류(또는 직접 추가)에 또 올라 있음 = 중복 처방 확인(하나로 합치지 않는다)
            n1 = PAREN_RE_G.sub("", name_of.get(d["seqs"][0], "")).strip()
            if n1:
                out_dups.append({"drugs": [n1], "text": "같은 약이 서로 다른 서류(또는 직접 추가)에 또 올라 있어요. 중복 처방일 수 있어요.", "source": "올려 주신 서류"})
                ask.append({"question": f"{n1}{_josa(n1, '이', '가')} 서로 다른 처방에 함께 올라 있어요. 같은 약이 중복 처방된 것인지 알려 주세요.",
                            "reason": "올려 주신 서류에서 같은 약이 두 번 확인됐어요.", "level": "DUP"})
            continue
        nm = [PAREN_RE_G.sub("", name_of[q]).strip() for q in d["seqs"] if q in name_of]
        if len(nm) < 2:
            continue
        group = " + ".join(nm)
        why = (f"같은 성분({d['label']})" if d.get("label") else "같은 주성분") if d["kind"] == "INGREDIENT" else f"같은 효능군({d['label']})"
        src = ("식약처 의약품 제품 허가정보" if d.get("source") == "MFDS" else "건강보험심사평가원 약가 정보") if d["kind"] == "INGREDIENT" else "식약처 DUR 효능군 중복 정보"
        out_dups.append({"drugs": nm, "text": f"{why}으로 올라 있어요.", "source": src})
        ask.append({"question": f"{group}: {why}이라고 올라 있어요. 함께 먹어도 되는지, 겹쳐 먹는 건 아닌지 알려 주세요.",
                    "reason": f"{src}에 올라 있는 항목이에요.", "level": "DUP"})
    for sk in skipped or []:
        ask.append({"question": f"{sk['drug_name']}은 어떤 약인가요?", "reason": sk["reason"] + "."
                    if not sk["reason"].endswith(("요", ".")) else sk["reason"]})
    anti = [it["item_name"] for it in out_items if it.get("anticancer")]
    if anti:
        ask.insert(0, {"question": f"{', '.join(anti)}과 함께 쓰는 약의 조합이 건강보험심사평가원 기준에서 인정되는 병용요법인지 알려 주세요.",
                       "reason": "항암제의 병용 요법은 건강보험 승인 기준이 따로 있어서 이 서비스로는 확인할 수 없어요.", "level": "APR"})
    rare = [it["item_name"] for it in out_items if it.get("rare")]
    if rare:
        ask.insert(0, {"question": f"{', '.join(rare)}은 희귀의약품이라고 들었어요. 함께 쓰는 약이나 건강보험 적용에서 따로 확인할 것이 있나요?",
                       "reason": "희귀의약품은 사용·보험 적용 기준이 따로 있을 수 있어서 이 서비스로는 확인할 수 없어요.", "level": "APR"})
    for n in approval_notes(out_items):
        ask.insert(0, {"question": f"{', '.join(n['drugs'])}: {CATEGORY_LABEL[n['category']]} 관련 승인·적용 기준을 확인해 주세요.",
                       "reason": "건강보험 승인·적용 기준이 따로 있을 수 있어서 이 서비스로는 확인할 수 없어요.", "level": "APR"})
    ask.append({"question": "처방받은 이유와 먹는 기간을 알려 주세요.",
                "reason": "처방 이유·끊기·양 조절은 의사·약사가 판단할 내용이에요."})
    if other_meds != "no":
        ask.append({"question": "지금 먹는 다른 약이나 영양제와 함께 먹어도 되나요?",
                    "reason": ("다른 약이나 영양제를 드시고 있다고 하셨어요. " if other_meds == "yes" else "")
                              + "처방에 없는 약은 여기서 알 수 없고, 영양제는 식약처 자료에 없어 살펴볼 수 없어요."})
    ask.sort(key=lambda a: {"BAN": 0, "DUP": 1, "APR": 2}.get(a.get("level"), 3))  # 금기 → 중복 → 승인 확인 → 나머지
    return {
        "approval_notes": approval_notes(out_items), "anticancer_note": ANTICANCER_NOTE if anti else None, "rare_note": RARE_NOTE if rare else None,
        "ai_generated": False, "generated_by": "RULE",
        "emergency_notice": EMERGENCY_NOTICE, "disclaimer": DISCLAIMER, "service_scope": SERVICE_SCOPE,
        "off_label_note": OFF_LABEL_NOTE, "check_scope_notes": CHECK_SCOPE_NOTES,
        "emergency_items": emergency, "other_meds_question": OTHER_MEDS_QUESTION,
        "items": out_items, "pairs": out_pairs, "dup_groups": out_dups, "skipped": skipped or [],
        "pairs_note": None if out_pairs else ("함께 먹으면 안 된다고 올라 있는 조합은 없어요. 안전하다는 뜻은 아니에요." if out_dups else NO_ALERT),
        "ask_professional": ask,
        "citations": cites.items,
    }
