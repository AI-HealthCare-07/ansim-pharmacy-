"""챗봇 답을 쉬운 말로 옮긴다(기획서 SAF-004: 공식 자료를 근거로 AI가 쉬운 말로 옮긴다).

지키는 규칙(코드로 검사한다. 하나라도 어기면 AI 문장을 버리고 규칙 안내만 쓴다):
  - 입력은 식약처 원문 문장뿐이다. 원문에 없는 내용·숫자·약 이름을 쓰지 않는다.
  - 진단·처방·양/시간 변경·"마셔도 된다/괜찮다" 같은 허락 표현을 쓰지 않는다.
  - 약마다 한 줄, 짧게. 원문은 근거로 그대로 함께 보여 준다.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re

log = logging.getLogger("uvicorn.error")

MODEL = os.getenv("ANTHROPIC_EASY_MODEL", os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001"))
TIMEOUT_S = 8.0
MAX_LINE = 60
FORBID_RE = re.compile(r"괜찮|문제\s*없|마셔도\s*(됩|돼|되)|드셔도\s*(됩|돼|되)|안전합니다|끊으세요|줄이세요|늘리세요|진단|처방을\s*바꾸")
SYSTEM = """당신은 약 안내문을 아주 쉬운 말로 옮기는 도우미입니다. 받는 사람은 고령자일 수 있습니다.
규칙:
1. 아래 [원문]에 있는 내용만 씁니다. 원문에 없는 효능·수치·약 이름·조언을 만들지 않습니다.
2. 약마다 딱 한 줄. 형식: "· 약이름: 쉬운 한 문장". 약이름은 괄호 앞 짧은 이름만 씁니다(예: 클라리틴정).
3. 한 줄은 45자 안팎으로 아주 짧게. 증상은 가장 중요한 것 2개만 고르고, 나열하지 않습니다.
4. 어려운 말 대신 일상어를 씁니다(예: 구역질→속이 울렁거림, 맥박 불규칙→심장이 불규칙하게 뜀). 문장은 "~하면 약사에게 물어보세요."로 끝냅니다.
5. 약을 끊기, 양·시간 바꾸기, 진단, "괜찮다/마셔도 된다" 같은 허락이나 판단은 쓰지 않습니다.
6. 설명·머리말 없이 줄만 출력합니다."""


def _digits(s: str) -> set[str]:
    return set(re.findall(r"\d+", s))


def validate(out: str, names: list[str], sources: str) -> list[str] | None:
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if not lines or len(lines) > len(names):
        return None
    allowed = _digits(sources) | _digits(" ".join(names))
    for l in lines:
        if len(l) > MAX_LINE + 20 or FORBID_RE.search(l) or not _digits(l) <= allowed:
            return None
        if not l.startswith("·"):
            return None
    return lines


async def simplify(question: str, drugs: list[dict]) -> list[str] | None:
    """drugs: [{"name": 약이름, "sentences": [원문 문장…]}]. 실패하면 None(규칙 안내만 쓴다)."""
    drugs = [d for d in drugs if d["sentences"]]
    if not drugs:
        return None
    if not os.getenv("ANTHROPIC_API_KEY"):
        log.warning("쉬운 말: ANTHROPIC_API_KEY 없음")
        return None
    src = "\n".join(f"[{d['name']}] " + " ".join(d["sentences"]) for d in drugs)
    try:
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        resp = await asyncio.wait_for(client.messages.create(
            model=MODEL, max_tokens=500, system=SYSTEM,
            messages=[{"role": "user", "content": f"질문: {question}\n\n[원문]\n{src}"}]), TIMEOUT_S)
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    except Exception as e:  # noqa: BLE001
        log.warning("쉬운 말: 호출 실패 %s: %s", type(e).__name__, e)
        return None
    res = validate(text, [d["name"] for d in drugs], src)
    if res is None:
        log.warning("쉬운 말: 검사에서 버림 → %r", text[:300])
    return res


# ───────── 안내서 '쉬운 약 설명'(기획서 SAF-004): 약마다 쓰임·먹는 법·주의 3줄 ─────────
GUIDE_SYSTEM = """당신은 약 안내문을 아주 쉬운 말로 옮기는 도우미입니다. 받는 사람은 고령자일 수 있습니다.
약마다 [효능] [먹는 법] [주의] 원문이 주어집니다. 약마다 아래 3개 항목을 씁니다.
- use: 어떤 증상에 쓰는 약인지 한 문장(40자 안팎).
- how: 원문에 적힌 먹는 법·횟수를 쉽게 한 문장. 원문에 없으면 "처방전과 약사 안내를 따르세요."
- caution: 가장 중요한 주의 1~2개만 고르고 "~하면 약사에게 물어보세요."로 끝냅니다(50자 안팎).
규칙:
1. 원문에 있는 내용만 씁니다. 원문에 없는 효능·수치·약 이름·조언을 만들지 않습니다. 숫자는 원문 그대로입니다.
2. 어려운 말은 일상어로 바꿉니다(예: 구역질→속이 울렁거림, 투여→먹기).
3. 약을 끊기, 양·시간 바꾸기, 진단, "괜찮다/마셔도 된다" 같은 허락이나 판단은 쓰지 않습니다.
4. 출력은 JSON 배열만. 설명·머리말·코드블록 표시 없이: [{"n":1,"use":"...","how":"...","caution":"..."}]"""
GUIDE_MAX = {"use": 60, "how": 80, "caution": 90}
GUIDE_TIMEOUT_S = 14.0
NO_HOW = "처방전과 약사 안내를 따르세요."
NO_CAUTION = "허가 문서에서 찾은 주의 문구가 없어요. 몸이 이상하면 약사에게 물어보세요."


def validate_guide(text: str, drugs: list[dict]) -> dict[int, dict]:
    """약마다 검사해서 통과한 약만 돌려준다(통과 못 한 약은 쉬운 설명 없이 원문만)."""
    import json
    t = text.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    try:
        arr = json.loads(t)
    except ValueError:
        return {}
    if not isinstance(arr, list):
        return {}
    by_n = {d["n"]: d for d in drugs}
    res: dict[int, dict] = {}
    for o in arr:
        if not isinstance(o, dict) or o.get("n") not in by_n or o["n"] in res:
            continue
        d = by_n[o["n"]]
        src = " ".join([d.get("efficacy", ""), d.get("usage", ""), d.get("caution", ""), d.get("name", "")])
        allowed = _digits(src)
        row, ok = {}, True
        for k, mx in GUIDE_MAX.items():
            v = o.get(k)
            if k == "how" and not d.get("usage"):
                v = NO_HOW
            if k == "caution" and not d.get("caution"):
                v = NO_CAUTION
            if not isinstance(v, str) or not v.strip() or len(v.strip()) > mx or FORBID_RE.search(v) or not _digits(v) <= allowed:
                ok = False
                break
            row[k] = v.strip()
        if ok:
            res[o["n"]] = row
    return res


async def simplify_guide(drugs: list[dict]) -> dict[int, dict] | None:
    """drugs: [{"n","name","efficacy","usage","caution"}(원문 글자)]. 실패하면 None."""
    drugs = [d for d in drugs if d.get("efficacy") or d.get("usage") or d.get("caution")]
    if not drugs:
        return None
    if not os.getenv("ANTHROPIC_API_KEY"):
        log.warning("쉬운 약 설명: ANTHROPIC_API_KEY 없음")
        return None
    src = "\n\n".join(f"({d['n']}) {d['name']}\n[효능] {d.get('efficacy') or '없음'}\n[먹는 법] {d.get('usage') or '없음'}\n[주의] {d.get('caution') or '없음'}"
                      for d in drugs)
    try:
        import anthropic
        client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        resp = await asyncio.wait_for(client.messages.create(
            model=MODEL, max_tokens=1500, system=GUIDE_SYSTEM,
            messages=[{"role": "user", "content": src}]), GUIDE_TIMEOUT_S)
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    except Exception as e:  # noqa: BLE001
        log.warning("쉬운 약 설명: 호출 실패 %s: %s", type(e).__name__, e)
        return None
    res = validate_guide(text, drugs)
    if len(res) < len(drugs):
        log.warning("쉬운 약 설명: %d/%d개만 통과 → %r", len(res), len(drugs), text[:300])
    return res or None
