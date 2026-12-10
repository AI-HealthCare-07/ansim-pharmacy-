"""질병청 건강정보 문단(kb_chunks)의 임베딩 채우기.

- 대상: embedding 이 비어 있는 문단만. 중간에 멈춰도 다시 실행하면 이어서 한다.
- 모델: intfloat/multilingual-e5-small (384차원), 문장 접두어 'passage: ', 정규화(cosine).
- 기본은 대상 건수만 세고 끝낸다(DB 변경 없음). --apply 를 붙이면 채운다.
- DB 접속은 .env 의 POSTGRES_HOST/PORT/DB/USER/PASSWORD (적재 스크립트와 같음).

  python scripts/embed_kdca_kb.py                      # 건수 점검
  python scripts/embed_kdca_kb.py --apply --limit 64   # 시험(64개만)
  python scripts/embed_kdca_kb.py --apply              # 전부
"""
import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

MODEL_NAME = "intfloat/multilingual-e5-small"
PREFIX = "passage: "


def vec_text(v) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


async def main_async(a):
    import asyncpg
    from dotenv import dotenv_values
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k) or env.get(k) or d
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    try:
        total, todo = await con.fetchrow(
            "SELECT count(*), count(*) FILTER (WHERE embedding IS NULL) FROM kb_chunks")
        print(f"kb_chunks 전체 {total:,}개 | 임베딩 비어 있음 {todo:,}개")
        if not a.apply:
            print("점검만 했습니다. 채우려면 --apply (시험은 --limit 64).")
            return
        if todo == 0:
            print("할 일이 없습니다.")
            return
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(MODEL_NAME)
        want = min(todo, a.limit) if a.limit else todo
        done, t0 = 0, time.time()
        while done < want:
            n = min(a.batch, want - done)
            rows = await con.fetch(
                "SELECT chunk_id, content FROM kb_chunks WHERE embedding IS NULL ORDER BY chunk_id LIMIT $1", n)
            if not rows:
                break
            vecs = model.encode([PREFIX + r["content"] for r in rows], normalize_embeddings=True,
                                batch_size=32, show_progress_bar=False)
            await con.executemany(
                "UPDATE kb_chunks SET embedding = $2::vector, embedding_model = $3 WHERE chunk_id = $1",
                [(r["chunk_id"], vec_text(v), MODEL_NAME) for r, v in zip(rows, vecs)])
            done += len(rows)
            el = time.time() - t0
            eta = el / done * (want - done)
            print(f"\r{done:,}/{want:,} ({done * 100 // want}%) 남은 시간 약 {int(eta // 60)}분 {int(eta % 60)}초", end="", flush=True)
        left = await con.fetchval("SELECT count(*) FROM kb_chunks WHERE embedding IS NULL")
        print(f"\n완료: {done:,}개 채움 | 아직 비어 있음 {left:,}개 | {int(time.time() - t0)}초")
    finally:
        await con.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="DB 에 채움(없으면 건수 점검만)")
    ap.add_argument("--limit", type=int, help="이번에 채울 최대 개수(시험용)")
    ap.add_argument("--batch", type=int, default=128, help="한 번에 DB 에서 읽는 개수")
    a = ap.parse_args()
    if a.limit is not None and a.limit < 1:
        sys.exit("--limit 은 1 이상이어야 합니다.")
    asyncio.run(main_async(a))


if __name__ == "__main__":
    main()
