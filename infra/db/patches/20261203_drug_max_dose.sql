-- 성분별 1일 최대투여량(공공데이터 15098095) 원문 보관. 단위는 '정' 등 제형 단위(mg 아님), 0은 값 없음일 수 있다.
CREATE TABLE IF NOT EXISTS drug_max_dose (
    row_hash      text PRIMARY KEY,
    cpnt_cd       text,
    cpnt_kor_nm   text,
    cpnt_eng_nm   text,
    foml_cd       text,
    foml_nm       text,
    route         text,
    max_qy_unit   text,
    max_qy        numeric,
    loaded_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_drug_max_dose_cpnt ON drug_max_dose (cpnt_kor_nm);
