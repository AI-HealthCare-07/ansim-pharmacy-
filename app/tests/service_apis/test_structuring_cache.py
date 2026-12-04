"""같은(가린) 글이면 AI를 다시 부르지 않는지 확인한다. 실제 AI는 부르지 않고 가짜 클라이언트를 쓴다."""
import asyncio
from types import SimpleNamespace

from app.services import structuring


class _FakeMessages:
    def __init__(self):
        self.calls = 0

    async def create(self, **kw):
        self.calls += 1
        block = SimpleNamespace(type="tool_use", id="t1", input={"doc_kind": "PRESCRIPTION", "drugs": [{"name": "타이레놀정"}]})
        return SimpleNamespace(content=[block], usage=SimpleNamespace(input_tokens=10, output_tokens=5))


def test_같은_글은_AI를_한_번만_부른다(monkeypatch):
    fake = SimpleNamespace(messages=_FakeMessages())
    monkeypatch.setattr(structuring, "_client", lambda: fake)
    structuring._CACHE.clear()
    lines = ["타이레놀정 500mg 1일 3회"]
    d1, u1 = asyncio.run(structuring.structure_ocr(lines))
    d2, u2 = asyncio.run(structuring.structure_ocr(lines))
    assert fake.messages.calls == 1
    assert u1["attempts"] == 1 and u2.get("cached") is True
    assert d1 == d2 and d1 is not d2
    asyncio.run(structuring.structure_ocr(["다른 글 아세트아미노펜"]))
    assert fake.messages.calls == 2
