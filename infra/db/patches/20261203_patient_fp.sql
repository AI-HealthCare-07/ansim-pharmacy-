-- 서류 여러 장을 합칠 때 같은 사람인지 비교하는 지문. 이름·생년월일 원본은 저장하지 않고 비밀키 해시만 둔다.
ALTER TABLE documents ADD COLUMN IF NOT EXISTS patient_fp jsonb;
