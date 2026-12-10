"""질병관리청 국가건강정보포털 건강정보 API(KDCA-HEALTH-HealthInfo) 수집. 읽기 전용 호출, 키는 출력하지 않는다.

호출: https://api.kdca.go.kr/api/provide/healthInfo?TOKEN=<키>&cntntsSn=<콘텐츠 번호>  -> XML(HTTP 201)
같은 TOKEN 으로 신청한 모든 콘텐츠를 부르고, 콘텐츠는 cntntsSn 으로 고른다(목록 호출은 없다).
번호 목록: data/raw/kdca_health/sn_list.txt (한 줄에 번호 하나, 포털 신청내역에서 추출·중복 제거한 672건)

  PYTHONPATH=. .venv/bin/python scripts/fetch_kdca_healthinfo.py                       # 계획만 보기(호출 없음)
  PYTHONPATH=. .venv/bin/python scripts/fetch_kdca_healthinfo.py --download --limit 5  # 새로 5건만 시험
  PYTHONPATH=. .venv/bin/python scripts/fetch_kdca_healthinfo.py --download            # 전체(이어받기 가능)

키: .env 의 KDCA_HEALTHINFO_KEY. 채팅·git 에 올리지 않는다.
저장: data/raw/kdca_health/<cntntsSn>.xml (응답 그대로), 실행 끝에 _empty.txt(본문 없음), _failed.txt(못 받음).
data/ 는 git 에서 제외돼 있다. 이 스크립트는 DB 를 건드리지 않는다(적재는 별도 스크립트).
"""
import argparse
import asyncio
import re
import ssl
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import certifi
import httpx
from dotenv import dotenv_values

# 인증키가 주소에 실리므로 반드시 https 로만 호출한다(http 로는 절대 보내지 않는다).
BASES = [
    "https://api.kdca.go.kr/api/provide/healthInfo",
]
OUT = Path("data/raw/kdca_health")
PAUSE = 0.2  # 초당 30건 제한보다 훨씬 낮게(초당 약 5건)
RETRY_WAIT = 1.0  # 재시도 간격(초). 시도마다 배로 늘어난다.
STOP_CODES = {"20", "22", "30", "31", "32"}  # 접근거부·한도초과·키·만료·IP 문제는 계속해도 소용없다


def make_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context(cafile=certifi.where())
    ctx.options |= 0x4  # OP_LEGACY_SERVER_CONNECT: 이 서버는 구형 TLS 재협상을 쓴다
    return ctx


def read_sns(path: Path) -> list[str]:
    """번호 목록을 읽는다. 숫자만 남기고 중복은 처음 것만 둔다."""
    seen: dict[str, None] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.isdigit():
            seen.setdefault(s, None)
    return list(seen)


_CTRL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _clean(text: str) -> str:
    """XML 에 쓸 수 없는 제어문자·BOM 을 걷어 낸다."""
    return _CTRL.sub("", text).lstrip("\ufeff").strip()


def parse_error(text: str):
    """XML 로 읽히지 않으면 이유 문구를, 읽히면 None 을 돌려준다."""
    try:
        ET.fromstring(_clean(text))
        return None
    except ET.ParseError as e:
        return str(e)


def snip(text: str, key: str = "", n: int = 160) -> str:
    """응답 앞부분을 한 줄로(인증키는 가린다)."""
    t = re.sub(r"\s+", " ", text)[:n]
    return t.replace(key, "****") if key else t


def parse(text: str):
    """(결과코드, 메시지, 본문이 있는 cntntsCl 개수). 코드를 못 찾으면 (None, None, 0)."""
    t = _clean(text)
    try:
        root = ET.fromstring(t)
    except ET.ParseError:
        # XML 이 조금 깨져 있어도 결과코드와 본문 개수는 글자로 찾아 본다.
        c = re.search(r"<CODE>\s*([^<\s]+)\s*</CODE>", t)
        m = re.search(r"<MESSAGE>\s*(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?\s*</MESSAGE>", t, re.S)
        n = len(re.findall(r"<CNTNTS_CL_CN>\s*<!\[CDATA\[\s*\S", t))
        return (c.group(1) if c else None), (m.group(1).strip() if m else None), n
    code = (root.findtext(".//CODE") or "").strip() or None
    msg = (root.findtext(".//MESSAGE") or "").strip() or None
    n = sum(1 for cl in root.iter("cntntsCl") if (cl.findtext("CNTNTS_CL_CN") or "").strip())
    return code, msg, n


async def call(c: httpx.AsyncClient, key: str, sn: str):
    """(본문, None) 또는 (None, 실패 이유). 예외 문구에서 인증키는 가린다."""
    last = None
    for base in BASES:
        for attempt in range(3):
            try:
                r = await c.get(base, params={"TOKEN": key, "cntntsSn": sn})
                if r.status_code in (200, 201):
                    return r.text, None
                last = f"HTTP {r.status_code}"
            except Exception as e:
                cause = type(e.__cause__).__name__ if e.__cause__ else ""
                last = f"{type(e).__name__} {cause} {str(e)}".strip()[:200].replace(key, "****")
            await asyncio.sleep(RETRY_WAIT * (attempt + 1))
    return None, last


async def download(c, key, sns, out: Path, limit: int = 0, pause: float = PAUSE, max_fail_run: int = 5) -> dict:
    """아직 없는 번호만 받는다. limit 는 '새로 받는' 건수 상한(0=전부). 연속 실패가 많으면 멈춘다."""
    st = {"new": 0, "skipped": 0, "failed": 0, "stopped": False}
    run = 0  # 연속 실패 횟수
    for sn in sns:
        f = out / f"{sn}.xml"
        if f.exists():
            st["skipped"] += 1
            continue
        if limit and st["new"] >= limit:
            break
        text, err = await call(c, key, sn)
        code = msg = None
        if text is not None:
            code, msg, _ = parse(text)
        if code == "S001":
            f.write_text(text, encoding="utf-8")
            st["new"] += 1
            run = 0
            if st["new"] % 25 == 0:
                print(f"  진행: 새로 받음 {st['new']}건 (마지막 번호 {sn})")
        else:
            st["failed"] += 1
            run += 1
            if text is None:
                print(f"  {sn}: 호출 실패({err})")
            elif code is None:
                print(f"  {sn}: 응답을 읽지 못함 | 이유={parse_error(text)} | 크기={len(text)} | 앞부분: {snip(text, key)}")
            else:
                print(f"  {sn}: 결과코드={code} 메시지={msg}")
            if code in STOP_CODES:
                print("중단합니다(키·한도·IP 문제). 같은 명령으로 이어받기 됩니다.")
                st["stopped"] = True
                break
            if run >= max_fail_run:
                print(f"연속 {max_fail_run}건 실패해 중단합니다. 위 메시지를 확인한 뒤 같은 명령으로 이어받기 됩니다.")
                st["stopped"] = True
                break
        await asyncio.sleep(pause)
    return st


def scan(out: Path, sns) -> tuple[int, list[str], list[str]]:
    """저장된 파일을 훑어 (받은 수, 본문 없는 번호, 아직 없는 번호)를 돌려주고 _empty/_failed 에 적는다."""
    saved, empty, missing = 0, [], []
    for sn in sns:
        f = out / f"{sn}.xml"
        if not f.exists():
            missing.append(sn)
            continue
        saved += 1
        if parse(f.read_text(encoding="utf-8"))[2] == 0:
            empty.append(sn)
    (out / "_empty.txt").write_text("\n".join(empty) + ("\n" if empty else ""), encoding="utf-8")
    (out / "_failed.txt").write_text("\n".join(missing) + ("\n" if missing else ""), encoding="utf-8")
    return saved, empty, missing


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true", help="상세를 내려받는다(없으면 계획만 보여 준다)")
    ap.add_argument("--limit", type=int, default=0, help="새로 받을 최대 건수(0=전부)")
    ap.add_argument("--sn-list", default=str(OUT / "sn_list.txt"), help="콘텐츠 번호 목록 파일")
    a = ap.parse_args()

    sn_path = Path(a.sn_list)
    if not sn_path.exists():
        sys.exit(f"{sn_path} 가 없습니다. 포털 신청내역에서 번호 목록을 먼저 만드세요.")
    sns = read_sns(sn_path)
    if not sns:
        sys.exit(f"{sn_path} 에서 번호를 찾지 못했습니다.")
    OUT.mkdir(parents=True, exist_ok=True)
    have = sum((OUT / f"{s}.xml").exists() for s in sns)
    print(f"콘텐츠 번호 {len(sns)}건, 이미 받음 {have}건, 남음 {len(sns) - have}건")
    if not a.download:
        print("계획만 보았습니다. 내려받으려면 --download (시험은 --limit 5)")
        return

    key = dotenv_values(".env").get("KDCA_HEALTHINFO_KEY", "").strip()
    if not key:
        sys.exit(".env 에 KDCA_HEALTHINFO_KEY 가 없습니다(출력하지 않음).")
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, verify=make_ssl_context()) as c:
        st = await download(c, key, sns, OUT, a.limit)
    saved, empty, missing = scan(OUT, sns)
    print(
        f"완료: 새로 받음 {st['new']}, 이미 있음 {st['skipped']}, 실패 {st['failed']} | "
        f"전체 {len(sns)}건 중 저장 {saved}, 본문 없음 {len(empty)}, 아직 없음 {len(missing)}"
    )
    if empty:
        print(f"본문이 없는 번호는 {OUT}/_empty.txt, 못 받은 번호는 {OUT}/_failed.txt 에 적었습니다.")
    if st["stopped"]:
        sys.exit(3)


if __name__ == "__main__":
    asyncio.run(main())
