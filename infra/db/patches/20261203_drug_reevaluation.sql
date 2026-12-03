-- 의약품 재평가 정보(공공데이터 15057382) 원문 보관. 품목기준코드가 없어 연결은 품목명·허가일자로 따로 한다.
CREATE TABLE IF NOT EXISTS drug_reevaluation (
    row_hash        text PRIMARY KEY,
    entp_name       text,
    entp_no         text,
    bizrno          text,
    item_name       text,
    item_no         text,
    class_no_nm     text,
    item_permit_date text,
    submit_doc_nm   text,
    reevalt_year    text,
    result_date     text,
    loaded_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_drug_reeval_name ON drug_reevaluation (item_name);

-- 품목기준코드 연결(적재 뒤 scripts/link_reval.sql 로 채운다)
ALTER TABLE drug_reevaluation ADD COLUMN IF NOT EXISTS item_seq varchar(100) REFERENCES medicines(item_seq) ON UPDATE CASCADE ON DELETE SET NULL;
ALTER TABLE drug_reevaluation ADD COLUMN IF NOT EXISTS link_method text;
CREATE INDEX IF NOT EXISTS ix_drug_reeval_item_seq ON drug_reevaluation (item_seq);
