-- 서류가 본인 것인지 서버가 기록한다. PENDING(아직 확인 전) / BLOCKED(막힘) / CONFIRMED_AUTO(이름·연도 일치) / CONFIRMED_SELF("내 서류예요" 직접 확인)
ALTER TABLE documents ADD COLUMN IF NOT EXISTS owner_check text NOT NULL DEFAULT 'PENDING';
ALTER TABLE documents ADD COLUMN IF NOT EXISTS owner_confirmed_at timestamptz;
ALTER TABLE documents DROP CONSTRAINT IF EXISTS ck_documents_owner_check;
ALTER TABLE documents ADD CONSTRAINT ck_documents_owner_check
  CHECK (owner_check IN ('PENDING','BLOCKED','CONFIRMED_AUTO','CONFIRMED_SELF'));
