-- DUR 공공 API 8유형 원본 적재용 테이블 (기존 dur_rules 는 건드리지 않음)
-- 품목 단위(7유형) + 병용금기 쌍(품목×품목). 중복은 row_hash 로 제거, 재적재 시 last_seen 갱신(과거 판 보존).
BEGIN;
CREATE TABLE IF NOT EXISTS dur_api_loads (
  batch_id      BIGSERIAL PRIMARY KEY,
  loaded_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
  source_dir    TEXT,
  note          TEXT
);
CREATE TABLE IF NOT EXISTS dur_api_items (
  row_hash          TEXT PRIMARY KEY,           -- md5(원본 한 줄 JSON)
  dur_type          TEXT NOT NULL,              -- 노인주의/임부금기/용량주의/투여기간주의/특정연령대금기/효능군중복/분할주의
  item_seq          TEXT NOT NULL,              -- 품목기준코드
  item_name         TEXT,
  ingr_code         TEXT,                       -- DUR D코드 (분할주의는 없음)
  ingr_name         TEXT,
  main_ingr         TEXT,                       -- 식약처 M코드 포함 원문
  mix_type          TEXT,
  prohbt_content    TEXT,
  remark            TEXT,
  effect_name       TEXT,                       -- 효능군중복
  notification_date TEXT,                       -- 원문 그대로(형식 불균일)
  change_date       TEXT,
  class_code        TEXT,
  etc_otc_name      TEXT,
  entp_name         TEXT,
  first_batch       BIGINT REFERENCES dur_api_loads(batch_id),
  last_batch        BIGINT REFERENCES dur_api_loads(batch_id)
);
CREATE INDEX IF NOT EXISTS idx_dur_api_items_seq  ON dur_api_items(item_seq);
CREATE INDEX IF NOT EXISTS idx_dur_api_items_type ON dur_api_items(dur_type);
CREATE INDEX IF NOT EXISTS idx_dur_api_items_ingr ON dur_api_items(ingr_code);
CREATE TABLE IF NOT EXISTS dur_api_pairs (
  row_hash          TEXT PRIMARY KEY,
  dur_seq           TEXT,
  item_seq_a        TEXT NOT NULL,
  ingr_code_a       TEXT,
  main_ingr_a       TEXT,
  item_seq_b        TEXT,
  ingr_code_b       TEXT,
  main_ingr_b       TEXT,
  prohbt_content    TEXT,
  remark            TEXT,
  notification_date TEXT,
  change_date_a     TEXT,
  change_date_b     TEXT,
  first_batch       BIGINT REFERENCES dur_api_loads(batch_id),
  last_batch        BIGINT REFERENCES dur_api_loads(batch_id)
);
CREATE INDEX IF NOT EXISTS idx_dur_api_pairs_a ON dur_api_pairs(item_seq_a);
CREATE INDEX IF NOT EXISTS idx_dur_api_pairs_b ON dur_api_pairs(item_seq_b);
CREATE INDEX IF NOT EXISTS idx_dur_api_pairs_ia ON dur_api_pairs(ingr_code_a, ingr_code_b);
COMMIT;
-- 되돌리기: DROP TABLE dur_api_pairs, dur_api_items, dur_api_loads;
