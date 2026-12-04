"""약 이름이 왜 자동 선택되지 않는지 본다(DB 읽기만). 사용: PYTHONPATH=. .venv/bin/python scripts/diag_match.py "디멘히드리네이트정 50mg"
보여 주는 것: ① 이름 검색(fn_search_medicines) 상위 점수 ② 이름·성분 글자 포함 검색 ③ 철자 변형(히드→하이드 등) 검색."""
import asyncio, os, sys
from pathlib import Path
import asyncpg
from dotenv import dotenv_values

VARIANTS = [("히드", "하이드"), ("하이드", "히드"), ("메", "메"), ("트", "트")]


async def main(name):
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k, env.get(k, d))
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    print("== ① 이름 검색 상위 5 ==")
    for r in await con.fetch("SELECT m.item_seq::text, m.item_name, m.item_ingr_name, s.score::float FROM fn_search_medicines($1, 10) s "
                             "JOIN medicines m ON m.item_seq = s.item_seq ORDER BY s.score DESC LIMIT 5", name):
        print(f"{r['score']:.3f}  {r['item_name']}  ({r['item_ingr_name']})  [{r['item_seq']}]")
    base = "".join(ch for ch in name.split()[0] if not ch.isdigit()).rstrip("정캡슐")
    print(f"== ② '{base[:4]}' 로 시작/포함하는 이름·성분 ==")
    for r in await con.fetch("SELECT item_seq::text, item_name, item_ingr_name, cancel_name FROM medicines "
                             "WHERE item_name LIKE $1 OR item_ingr_name LIKE $1 ORDER BY (cancel_name='정상') DESC LIMIT 15", f"%{base[:4]}%"):
        print(f"{r['item_name']}  성분:{r['item_ingr_name']}  상태:{r['cancel_name']}  [{r['item_seq']}]")
    print("== ③ 철자 변형 ==")
    for a, b in VARIANTS[:2]:
        if a in base:
            alt = base.replace(a, b)
            rows = await con.fetch("SELECT item_name, item_ingr_name, cancel_name FROM medicines WHERE item_name LIKE $1 OR item_ingr_name LIKE $1 LIMIT 10", f"%{alt}%")
            print(f"{alt}: {len(rows)}건")
            for r in rows:
                print("  ", r["item_name"], "성분:", r["item_ingr_name"], "상태:", r["cancel_name"])
    await con.close()


asyncio.run(main(" ".join(sys.argv[1:]) or "디멘히드리네이트정 50mg"))
