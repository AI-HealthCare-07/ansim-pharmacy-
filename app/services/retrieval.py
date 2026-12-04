"""질문과 뜻이 가까운 약 원문 문장 찾기(12/4 시연판 RAG). 문장 생성 없음, 원문 문장만 돌려준다.

- 대상: 올려 주신 약의 식약처 허가 문서(주의·이상반응·용법). DB에는 벡터를 저장하지 않고 질문할 때 잠깐 계산한다.
- 모델: intfloat/multilingual-e5-small (384차원). 질문은 'query: ', 문장은 'passage: ' 접두어.
- 점수가 기준(MIN_SCORE)에 못 미치면 '확인할 수 없어요'로 둔다(지어내지 않음). 기준은 시연 질문으로 맞춘다.
"""
from __future__ import annotations

import hashlib
import logging
import re

MODEL_NAME = "intfloat/multilingual-e5-small"
MIN_SCORE = 0.85  # 12/3 시연 약 3종으로 측정: 관련 질문 1등 0.84~0.89, 무관 0.79~0.87(가격·보험은 규칙으로 먼저 거절). scripts/calibrate_rag.py
MARGIN = 0.04     # 1등 점수에서 이 안에 드는 문장만 보여 준다
TOP_K = 3
MAX_PASSAGE_LEN = 500
TABLE_NOTE = "표로 된 내용은 여기에 옮기지 않았어요. 허가 원문이나 약사에게 확인해 주세요."  # guide_builder와 같은 안내 문구(검색 대상이 아니다)
MARKUP_RE = re.compile(r"</?[a-zA-Z][^>]*>|style\s*=")

log = logging.getLogger("uvicorn.error")
_model = None
_cache: dict[str, list] = {}


def _load():
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(MODEL_NAME)
    return _model


def encode(texts: list[str], prefix: str):
    return _load().encode([prefix + t for t in texts], normalize_embeddings=True)


def build_passages(items: list[dict]) -> list[dict]:
    """items: chat_routers._load_items 결과. 주의 문장과 용법 문단 중 쓸 수 있는 것만."""
    out, seen = [], set()
    for it in items:
        texts = [("USAGE", p) for p in it.get("ud") or []] + [(w["warning_type"], w["sentence"]) for w in it.get("warnings") or []]
        for kind, t in texts:
            t = (t or "").strip()
            if not t or len(t) > MAX_PASSAGE_LEN or MARKUP_RE.search(t) or t == TABLE_NOTE or (it["item_name"], t) in seen:
                continue
            seen.add((it["item_name"], t))
            out.append({"item_name": it["item_name"], "kind": kind, "text": t})
    return out


def rank(query: str, passages: list[dict], embed=encode, k: int = TOP_K, min_score: float = MIN_SCORE) -> list[dict]:
    if not passages:
        return []
    key = hashlib.sha1("\n".join(p["item_name"] + p["text"] for p in passages).encode()).hexdigest()
    if key not in _cache:
        _cache[key] = embed([p["text"] for p in passages], "passage: ")
        if len(_cache) > 20:
            _cache.pop(next(iter(_cache)))
    q = embed([query], "query: ")[0]
    scores = _cache[key] @ q
    order = sorted(range(len(passages)), key=lambda i: -float(scores[i]))
    log.info("RAG '%s' 상위 점수: %s", query[:30], [(passages[i]['item_name'][:6], passages[i]['text'][:18], round(float(scores[i]), 3)) for i in order[:3]])
    top = float(scores[order[0]])
    floor = max(min_score, top - MARGIN)
    return [dict(passages[i], score=round(float(scores[i]), 4)) for i in order[:k] if float(scores[i]) >= floor]
