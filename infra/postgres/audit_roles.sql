-- B8 접속기록: 운영자 전용 DB 계정 (2026-12-08)
-- 목적: 운영자가 DB(개인정보처리시스템)에 접속·조회한 기록을 계정별로 남긴다.
-- 적용: docker exec -i postgres psql -U postgres -d ai_health < infra/postgres/audit_roles.sql
-- 주의: 비밀번호는 아래 CHANGE_ME를 적용 직전에 바꾸고, 실제 값을 파일·Git에 남기지 않는다.
-- 원칙: 운영자는 개인별 계정을 쓰고, 슈퍼유저(postgres)로 직접 조회하지 않는다.

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'ops_reader') THEN
    CREATE ROLE ops_reader LOGIN PASSWORD 'CHANGE_ME';
  END IF;
END $$;

-- 읽기 전용 (pg_read_all_data: PostgreSQL 14+, 이미지는 pg16)
GRANT pg_read_all_data TO ops_reader;

-- 이 계정의 모든 SQL을 서버 로그에 남긴다.
-- log_statement는 슈퍼유저만 바꿀 수 있어서, ops_reader가 스스로 끌 수 없다.
ALTER ROLE ops_reader SET log_statement = 'all';

-- 운영자가 늘면 ops_<이름> 계정을 같은 방식으로 추가한다.
--   CREATE ROLE ops_<이름> LOGIN PASSWORD '...';
--   GRANT pg_read_all_data TO ops_<이름>;
--   ALTER ROLE ops_<이름> SET log_statement = 'all';
