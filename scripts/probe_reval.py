"""의약품 재평가(15057382) 시험 호출(읽기 전용). 공개 명세에서 기능 주소를 읽어 1건만 호출한다. 키는 출력하지 않는다.

사용: PYTHONPATH=. .venv/bin/python scripts/probe_reval.py
"""
import asyncio
import os
import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values

SPEC = "https://www.data.go.kr/catalog/15057382/openapi.json"
BASE = "https://apis.data.go.kr/1471000/MdcinRevalService03"


async def main():
    key = os.getenv("DATA_GO_KR_API_KEY") or dotenv_values(Path(".env")).get("DATA_GO_KR_API_KEY")
    if not key:
        sys.exit("DATA_GO_KR_API_KEY가 없어요")
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as c:
        paths = []
        try:
            spec = (await c.get(SPEC)).json()
            paths = list(spec.get("paths", {}))
            print("명세의 기능 주소:", paths, "/ 서버:", [s.get("url") for s in spec.get("servers", [])])
        except Exception as e:  # noqa: BLE001
            print("명세 읽기 실패:", type(e).__name__, e)
        if not paths:  # 명세가 비어 있으면 식약처 이름 규칙의 후보를 차례로 시험한다
            paths = ["/" + n for n in ["getMdcinRevalList03", "getMdcinRevalInfoList03", "getMdcinRevalInq03", "getMdcinRevalInqList03",
                                       "getMdcinRevalList", "getMdcinRevalInfo03", "getRevalInfoList03", "getMdcinRevalInqInfo03"]]
        for p in paths:
            url = p if p.startswith("http") else BASE + p
            r = await c.get(url, params={"serviceKey": key, "pageNo": 1, "numOfRows": 2, "type": "json"})
            body = r.text.replace(key, "***")
            print(f"\n[{p}] HTTP {r.status_code}, 길이 {len(body)}\n{body[:1200] if r.status_code == 200 else body[:120]}")
            if r.status_code == 200 and "totalCount" in body:
                break

asyncio.run(main())
