-- 읽기 전용. 코드 없는 정상 약(EDI 있음)의 허가연도 쏠림(2019)이 무엇인지 본다. 추정 없이 분포만 출력.
\echo '1) 연도별: 코드 없음(S4 EDI 있음) vs 코드 있음'
WITH x AS (
  SELECT left(m.item_permit_date,4) y,
         bool_or(e.main_ingredient_code IS NOT NULL) has_code
    FROM medicines m JOIN medicine_edi_codes e USING (item_seq)
   WHERE m.cancel_name='정상'
   GROUP BY m.item_seq, 1)
SELECT y, count(*) FILTER (WHERE NOT has_code) 코드없음, count(*) FILTER (WHERE has_code) 코드있음
  FROM x WHERE y BETWEEN '2015' AND '2026' GROUP BY y ORDER BY y;
\echo '2) 2019년 허가 + 코드 없음: 월별'
SELECT substring(m.item_permit_date,5,2) mm, count(DISTINCT m.item_seq)
  FROM medicines m JOIN medicine_edi_codes e USING (item_seq)
 WHERE m.cancel_name='정상' AND left(m.item_permit_date,4)='2019'
   AND NOT EXISTS (SELECT 1 FROM medicine_edi_codes z WHERE z.item_seq=m.item_seq AND z.main_ingredient_code IS NOT NULL)
 GROUP BY 1 ORDER BY 1;
\echo '3) 2019년 허가 + 코드 없음: 업체 상위 15 / 전문일반'
SELECT m.entp_name, m.etc_otc_name, count(DISTINCT m.item_seq)
  FROM medicines m JOIN medicine_edi_codes e USING (item_seq)
 WHERE m.cancel_name='정상' AND left(m.item_permit_date,4)='2019'
   AND NOT EXISTS (SELECT 1 FROM medicine_edi_codes z WHERE z.item_seq=m.item_seq AND z.main_ingredient_code IS NOT NULL)
 GROUP BY 1,2 ORDER BY 3 DESC LIMIT 15;
\echo '4) 같은 조건: EDI 코드 앞 1글자 분포'
SELECT left(e.edi_code,1) c, count(*) FROM medicine_edi_codes e JOIN medicines m USING (item_seq)
 WHERE m.cancel_name='정상' AND left(m.item_permit_date,4)='2019' AND e.main_ingredient_code IS NULL GROUP BY 1 ORDER BY 2 DESC;
