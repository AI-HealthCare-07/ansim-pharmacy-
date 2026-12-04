"""허가 상세 본문(사용상의 주의사항)을 문단 단위로 나눠 drug_warnings에 적재한다. 기본은 점검만(쓰기 없음).

사용:  set -a; source .env; set +a
       PYTHONPATH=. .venv/bin/python scripts/build_drug_warnings.py            # 점검만(DB 쓰기 없음)
       PYTHONPATH=. .venv/bin/python scripts/build_drug_warnings.py --apply    # 적재
원칙: 문장을 지어내지 않는다(원문 문단 그대로). 항목 제목이 규칙에 안 맞으면 건너뛰고 건수만 센다.
다시 돌려도 안전하다: 정상 약의 MFDS_PERMIT 행을 지우고 다시 넣는다(트랜잭션 묶음 단위).
"""
import argparse, asyncio, collections, os
from pathlib import Path
import asyncpg
from dotenv import dotenv_values

from app.services.warning_split import split_nb

BATCH = 300
COLS = ["item_seq", "source_code", "article_seq", "sentence_seq", "article_title", "warning_type",
        "life_flags", "is_emergency", "sentence", "matched_terms"]


async def main(apply):
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k) or env.get(k) or d
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    try:
        seqs = [r["item_seq"] for r in await con.fetch(
            """SELECT m.item_seq FROM medicines m JOIN medicine_permit_detail d USING (item_seq)
               WHERE m.cancel_name = '정상' AND coalesce(d.nb_doc_data,'') <> '' ORDER BY m.item_seq""")]
        print(f"대상(정상 약, 주의사항 본문 있음): {len(seqs):,}건")
        types, items_with, rows, bad, skipped = collections.Counter(), 0, 0, 0, 0
        for i in range(0, len(seqs), BATCH):
            chunk = seqs[i:i + BATCH]
            recs = []
            for r in await con.fetch("SELECT item_seq, nb_doc_data FROM medicine_permit_detail WHERE item_seq = ANY($1::text[])", chunk):
                try:
                    ws, sk = split_nb(r["nb_doc_data"])
                except ValueError:
                    bad += 1
                    continue
                skipped += sk
                if ws:
                    items_with += 1
                for w in ws:
                    types[w.warning_type] += 1
                    recs.append((r["item_seq"], "MFDS_PERMIT", w.article_seq, w.sentence_seq, w.article_title,
                                 w.warning_type, w.life_flags, w.is_emergency, w.sentence, []))
            rows += len(recs)
            if apply:
                async with con.transaction():
                    await con.execute("DELETE FROM drug_warnings WHERE item_seq = ANY($1::text[]) AND source_code = 'MFDS_PERMIT'", chunk)
                    await con.copy_records_to_table("drug_warnings", records=recs, columns=COLS)
            if (i // BATCH) % 20 == 19:
                print(f"  {min(i + BATCH, len(seqs)):,}/{len(seqs):,}건 처리 중…", flush=True)
        print(f"경고가 나온 약 {items_with:,}건 / 행 {rows:,}개 / XML 오류 {bad}건 / 규칙에 안 맞아 건너뛴 항목 {skipped:,}개")
        print("유형별:", dict(types))
        print("적재 완료" if apply else "점검만 했어요. 적재하려면 --apply")
    finally:
        await con.close()

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--apply", action="store_true")
    asyncio.run(main(ap.parse_args().apply))
