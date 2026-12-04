-- 처방전 약 이름이 공식 품목명과 "정확히" 같은지 확인한다(읽기 전용). 이름은 아래 VALUES 에 바꿔 넣는다.
WITH q(printed) AS (VALUES ('울트라셋정'), ('에페리손정50mg'), ('무코스타정100mg'))
SELECT q.printed, fn_norm_drug_name(q.printed) AS norm_printed,
       count(m.item_seq) AS n_exact,
       min(m.item_name) AS one_name
  FROM q LEFT JOIN medicines m
    ON fn_norm_drug_name(m.item_name) = fn_norm_drug_name(q.printed)
   AND EXISTS (SELECT 1 FROM v_active_medicines a WHERE a.item_seq = m.item_seq)
 GROUP BY q.printed;
