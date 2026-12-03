"""안내서 '응급 안내' 카드에 올라갈 수 있는 허가 원문 문장을 DB 전체에서 미리 점검한다.

처방전을 바꾸거나 규칙(app/services/guide_builder.py의 EMERG_*)을 고칠 때마다, 그리고 12/11 기능 동결 전에 돌린다.
사용(맥, 프로젝트 폴더에서):  PYTHONPATH=. python3 scripts/check_emergency_cards.py [샘플수]
  - 도커 컨테이너 postgres 의 ai_health DB를 psql 로 읽는다(.env 의 POSTGRES_USER 사용).
  - 규칙 통과 문장 수를 '강한 증상' / '즉시 행동' 으로 나눠 보여 주고, 무작위 샘플을 출력한다.
  - 샘플을 눈으로 보고 '응급이 아닌 문장'이 있으면 EMERG_MONITOR_RE 등에 패턴을 추가하고 tests 에 사례를 넣는다.
"""
import os
import random
import subprocess
import sys

from app.services.guide_builder import EMERG_ACTION_RE, EMERG_STRONG_RE, is_emergency_card_sentence

N = int(sys.argv[1]) if len(sys.argv) > 1 else 25
user = os.environ.get("POSTGRES_USER") or "postgres"
sql = "select distinct sentence from drug_warnings where is_emergency and length(sentence)<=200"
out = subprocess.run(["docker", "exec", "-i", "postgres", "psql", "-U", user, "-d", "ai_health", "-At", "-c", sql],
                     capture_output=True, text=True)
if out.returncode:
    sys.exit("DB 조회 실패: " + out.stderr.strip())
rows = [r.strip() for r in out.stdout.splitlines() if r.strip()]
ok = [r for r in rows if is_emergency_card_sentence(r)]
strong = [r for r in ok if EMERG_STRONG_RE.search(r)]
act = [r for r in ok if not EMERG_STRONG_RE.search(r) and EMERG_ACTION_RE.search(r)]
print(f"응급 표시 문장 {len(rows)}건 중 카드 통과 {len(ok)}건 (강한 증상 {len(strong)} / 즉시 행동 {len(act)})\n")
for title, lst in (("[즉시 행동 — 오탐 가능성이 더 커서 먼저 보세요]", act), ("[강한 증상]", strong)):
    print(title)
    for r in random.sample(lst, min(N, len(lst))):
        print(" -", r[:120])
    print()
