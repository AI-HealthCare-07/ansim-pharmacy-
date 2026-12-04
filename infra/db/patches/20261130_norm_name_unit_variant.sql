-- 공식 품목명에 '밀리그람'(그램의 철자 변형)이 있다(예: 노바스크정5밀리그람). mg 로 통일한다.
-- 정규화 함수가 바뀌므로 이 함수를 쓰는 색인을 다시 만든다.
-- 되돌리기: 아래 함수 본문에서 replace(..., '밀리그람', 'mg') 한 겹을 빼고 같은 REINDEX 를 실행한다.
CREATE OR REPLACE FUNCTION fn_norm_drug_name(p text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
  SELECT lower(
           replace(replace(replace(replace(replace(
             regexp_replace(regexp_replace(coalesce(p, ''), '\([^)]*\)', '', 'g'), '\s+', '', 'g'),
           '밀리그램', 'mg'), '밀리그람', 'mg'), '마이크로그램', 'mcg'), '밀리리터', 'ml'), '그램', 'g'))
$$;
REINDEX INDEX idx_medicines_norm_name_trgm;
REINDEX INDEX idx_medicines_norm_name_btree;
