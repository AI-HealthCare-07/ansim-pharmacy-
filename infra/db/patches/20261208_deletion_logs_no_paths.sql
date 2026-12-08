-- 20261208: 삭제 기록(deletion_logs)에 파일 경로(회원 번호 포함)를 남기지 않는다 (B7)
-- 이유: 경로 data/uploads/<user_id>/<document_id>.ext 에 회원 번호가 그대로 있어,
--       탈퇴 후에도 남는 삭제 기록이 HMAC 가명처리를 무력화한다.
-- 변경: 실제 파일 삭제용 경로는 함수의 반환값으로만 앱에 전달하고, 기록에는 건수('files')만 남긴다.
-- 앱 코드는 deletion_logs.storage_paths 를 읽지 않음을 확인함(grep).
BEGIN;

CREATE OR REPLACE FUNCTION fn_withdraw_user(p_user_id BIGINT) RETURNS TEXT[]
LANGUAGE plpgsql AS $$
DECLARE paths TEXT[]; counts JSONB;
BEGIN
  SELECT coalesce(array_agg(storage_path) FILTER (WHERE storage_path IS NOT NULL), '{}')
    INTO paths FROM documents WHERE user_id = p_user_id;
  SELECT jsonb_build_object(
           'documents',     (SELECT count(*) FROM documents     WHERE user_id = p_user_id),
           'guides',        (SELECT count(*) FROM guides        WHERE user_id = p_user_id),
           'chat_sessions', (SELECT count(*) FROM chat_sessions WHERE user_id = p_user_id),
           'consent_logs',  (SELECT count(*) FROM consent_logs  WHERE user_id = p_user_id),
           'files',         coalesce(array_length(paths, 1), 0))
    INTO counts;
  INSERT INTO deletion_logs (kind, subject_hash, deleted_counts, storage_paths)
  VALUES ('USER_WITHDRAW', fn_subject_hash(p_user_id::text), counts, '{}');
  DELETE FROM users WHERE user_id = p_user_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'USER_NOT_FOUND';
  END IF;
  RETURN paths;
END $$;

CREATE OR REPLACE FUNCTION fn_delete_document(p_user_id BIGINT, p_document_id UUID) RETURNS TEXT
LANGUAGE plpgsql AS $$
DECLARE v_path TEXT; v_terms TEXT; counts JSONB;
BEGIN
  SELECT d.storage_path, c.terms_version INTO v_path, v_terms
    FROM documents d LEFT JOIN consent_logs c ON c.consent_log_id = d.consent_log_id
   WHERE d.document_id = p_document_id AND d.user_id = p_user_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'DOCUMENT_NOT_FOUND';
  END IF;
  INSERT INTO consent_logs (user_id, consent_type, action, terms_version, channel, scope, document_id)
  SELECT p_user_id, t, 'WITHDRAW', coalesce(v_terms, 'unknown'), 'WEB', 'DOCUMENT', p_document_id
    FROM unnest(ARRAY['DOCUMENT_PROCESSING','HEALTH_SENSITIVE']) AS t;
  SELECT jsonb_build_object(
           'items',          (SELECT count(*) FROM document_items WHERE document_id = p_document_id),
           'guides',         (SELECT count(*) FROM guides         WHERE document_id = p_document_id),
           'chat_sessions',  (SELECT count(*) FROM chat_sessions  WHERE document_id = p_document_id),
           'files',          CASE WHEN v_path IS NULL THEN 0 ELSE 1 END)
    INTO counts;
  DELETE FROM ocr_typo_dictionary
   WHERE NOT approved
     AND from_item_id IN (SELECT item_id FROM document_items WHERE document_id = p_document_id);
  INSERT INTO deletion_logs (kind, subject_hash, deleted_counts, storage_paths)
  VALUES ('USER_DELETE_RECORD', fn_subject_hash(p_document_id::text), counts, '{}');
  DELETE FROM documents WHERE document_id = p_document_id AND user_id = p_user_id;
  RETURN v_path;
END $$;

CREATE OR REPLACE FUNCTION fn_purge_original(p_document_id UUID) RETURNS TEXT
LANGUAGE plpgsql AS $$
DECLARE v_path TEXT;
BEGIN
  SELECT storage_path INTO v_path FROM documents WHERE document_id = p_document_id;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'DOCUMENT_NOT_FOUND';
  END IF;
  UPDATE documents
     SET storage_path = NULL, ocr_raw = NULL,
         original_deleted_at = coalesce(original_deleted_at, now())
   WHERE document_id = p_document_id;
  IF v_path IS NOT NULL THEN
    INSERT INTO deletion_logs (kind, subject_hash, deleted_counts, storage_paths)
    VALUES ('ORIGINAL_FILE_PURGE', fn_subject_hash(p_document_id::text), '{"files":1}'::jsonb, '{}');
  END IF;
  RETURN v_path;   -- 앱이 실제 파일을 지운다
END $$;

-- 이미 쌓인 기록에서도 경로를 지운다
UPDATE deletion_logs SET storage_paths = '{}' WHERE storage_paths <> '{}';

COMMIT;
