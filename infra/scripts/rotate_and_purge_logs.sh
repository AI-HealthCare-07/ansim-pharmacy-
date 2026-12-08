#!/usr/bin/env bash
# B8 로그 회전·백업·삭제. 호스트 cron 에서 하루 한 번 실행한다.
#   예) 15 3 * * *  BACKUP_DIR=/srv/ansim-logs /path/to/rotate_and_purge_logs.sh >> /var/log/ansim-logrotate.log 2>&1
# 보관 기간: DB 운영자 접속기록 730일(2년), nginx 접근 로그 90일(3개월)
set -euo pipefail

PG_RETAIN_DAYS="${PG_RETAIN_DAYS:-730}"
NGINX_RETAIN_DAYS="${NGINX_RETAIN_DAYS:-90}"
PG_CONTAINER="${PG_CONTAINER:-postgres}"
NGINX_CONTAINER="${NGINX_CONTAINER:-nginx}"
PGDATA_DIR="/var/lib/postgresql/data"
STAMP="$(date +%F)"

echo "[$(date -Is)] start"

# 1) nginx: 오늘자 파일로 회전하고 새 파일을 열게 한다.
docker exec "$NGINX_CONTAINER" sh -c '
  cd /var/log/nginx &&
  for f in access error; do
    [ -s "$f.log" ] && mv "$f.log" "$f-$(date +%F-%H%M).log"
  done
  nginx -s reopen
'
# 90일 지난 nginx 로그 삭제
docker exec "$NGINX_CONTAINER" find /var/log/nginx -name '*-20*.log' -mtime "+${NGINX_RETAIN_DAYS}" -delete

# 2) Postgres 로그를 서버 밖(BACKUP_DIR)에 복사한다. 컨테이너·볼륨이 사라져도 기록이 남게 하기 위함.
if [ -n "${BACKUP_DIR:-}" ]; then
  mkdir -p "$BACKUP_DIR"
  docker exec "$PG_CONTAINER" tar -C "$PGDATA_DIR" -cf - log | gzip > "$BACKUP_DIR/pglog-$STAMP.tgz"
  chmod 640 "$BACKUP_DIR/pglog-$STAMP.tgz"
  find "$BACKUP_DIR" -name 'pglog-*.tgz' -mtime "+${PG_RETAIN_DAYS}" -delete
else
  echo "WARN: BACKUP_DIR 가 없어 서버 밖 복사를 건너뜀 (출시 전에는 반드시 설정)"
fi

# 3) Postgres 원본 로그 730일 지난 것 삭제
docker exec "$PG_CONTAINER" find "$PGDATA_DIR/log" -name 'postgresql-*.log' -mtime "+${PG_RETAIN_DAYS}" -delete

echo "[$(date -Is)] done"
