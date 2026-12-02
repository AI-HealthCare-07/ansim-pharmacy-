"""성분명(예: 디멘히드리네이트)을 가진 약들이 어떤 자료를 갖고 있는지 본다(DB 읽기만).
사용: PYTHONPATH=. .venv/bin/python scripts/diag_ingredient.py 디멘히드리네이트
보여 주는 것: 품목별 상태 · 성분 코드 · 허가 상세 본문 유무 · 주의 문장 수 · DUR 항목 수 · e약은요 유무."""
import asyncio, os, sys
from pathlib import Path
import asyncpg
from dotenv import dotenv_values


async def main(word):
    env = dotenv_values(Path(".env"))
    g = lambda k, d=None: os.getenv(k, env.get(k, d))
    con = await asyncpg.connect(host=g("POSTGRES_HOST", "localhost"), port=int(g("POSTGRES_PORT", "5432")),
                                database=g("POSTGRES_DB"), user=g("POSTGRES_USER"), password=g("POSTGRES_PASSWORD"))
    rows = await con.fetch(
        "SELECT m.item_seq::text AS seq, m.item_name, m.cancel_name, m.item_ingr_name, m.entp_name, (coalesce(m.efcy_qesitm,'')<>'') AS easy "
        "FROM medicines m WHERE m.item_name LIKE $1 OR m.item_ingr_name ILIKE $1 ORDER BY (m.cancel_name='정상') DESC, m.item_name LIMIT 30",
        f"%{word}%")
    print(f"== '{word}' 포함 품목 {len(rows)}건 ==")
    for r in rows:
        seq = r["seq"]
        codes = await con.fetch("SELECT DISTINCT main_ingredient_code FROM v_item_ingredients WHERE item_seq = $1::item_seq_t", seq)
        det = await con.fetchrow("SELECT (coalesce(ee_doc_data,'')<>'') AS ee, (coalesce(ud_doc_data,'')<>'') AS ud, (coalesce(nb_doc_data,'')<>'') AS nb "
                                 "FROM medicine_permit_detail WHERE item_seq = $1", seq)
        warn = await con.fetchval("SELECT count(*) FROM drug_warnings WHERE item_seq = $1::item_seq_t", seq)
        try:
            dur = await con.fetchval("SELECT count(*) FROM fn_dur_items_for_medicine($1::text)", seq)
        except Exception as e:  # noqa: BLE001
            dur = f"오류:{type(e).__name__}"
        print(f"[{seq}] {r['item_name']} | 상태:{r['cancel_name']} | 제조:{r['entp_name']} | 성분:{r['item_ingr_name']} | "
              f"성분코드:{[c['main_ingredient_code'] for c in codes] or '없음'} | 허가상세:{'있음(효능%s 용법%s 주의%s)' % tuple(int(det[k]) for k in ('ee','ud','nb')) if det else '없음'} | "
              f"주의문장:{warn} | DUR:{dur} | e약은요:{'있음' if r['easy'] else '없음'}")
    await con.close()


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "디멘히드리네이트"))
