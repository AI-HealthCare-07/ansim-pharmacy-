"""성분별 1일 최대투여량(15098095)을 data/raw/maxdose/maxdose.jsonl 로 내려받는다(읽기 전용). 키는 출력하지 않는다.
사용: PYTHONPATH=. .venv/bin/python scripts/fetch_maxdose.py
"""
import asyncio, json, os, sys
from pathlib import Path
import httpx
from dotenv import dotenv_values

URL = "https://apis.data.go.kr/1471000/DayMaxDosgQyByIngdService/getDayMaxDosgQyByIngdInq"
OUT = Path("data/raw/maxdose"); ROWS = 100


async def page(c, key, no):
    for t in range(4):
        try:
            r = await c.get(URL, params={"serviceKey": key, "pageNo": no, "numOfRows": ROWS, "type": "json"})
            return r.json()["body"]
        except Exception as e:  # noqa: BLE001
            print(f"  페이지 {no} 재시도 {t + 1}: {type(e).__name__}")
            await asyncio.sleep(2 * (t + 1))
    raise SystemExit(f"페이지 {no} 실패")


async def main():
    key = os.getenv("DATA_GO_KR_API_KEY") or dotenv_values(Path(".env")).get("DATA_GO_KR_API_KEY")
    if not key:
        sys.exit("DATA_GO_KR_API_KEY가 없어요")
    OUT.mkdir(parents=True, exist_ok=True)
    async with httpx.AsyncClient(timeout=30) as c:
        total = (await page(c, key, 1))["totalCount"]
        pages = -(-total // ROWS)
        print(f"전체 {total:,}건 / {pages}쪽")
        with open(OUT / "maxdose.jsonl", "w", encoding="utf-8") as out:
            for no in range(1, pages + 1):
                for it in (await page(c, key, no)).get("items") or []:
                    out.write(json.dumps(it.get("item", it), ensure_ascii=False) + "\n")
                await asyncio.sleep(0.2)
    print("끝:", OUT / "maxdose.jsonl")

asyncio.run(main())
