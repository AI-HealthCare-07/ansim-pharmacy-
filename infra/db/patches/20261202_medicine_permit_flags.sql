-- 허가 상세에서 가져오는 구분 정보(2026-12-02): 희귀의약품 여부, ATC 코드(항암제는 L01), 신약 구분
CREATE TABLE IF NOT EXISTS medicine_permit_flags (
  item_seq           TEXT PRIMARY KEY,
  rare_drug_yn       TEXT,          -- 'Y' / 'N' / NULL(허가 자료에 없음)
  atc_code           TEXT,          -- 예: L01XX (L01 = 항악성종양제)
  newdrug_class_name TEXT,
  loaded_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_permit_flags_rare ON medicine_permit_flags (rare_drug_yn) WHERE rare_drug_yn = 'Y';
CREATE INDEX IF NOT EXISTS idx_permit_flags_atc  ON medicine_permit_flags (atc_code text_pattern_ops);
COMMENT ON TABLE medicine_permit_flags IS '식약처 의약품 제품 허가정보 상세의 RARE_DRUG_YN·ATC_CODE·NEWDRUG_CLASS_NAME (병용 승인 기준이 따로 있을 수 있는 약을 알리는 데 쓴다)';
