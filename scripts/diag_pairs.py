"""병용 금기(dur_api_pairs)에 약이 어떻게 올라 있는지 본다(DB 읽기만).
사용: PYTHONPATH=. .venv/bin/python scripts/diag_pairs.py 자이티가 [다른약이름]
이름 하나: 그 약이 들어 있는 병용 금기 쌍의 수와 상대 약 몇 개를 보여 준다.
이름 둘: 두 약 사이의 쌍이 있는지 보여 준다(같은 성분의 다른 품목도 함께 본다)."""
import asyncio, os, sys
from pathlib import Path
import asyncpg
from dotenv import dotenv_values


async def main(names):
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k, env.get(k, d))
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    seqs = {}
    for n in names:
        rows = await con.fetch("SELECT item_seq::text AS s, item_name FROM medicines WHERE item_name LIKE $1 AND cancel_name='정상' ORDER BY item_name LIMIT 5", f"%{n}%")
        seqs[n] = [r["s"] for r in rows]
        print(f"== '{n}' → 정상 품목 {len(rows)}건:", [r["item_name"] for r in rows])
    print("== dur_api_pairs 전체 행 수:", await con.fetchval("SELECT count(*) FROM dur_api_pairs"))
    for n, ss in seqs.items():
        if not ss:
            continue
        cnt = await con.fetchval("SELECT count(*) FROM dur_api_pairs WHERE item_seq_a = ANY($1::text[]) OR item_seq_b = ANY($1::text[])", ss)
        print(f"== '{n}'이(가) 들어 있는 병용 금기 쌍: {cnt}건")
        rows = await con.fetch(
            "SELECT DISTINCT p.ingr_code_a, p.ingr_code_b, left(coalesce(p.prohbt_content,''),60) AS c FROM dur_api_pairs p "
            "WHERE p.item_seq_a = ANY($1::text[]) OR p.item_seq_b = ANY($1::text[]) LIMIT 8", ss)
        for r in rows:
            print("   ", r["ingr_code_a"], "↔", r["ingr_code_b"], "|", r["c"])
    if len(names) >= 2 and all(seqs.values()):
        a, b = seqs[names[0]], seqs[names[1]]
        rows = await con.fetch("SELECT item_seq_a, item_seq_b, left(coalesce(prohbt_content,''),80) AS c FROM dur_api_pairs "
                               "WHERE (item_seq_a = ANY($1::text[]) AND item_seq_b = ANY($2::text[])) OR (item_seq_a = ANY($2::text[]) AND item_seq_b = ANY($1::text[])) LIMIT 10", a, b)
        print(f"== 두 약 사이의 병용 금기: {len(rows)}건")
        for r in rows:
            print("   ", r["item_seq_a"], r["item_seq_b"], r["c"])
    await con.close()


asyncio.run(main(sys.argv[1:] or ["자이티가"]))
