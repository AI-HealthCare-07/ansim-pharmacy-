"""RAG 점수 기준(MIN_SCORE) 맞추기: 시연 약 3종의 허가 문서 문장에 대해 '관련 질문'과 '무관 질문'의 1등 점수를 비교한다.

- 읽기 전용(DB 조회만). 서버가 꺼져 있어도 된다. 임베딩 모델은 서버와 같은 것을 쓴다.
- 관련 질문의 1등 점수는 높고 무관 질문은 낮아야 한다. 두 묶음 사이에 기준을 둔다.
사용: PYTHONPATH=. .venv/bin/python scripts/calibrate_rag.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tortoise import Tortoise, connections  # noqa: E402

from app.apis.v1.chat_routers import _item_dict  # noqa: E402
from app.core.db.databases import TORTOISE_ORM  # noqa: E402
from app.services import retrieval  # noqa: E402

DRUGS = ["쎄레브렉스캡슐200%", "리리카캡슐75%", "알레그라정180%"]
RELATED = [  # 허가 문서에 근거가 있을 만한 질문(버튼 문구가 아니라 직접 입력 형태)
    "이 약 먹고 운전해도 되나요",
    "위장이 안 좋은데 먹어도 되나요",
    "신장이 안 좋은 사람은 먹으면 안 되나요",
    "아스피린 알레르기가 있으면 어떻게 하나요",
    "어지러울 때는 어떻게 하나요",
    "몸이 붓는 부작용이 있나요",
    "혈압이 높은데 괜찮나요",
    "간이 안 좋으면 용량을 줄여야 하나요",
    "당뇨가 있으면 주의할 점이 있나요",
    "심장이 안 좋으면 먹어도 되나요",
    "얼마나 오래 먹어도 되나요",
    "식사 전에 먹어야 하나요",
    "고령자가 먹을 때 주의할 점이 있나요",
    "다른 진통제랑 같이 먹으면 어때요",
]
UNRELATED = [  # 약 문서에 없는 질문
    "오늘 날씨 어때요",
    "내일 점심 뭐 먹을까요",
    "서울에서 제일 높은 건물이 뭐예요",
    "주식 투자는 어떻게 하나요",
    "비행기 표 예약하는 방법",
    "파이썬 문법 알려 주세요",
    "이 약 가격이 얼마예요",
    "약국은 몇 시에 닫나요",
    "이 약은 어느 회사에서 만들었나요",
    "이 약 보험 적용되나요",
]


async def main() -> None:
    await Tortoise.init(config=TORTOISE_ORM)
    conn = connections.get("default")
    items = []
    for like in DRUGS:
        r = await conn.execute_query_dict("SELECT item_seq::text AS s, item_name FROM medicines WHERE item_name LIKE $1 LIMIT 1", [like])
        if r:
            items.append(await _item_dict(conn, r[0]["s"], r[0]["item_name"], None))
    passages = retrieval.build_passages(items)
    print(f"약 {len(items)}개 · 문장 {len(passages)}개 · 현재 기준 {retrieval.MIN_SCORE}\n")

    def top(q):
        ranked = retrieval.rank(q, passages, min_score=0.0, k=1)
        return ranked[0] if ranked else {"score": 0.0, "text": "", "item_name": ""}

    rel = [(q, top(q)) for q in RELATED]
    unr = [(q, top(q)) for q in UNRELATED]
    for title, rows in (("관련 질문(답해야 함)", rel), ("무관 질문(확인할 수 없어요여야 함)", unr)):
        print(f"== {title}")
        for q, t in sorted(rows, key=lambda x: -x[1]["score"]):
            print(f"  {t['score']:.3f}  {q}  ->  {t['item_name'][:6]} {t['text'][:34]}")
        print()
    lo_rel = min(t["score"] for _, t in rel)
    hi_unr = max(t["score"] for _, t in unr)
    print(f"관련 질문 1등 점수 최저 {lo_rel:.3f} / 무관 질문 1등 점수 최고 {hi_unr:.3f}")
    if lo_rel > hi_unr:
        print(f"두 묶음이 겹치지 않아요 -> 기준은 {(lo_rel + hi_unr) / 2:.3f} 안팎이 알맞아요")
    else:
        print("두 묶음이 겹쳐요 -> 점수만으로는 가를 수 없어요. 기준을 올리면 관련 질문을 놓치고 내리면 무관 질문에 답해요")
        ok_rel = sum(t["score"] >= retrieval.MIN_SCORE for _, t in rel)
        ok_unr = sum(t["score"] < retrieval.MIN_SCORE for _, t in unr)
        print(f"현재 기준 {retrieval.MIN_SCORE}: 관련 {ok_rel}/{len(rel)} 답함, 무관 {ok_unr}/{len(unr)} 거절")
    await Tortoise.close_connections()


asyncio.run(main())
