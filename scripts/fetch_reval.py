"""의약품 재평가(15057382)를 data/raw/reval/reval.jsonl 로 내려받는다(읽기 전용, DB 변경 없음). 키는 출력하지 않는다.
이미 받은 페이지는 건너뛴다(이어받기). 사용: PYTHONPATH=. .venv/bin/python scripts/fetch_reval.py
"""
import asyncio, json, os, sys
from pathlib import Path
import httpx
from dotenv import dotenv_values

URL = "https://apis.data.go.kr/1471000/MdcinRevalService03/getMdcinRevalList03"
OUT = Path("data/raw/reval"); ROWS = 100


async def page(c, key, no):
    for t in range(4):
        try:
            r = await c.get(URL, params={"serviceKey": key, "pageNo": no, "numOfRows": ROWS, "type": "json"})
            j = r.json()
            return j["body"]
        except Exception as e:  # noqa: BLE001
            print(f"  페이지 {no} 재시도 {t + 1}: {type(e).__name__}")
            await asyncio.sleep(2 * (t + 1))
    raise SystemExit(f"페이지 {no} 실패")


async def main():
    key = os.getenv("DATA_GO_KR_API_KEY") or dotenv_values(Path(".env")).get("DATA_GO_KR_API_KEY")
    if not key:
        sys.exit("DATA_GO_KR_API_KEY가 없어요")
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / "reval.jsonl"
    done = sum(1 for _ in open(f, encoding="utf-8")) if f.exists() else 0
    async with httpx.AsyncClient(timeout=30) as c:
        total = (await page(c, key, 1))["totalCount"]
        pages = -(-total // ROWS)
        start = done // ROWS + 1
        print(f"전체 {total:,}건 / {pages}쪽, 이미 {done:,}건 → {start}쪽부터")
        if done % ROWS:  # 마지막 줄이 중간에서 끊겼을 수 있어 그 쪽부터 다시 받는다
            lines = open(f, encoding="utf-8").read().splitlines()[: (start - 1) * ROWS]
            f.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        with open(f, "a", encoding="utf-8") as out:
            for no in range(start, pages + 1):
                b = await page(c, key, no)
                for it in b.get("items") or []:
                    out.write(json.dumps(it["item"], ensure_ascii=False) + "\n")
                if no % 50 == 0 or no == pages:
                    print(f"  {no}/{pages}쪽")
                await asyncio.sleep(0.2)
    print("끝:", f)

asyncio.run(main())
