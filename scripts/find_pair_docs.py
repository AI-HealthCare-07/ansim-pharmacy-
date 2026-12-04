"""병용 금기(DUR)가 나오는 합성 처방전 후보를 찾는다(DB 읽기만).
합성 메타데이터의 약 이름으로 공식 품목을 찾고, 식약처 병용 금기 쌍이 있는 처방전 번호를 보여 준다.
사용: PYTHONPATH=. .venv/bin/python scripts/find_pair_docs.py [최대 출력 수=12]
"""
import asyncio
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import asyncpg
from dotenv import dotenv_values

META = Path("data/synthetic/kr_medical_3200_complete_metadata.json")


def brand(name: str) -> str:
    return re.split(r"[0-9]", name, maxsplit=1)[0].strip()


async def main(limit: int) -> None:
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k, env.get(k, d))
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    meta = json.loads(META.read_text(encoding="utf-8"))
    brands = sorted({brand(d["name"]) for m in meta for d in m["drugs"] if brand(d["name"])})
    seqs: dict[str, list[str]] = {}
    for b in brands:
        rows = await con.fetch("SELECT item_seq::text FROM medicines WHERE item_name LIKE $1 AND cancel_name = '정상' LIMIT 3", f"{b}%")
        if rows:
            seqs[b] = [r[0] for r in rows]
    allseq = sorted({s for v in seqs.values() for s in v})
    pairs = await con.fetch("SELECT * FROM fn_dur_pairs_for_items($1::text[])", allseq)
    seq2b = {s: b for b, v in seqs.items() for s in v}
    bp: dict[frozenset, str] = {}
    for r in pairs:
        a, b = seq2b.get(r["item_seq_a"]), seq2b.get(r["item_seq_b"])
        if a and b and a != b:
            bp[frozenset((a, b))] = (r["prohbt_content"] or "")[:60]
    print(f"약 이름 {len(brands)}개 중 {len(seqs)}개 연결, 병용 금기 쌍 {len(bp)}개")
    found = defaultdict(list)
    for m in meta:
        bs = {brand(d["name"]) for d in m["drugs"]}
        for pair, txt in bp.items():
            if pair <= bs:
                found[m["patient_id"]].append((sorted(pair), txt))
    print(f"병용 금기가 나오는 처방전 {len(found)}장")
    for pid, v in sorted(found.items())[:limit]:
        print(f"- {pid}: " + " / ".join(f"{'+'.join(p)} ({t})" for p, t in v[:2]))
    await con.close()


asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 12))
