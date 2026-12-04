-- drug_reevaluation.item_seq 연결. 후보가 정확히 1개일 때만 넣는다(여럿이면 비워 둔다). 값 추정 없음.
-- 사용: docker exec -i postgres psql -U $POSTGRES_USER -d ai_health < scripts/link_reval.sql
BEGIN;
-- 1) 업체번호 + 허가일자 + 품목명(같은 글자)
WITH c AS (
  SELECT r.row_hash, min(m.item_seq) AS item_seq, count(*) AS n
    FROM drug_reevaluation r
    JOIN medicines m ON m.entp_no = r.entp_no AND m.item_permit_date = r.item_permit_date AND m.item_name = r.item_name
   WHERE r.item_seq IS NULL GROUP BY r.row_hash)
UPDATE drug_reevaluation r SET item_seq = c.item_seq, link_method = 'ENTP_DATE_NAME' FROM c WHERE c.row_hash = r.row_hash AND c.n = 1;
-- 2) 업체번호 + 허가일자 + 정규화한 품목명
WITH c AS (
  SELECT r.row_hash, min(m.item_seq) AS item_seq, count(*) AS n
    FROM drug_reevaluation r
    JOIN medicines m ON m.entp_no = r.entp_no AND m.item_permit_date = r.item_permit_date
                    AND fn_norm_drug_name(m.item_name) = fn_norm_drug_name(r.item_name)
   WHERE r.item_seq IS NULL GROUP BY r.row_hash)
UPDATE drug_reevaluation r SET item_seq = c.item_seq, link_method = 'ENTP_DATE_NORMNAME' FROM c WHERE c.row_hash = r.row_hash AND c.n = 1;
COMMIT;
SELECT link_method, count(*) FROM drug_reevaluation GROUP BY 1 ORDER BY 2 DESC;
SELECT count(*) AS 전체, count(item_seq) AS 연결됨, round(100.0*count(item_seq)/count(*),1) AS 연결률 FROM drug_reevaluation;
