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
MAX_LINE = 90
FORBID_RE = re.compile(r"괜찮|문제\s*없|마셔도\s*(됩|돼|되)|드셔도\s*(됩|돼|되)|안전합니다|끊으세요|줄이세요|늘리세요|진단|처방을\s*바꾸")
SYSTEM = """당신은 약 안내문을 아주 쉬운 말로 옮기는 도우미입니다. 받는 사람은 고령자일 수 있습니다.
규칙:
1. 아래 [원문]에 있는 내용만 씁니다. 원문에 없는 효능·수치·약 이름·조언을 만들지 않습니다.
2. 약마다 한 줄만 씁니다. 형식: "· 약이름: 쉬운 한 문장" (90자 이내, 전문용어 대신 일상어).
3. 약을 끊기, 양·시간 바꾸기, 진단, "괜찮다/마셔도 된다" 같은 허락이나 판단은 쓰지 않습니다.
4. 원문이 '피하라/주의하라'면 그대로 '조심하세요/피하세요'로 옮깁니다. 확실하지 않으면 "약사에게 물어보세요"로 끝냅니다.
5. 설명·머리말 없이 줄만 출력합니다."""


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
            model=MODEL, max_tokens=500, temperature=0, system=SYSTEM,
            messages=[{"role": "user", "content": f"질문: {question}\n\n[원문]\n{src}"}]), TIMEOUT_S)
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
    except Exception as e:  # noqa: BLE001
        log.warning("쉬운 말: 호출 실패 %s: %s", type(e).__name__, e)
        return None
    res = validate(text, [d["name"] for d in drugs], src)
    if res is None:
        log.warning("쉬운 말: 검사에서 버림 → %r", text[:300])
    return res
