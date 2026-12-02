"""합성 처방전에 쓰인 약마다 식약처 병용 금기로 올라 있는 상대 약을 찾는다(DB 읽기만). 시연에서 "다른 약 추가"로 병용 주의를 보여 줄 약을 고를 때 쓴다.
사용: PYTHONPATH=. .venv/bin/python scripts/find_partner_drugs.py
"""
import asyncio
import json
import os
import re
from pathlib import Path

import asyncpg
from dotenv import dotenv_values


def brand(name: str) -> str:
    return re.split(r"[0-9]", name, maxsplit=1)[0].strip()


async def main() -> None:
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k, env.get(k, d))
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    meta = json.loads(Path("data/synthetic/kr_medical_3200_complete_metadata.json").read_text(encoding="utf-8"))
    brands = sorted({brand(d["name"]) for m in meta for d in m["drugs"] if brand(d["name"])})
    for b in brands:
        rows = await con.fetch("SELECT item_seq::text, item_name FROM medicines WHERE item_name LIKE $1 AND cancel_name = '정상' LIMIT 1", f"{b}%")
        if not rows:
            print(f"- {b}: 공식 품목을 찾지 못함")
            continue
        seq, nm = rows[0]
        ps = await con.fetch(
            "SELECT m.item_name, p.prohbt_content FROM dur_api_pairs p JOIN medicines m ON m.item_seq = "
            "(CASE WHEN p.item_seq_a::text = $1 THEN p.item_seq_b ELSE p.item_seq_a END) "
            "WHERE (p.item_seq_a::text = $1 OR p.item_seq_b::text = $1) AND m.cancel_name = '정상' LIMIT 3", seq)
        print(f"- {b} → {nm} [{seq}]: " + (" / ".join(f"{r['item_name']} ({(r['prohbt_content'] or '')[:30]})" for r in ps) or "병용 금기 상대 없음"))
    await con.close()


asyncio.run(main())
