-- 읽기 전용 점검. 공개 약 몇 건으로 함수 출력 모양과 값을 본다(실제 환자 문서 아님).
\echo '1) 예: 타이레놀정500밀리그람 계열 (이름은 예시 고르기용, 판정 근거 아님)'
SELECT item_seq, item_name FROM v_active_medicines WHERE item_name LIKE '타이레놀정500%' LIMIT 3;
\echo '2) 허가 M코드만 있고 심평원 코드 없는 정상 약 2건'
SELECT m.item_seq, m.item_name FROM medicines m
 WHERE m.cancel_name='정상'
   AND NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.item_seq=m.item_seq AND e.main_ingredient_code IS NOT NULL)
   AND EXISTS (SELECT 1 FROM medicine_permit_ingredients x WHERE x.item_seq=m.item_seq)
 ORDER BY m.item_seq LIMIT 2;
\echo '3) 심평원 코드도 허가 M코드도 없는 정상 약 2건(표준코드 근거는 DB에 없어 여기서는 판단 안 함)'
SELECT m.item_seq, m.item_name FROM medicines m
 WHERE m.cancel_name='정상'
   AND NOT EXISTS (SELECT 1 FROM medicine_edi_codes e WHERE e.item_seq=m.item_seq AND e.main_ingredient_code IS NOT NULL)
   AND NOT EXISTS (SELECT 1 FROM medicine_permit_ingredients x WHERE x.item_seq=m.item_seq)
 ORDER BY m.item_seq LIMIT 2;
