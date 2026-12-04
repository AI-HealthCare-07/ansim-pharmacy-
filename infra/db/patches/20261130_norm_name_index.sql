-- 정확 이름 일치 조회(SQL_NAME_EXACT)용 색인. fn_norm_drug_name 은 IMMUTABLE 이라 식 색인이 가능하다.
-- 되돌리기: DROP INDEX IF EXISTS idx_medicines_norm_name_btree;
CREATE INDEX IF NOT EXISTS idx_medicines_norm_name_btree ON medicines (fn_norm_drug_name(item_name));
