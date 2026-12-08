"""DUR 문구에 '여성에게 사용할 수 없음'(남성 회원은 '남성에게 …')이 있는 약이 서류에 있으면 따로 알린다.
'임부 또는 임신할 가능성이 있는 여성에게는 투여하지 않는다'처럼 임신과 관련된 문구는 성별 금기가 아니므로 뺀다."""
import re

_RULE = {
    "F": re.compile(r"여성(?:에게|은|환자)?\s*(?:는\s*)?(?:사용|투여|처방)\s*(?:할\s*수\s*없(?:음|다|습니다)?|하지\s*(?:말|않)\S*|금지)"),
    "M": re.compile(r"남성(?:에게|은|환자)?\s*(?:는\s*)?(?:사용|투여|처방)\s*(?:할\s*수\s*없(?:음|다|습니다)?|하지\s*(?:말|않)\S*|금지)"),
}
_PREGNANCY = re.compile(r"임부|임신|가임|수유|태아")
_EXC = re.compile(r"\(([^()]*제외[^()]*)\)")


def _key(sex) -> str | None:
    s = str(sex or "").upper()
    return "F" if s in ("F", "FEMALE") else "M" if s in ("M", "MALE") else None


def sex_alerts(items: list[dict], sex) -> list[dict]:
    k = _key(sex)
    if k is None:
        return []
    out = []
    for it in items:
        for d in it.get("dur_items") or []:
            text = d.get("text") or ""
            m = _RULE[k].search(text)
            if not m or _PREGNANCY.search(text[max(0, m.start() - 25):m.start()]):
                continue  # 임신 관련 문구는 성별 금기가 아니다
            e = _EXC.search(text)
            out.append({"item_name": it["item_name"], "statement": m.group(0), "exception": e.group(1) if e else None, "sex": k})
            break
    return out
