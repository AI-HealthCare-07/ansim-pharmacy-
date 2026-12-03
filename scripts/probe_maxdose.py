"""1일 최대투여량(15098095) 시험 호출(읽기 전용). 키는 출력하지 않는다.
사용: PYTHONPATH=. .venv/bin/python scripts/probe_maxdose.py
"""
import asyncio, os, sys, json
from pathlib import Path
import httpx
from dotenv import dotenv_values

URL = "https://apis.data.go.kr/1471000/DayMaxDosgQyByIngdService/getDayMaxDosgQyByIngdInq"


async def main():
    key = os.getenv("DATA_GO_KR_API_KEY") or dotenv_values(Path(".env")).get("DATA_GO_KR_API_KEY")
    if not key:
        sys.exit("DATA_GO_KR_API_KEY가 없어요")
    async with httpx.AsyncClient(timeout=30) as c:
        for q in [{}, {"DRUG_CPNT_KOR_NM": "아세트아미노펜"}, {"DRUG_CPNT_KOR_NM": "세레콕시브"}]:
            r = await c.get(URL, params={"serviceKey": key, "pageNo": 1, "numOfRows": 2, "type": "json", **q})
            body = r.text.replace(key, "***")
            try:
                j = r.json()["body"]
                print(f"\n{q or '전체'}: HTTP {r.status_code}, 총 {j.get('totalCount')}건")
                print(json.dumps(j.get("items"), ensure_ascii=False, indent=1)[:1500])
            except Exception:  # noqa: BLE001
                print(f"\n{q or '전체'}: HTTP {r.status_code} {body[:300]}")

asyncio.run(main())
