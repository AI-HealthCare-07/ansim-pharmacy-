-- 표준코드(KPIS BarCodeData)의 일반명코드(성분명코드)를 품목별로 담는 표. 공식 파일의 대응만 담는다(이름 비교 없음).
-- 되돌리기: DROP TABLE medicine_std_codes;
BEGIN;
CREATE TABLE IF NOT EXISTS medicine_std_codes (
  item_seq     item_seq_t NOT NULL,
  generic_code TEXT       NOT NULL,   -- 일반명코드(성분명코드)
  source_file  TEXT       NOT NULL,   -- 예: BarCodeData.txt
  loaded_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (item_seq, generic_code)
);
CREATE INDEX IF NOT EXISTS idx_medicine_std_codes_generic ON medicine_std_codes (generic_code);
COMMIT;
