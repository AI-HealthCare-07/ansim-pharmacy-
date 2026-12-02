"""12/2 신규 승인 OpenAPI 3종 시험 호출(읽기 전용). DB·파일을 바꾸지 않고, 키는 출력하지 않는다.

대상: 15098095 의약품 성분별 1일 최대투여량 정보(기능명 확인됨), 15056780 DUR성분정보, 15057382 의약품 재평가 정보.
DUR성분정보와 재평가 정보는 기능 이름을 확인하지 못해서, 공공데이터포털이 공개한 openapi.json(키 필요 없음)에서
주소와 기능 이름을 읽어 첫 기능으로 1건만 호출한다. 호출이 안 되면 어떤 주소로 불렀는지 출력한다.
승인 직후 1~2시간은 키 오류(SERVICE KEY IS NOT REGISTERED 등)가 날 수 있다.

사용: PYTHONPATH=. .venv/bin/python scripts/try_new_apis.py
"""
import asyncio
import os
import sys
from pathlib import Path

import httpx
from dotenv import dotenv_values

MAXDOSE = "https://apis.data.go.kr/1471000/DayMaxDosgQyByIngdService/getDayMaxDosgQyByIngdInq"
SPECS = {"DUR성분정보(15056780)": "https://www.data.go.kr/catalog/15056780/openapi.json",
         "의약품 재평가(15057382)": "https://www.data.go.kr/catalog/15057382/openapi.json"}


def show(label, r, key):
    body = r.text.replace(key, "***")
    print(f"[{label}] HTTP {r.status_code}, 길이 {len(body)}")
    print("  " + body[:400].replace("\n", " "))


async def main():
    key = os.getenv("DATA_GO_KR_API_KEY") or dotenv_values(Path(".env")).get("DATA_GO_KR_API_KEY")
    if not key:
        sys.exit("DATA_GO_KR_API_KEY가 없어요")
    params = {"serviceKey": key, "pageNo": 1, "numOfRows": 1, "type": "json"}
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as c:
        r = await c.get(MAXDOSE, params={**params, "DRUG_CPNT_KOR_NM": "아세트아미노펜"})
        show("1일 최대투여량 · 아세트아미노펜", r, key)
        # DUR성분정보: 주소는 확인됨, 기능 이름은 같은 계열(DUR 품목정보)의 규칙에서 짐작한 후보라 호출해 보고 맞는 것만 쓴다.
        base = "https://apis.data.go.kr/1471000/DURIrdntInfoService03/"
        print("\n== DUR성분정보(15056780) 후보 기능 시험")
        for op in ["getUsjntTabooInfoList02", "getSpcifyAgrdeTabooInfoList02", "getPwnmTabooInfoList02",
                   "getCpctyAtentInfoList02", "getMdctnPdAtentInfoList02", "getOdsnAtentInfoList02", "getEfcyDplctInfoList02"]:
            try:
                r = await c.get(base + op, params=params)
                body = r.text.replace(key, "***")
                print(f"  {op}: HTTP {r.status_code} {body[:160]!r}")
            except Exception as e:  # noqa: BLE001
                print(f"  {op}: 호출 실패 {type(e).__name__}")
        print("\n== 의약품 재평가(15057382): 요청 주소를 몰라 오늘은 건너뜀(공공데이터포털 '상세기능'에서 요청 주소 확인 필요)")

asyncio.run(main())
