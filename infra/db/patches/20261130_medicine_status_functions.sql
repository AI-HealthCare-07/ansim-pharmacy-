-- 서비스 연결용 읽기 전용 함수 3개 (기존 테이블 변경 없음). 되돌리기: 맨 아래 DROP.
-- 2026-11-30 수정: 전문/일반 구분(kind, 출처 표시) · DUR 성분코드(dur_ingr_codes) · DUR 표기(dur_kinds) · M코드(dur_m_codes) · 표준코드 일반명코드(std_generic_codes) 추가. 먼저 20261130_medicine_std_codes.sql 이 적용돼 있어야 한다.
-- 원칙: 공식 코드·공식 자료의 행만 센다. 이름 비교·ATC 추정은 쓰지 않는다. 값 해석(상태 결정)은 app/services/ingredient_status.py 가 한다.
BEGIN;

-- 반환 컬럼이 바뀌므로 먼저 지운다(적용 이력이 있는 DB 대응)
DROP FUNCTION IF EXISTS fn_medicine_status_inputs(TEXT);

-- 1) 품목 하나의 상태 입력값 (ingredient_status.decide 의 입력으로 변환하기 위한 원재료)
CREATE OR REPLACE FUNCTION fn_medicine_status_inputs(p_item_seq TEXT)
RETURNS TABLE (
  item_seq            TEXT,
  item_name           TEXT,
  cancel_name         TEXT,
  hira_codes          TEXT[],   -- 심평원 주성분코드(9자리) 목록. 비어 있으면 코드 없음
  has_hira_code       BOOLEAN,
  permit_m_count      INT,      -- 허가정보 주성분(M코드) 수
  has_permit_text     BOOLEAN,  -- 효능·용법·주의사항 모두 있음
  dur_direct_types    TEXT[],   -- DUR 공공 API 행에 이 품목이 직접 있는 유형(노인주의 등)
  rule_linked_codes   INT,      -- hira_codes 중 dur_rules(병용 규칙 등)에 9자리 정확 일치로 연결된 코드 수
  rule_total_codes    INT,      -- hira_codes 수
  dur_ingr_codes      TEXT[],   -- DUR 공공 API 행의 성분코드(D코드). 비어 있으면 DUR 직접 근거 없음
  kind                TEXT,     -- 전문/일반 구분. spclty_pblc(허가정보) 우선, 없으면 etc_otc_name. 둘 다 없으면 NULL(확인할 수 없음)
  kind_source         TEXT,     -- kind 의 출처 문구
  dur_kinds           TEXT[],   -- DUR 쪽 전문/일반 표기(안전상비·희귀 등 세부 구분 포함). 판정에는 쓰지 않고 표시용
  dur_m_codes         TEXT[],   -- DUR 행 main_ingr 의 [M코드] 목록(식약처 M코드, 정규식 파싱). 분할주의처럼 ingr_code 가 없는 유형의 근거
  dur_types_no_code   TEXT[],   -- DUR 행은 있으나 ingr_code 가 비어 있는 유형(현재 분할주의). '근거 없음'이 아니라 '코드 미제공'
  std_generic_codes   TEXT[]    -- 표준코드 파일(BarCodeData)의 일반명코드(성분명코드). medicine_std_codes 에서 읽음
)
LANGUAGE sql STABLE AS $$
  SELECT m.item_seq, m.item_name, m.cancel_name,
         coalesce(h.codes, ARRAY[]::text[]),
         coalesce(cardinality(h.codes), 0) > 0,
         coalesce(pi.n, 0),
         (coalesce(m.nb_doc_id,'') <> '')
           OR coalesce(pd.ee_doc_data,'') <> '' AND coalesce(pd.ud_doc_data,'') <> '' AND coalesce(pd.nb_doc_data,'') <> '',
         coalesce(dt.types, ARRAY[]::text[]),
         coalesce(rl.n, 0),
         coalesce(cardinality(h.codes), 0),
         coalesce(dc.codes, ARRAY[]::text[]),
         coalesce(nullif(btrim(m.spclty_pblc), ''), nullif(btrim(m.etc_otc_name), '')),
         CASE WHEN nullif(btrim(m.spclty_pblc), '') IS NOT NULL THEN '허가정보 SPCLTY_PBLC(전문/일반구분, 공식 정의 확인)'
              WHEN nullif(btrim(m.etc_otc_name), '') IS NOT NULL THEN '낱알식별정보 ETC_OTC_NAME(정의 문장 미확인)'
              ELSE NULL END,
         coalesce(dk.kinds, ARRAY[]::text[]),
         coalesce(dm.codes, ARRAY[]::text[]),
         coalesce(dn.types, ARRAY[]::text[]),
         coalesce(sg.codes, ARRAY[]::text[])
    FROM medicines m
    LEFT JOIN LATERAL (SELECT array_agg(DISTINCT e.main_ingredient_code) AS codes
                         FROM medicine_edi_codes e
                        WHERE e.item_seq = m.item_seq AND e.main_ingredient_code IS NOT NULL) h ON true
    LEFT JOIN LATERAL (SELECT count(*)::int AS n FROM medicine_permit_ingredients x WHERE x.item_seq = m.item_seq) pi ON true
    LEFT JOIN medicine_permit_detail pd ON pd.item_seq = m.item_seq
    LEFT JOIN LATERAL (SELECT array_agg(DISTINCT a.dur_type ORDER BY a.dur_type) AS types
                         FROM dur_api_items a WHERE a.item_seq = m.item_seq) dt ON true
    LEFT JOIN LATERAL (SELECT array_agg(DISTINCT a.ingr_code ORDER BY a.ingr_code) AS codes
                         FROM dur_api_items a WHERE a.item_seq = m.item_seq AND coalesce(a.ingr_code,'') <> '') dc ON true
    LEFT JOIN LATERAL (SELECT array_agg(DISTINCT btrim(a.etc_otc_name) ORDER BY btrim(a.etc_otc_name)) AS kinds
                         FROM dur_api_items a WHERE a.item_seq = m.item_seq AND coalesce(btrim(a.etc_otc_name),'') <> '') dk ON true
    LEFT JOIN LATERAL (SELECT array_agg(DISTINCT x[1] ORDER BY x[1]) AS codes
                         FROM dur_api_items a, regexp_matches(coalesce(a.main_ingr,''), '\[(M[0-9]+)\]', 'g') AS x
                        WHERE a.item_seq = m.item_seq) dm ON true
    LEFT JOIN LATERAL (SELECT array_agg(DISTINCT a.dur_type ORDER BY a.dur_type) AS types
                         FROM dur_api_items a WHERE a.item_seq = m.item_seq AND coalesce(btrim(a.ingr_code),'') = '') dn ON true
    LEFT JOIN LATERAL (SELECT array_agg(DISTINCT g.generic_code ORDER BY g.generic_code) AS codes
                         FROM medicine_std_codes g WHERE g.item_seq = m.item_seq) sg ON true
    LEFT JOIN LATERAL (SELECT count(DISTINCT c.code)::int AS n
                         FROM unnest(coalesce(h.codes, ARRAY[]::text[])) AS c(code)
                        WHERE EXISTS (SELECT 1 FROM dur_rules r WHERE r.ingr_code_a = c.code OR r.ingr_code_b = c.code)) rl ON true
   WHERE m.item_seq = p_item_seq
$$;

-- 2) 품목 단위 DUR 항목(7유형) + 기준일. 항목이 없어도 '안전하다'는 뜻이 아니다.
CREATE OR REPLACE FUNCTION fn_dur_items_for_medicine(p_item_seq TEXT)
RETURNS TABLE (dur_type TEXT, ingr_code TEXT, ingr_name TEXT, prohbt_content TEXT, remark TEXT,
               effect_name TEXT, notification_date TEXT, change_date TEXT)
LANGUAGE sql STABLE AS $$
  SELECT a.dur_type, a.ingr_code, a.ingr_name, a.prohbt_content, a.remark, a.effect_name,
         a.notification_date, a.change_date
    FROM dur_api_items a
   WHERE a.item_seq = p_item_seq
   ORDER BY a.dur_type, a.ingr_code
$$;

-- 3) 처방된 품목들 사이의 병용금기(품목 쌍 직접 일치). 쌍이 없어도 '안전하다'는 뜻이 아니다.
CREATE OR REPLACE FUNCTION fn_dur_pairs_for_items(p_item_seqs TEXT[])
RETURNS TABLE (item_seq_a TEXT, item_seq_b TEXT, ingr_code_a TEXT, ingr_code_b TEXT,
               prohbt_content TEXT, remark TEXT, notification_date TEXT, change_date_a TEXT, change_date_b TEXT)
LANGUAGE sql STABLE AS $$
  SELECT DISTINCT p.item_seq_a, p.item_seq_b, p.ingr_code_a, p.ingr_code_b,
         p.prohbt_content, p.remark, p.notification_date, p.change_date_a, p.change_date_b
    FROM dur_api_pairs p
   WHERE p.item_seq_a = ANY (p_item_seqs) AND p.item_seq_b = ANY (p_item_seqs)
     AND p.item_seq_a <> p.item_seq_b
$$;

COMMIT;
-- 되돌리기: DROP FUNCTION fn_medicine_status_inputs(TEXT), fn_dur_items_for_medicine(TEXT), fn_dur_pairs_for_items(TEXT[]);
