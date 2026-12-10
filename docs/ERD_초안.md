# 안심약지기 - 복약이 ERD

> 기준: `infra/db/schema.sql` (PostgreSQL 16 + pgvector + pg_trgm)
> 261125 수정: 기획 검토 결정 반영 (그림의 컬럼 추가 + 5장 변경 사항). 근거 `docs/review/decision_log_261125.md`
> 요구사항 ID: USR 회원 · DOC 문서/OCR · MED 의약품/주의/안내 · CHT 챗봇 · SAF 안전 · SYS 시스템 · QAT 검증 · DAT 데이터
> 261206 수정: 11/27~12/3 DB 변경(`infra/db/patches` 21개) 반영. **6장이 앞 장들보다 우선**하며, 카탈로그(3장) 끝에 신규 행을 이어 붙였습니다.
> 범례: 🟦 기존 적재 테이블(구조 유지, 인덱스·`dur_rule_id`·FK만 보강) / ⬜ 신규 서비스 테이블

## 1. 전체 ER 다이어그램

```mermaid
erDiagram
    %% ───────────── 🟦 기존 적재 (공공데이터) ─────────────
    medicines {
        item_seq_t item_seq PK "식약처 품목기준코드"
        text item_name "제품명 (pg_trgm GIN)"
        text entp_name "업체명"
        text edi_code "쉼표 구분 원본"
        text cancel_name "정상 품목만 서비스 사용"
    }
    medicine_edi_codes {
        item_seq_t item_seq FK "→ medicines (NOT VALID 후 VALIDATE)"
        text edi_code "보험코드 9자리 (DOC-004 1순위)"
        text main_ingredient_code "심평원 주성분코드"
        text ingredient_group_code "성분 그룹코드"
    }
    dur_rules {
        bigint dur_rule_id UK "schema.sql 에서 추가한 대리키"
        text dur_type "CONCOMITANT·PREGNANCY·AGE·ELDERLY 등"
        text ingr_code_a "성분코드 A"
        text ingr_name_a
        text ingr_code_b "병용금기 상대 성분 (nullable)"
        text ingr_name_b
        text grade
        text age_limit
        text prohibition_content "원문 그대로 표시"
    }

    %% ───────────── DAT-001 자료 기준일 ─────────────
    data_versions {
        bigint data_version_id PK
        text source_code "MFDS_PERMIT·MFDS_EASY·MFDS_PILL·HIRA_EDI_INGR·MFDS_DUR·KDCA_HEALTHINFO"
        text source_name
        date base_date "화면 자료 기준일"
        timestamptz fetched_at
        int record_count
        boolean is_current "출처별 1건 (부분 UNIQUE)"
    }

    %% ───────────── USR 회원·동의·건강정보 ─────────────
    users {
        bigint user_id PK "1 = 시연 고정 사용자"
        text email UK "lower(email) UNIQUE"
        text password_hash "bcrypt, NULL=소셜"
        smallint birth_year "DUR AGE·ELDERLY"
        text status
        boolean is_demo
    }
    user_profiles {
        bigint user_id PK, FK "1:1"
        text pregnancy_status "NONE·PREGNANT·POSSIBLE"
        boolean is_breastfeeding
        text_array chronic_conditions
        text_array allergies
        bigint health_consent_log_id FK
    }
    consent_logs {
        bigint consent_log_id PK
        bigint user_id FK
        text consent_type "TERMS·PRIVACY·HEALTH_SENSITIVE·DOCUMENT_PROCESSING"
        text action "AGREE·WITHDRAW (UPDATE 금지)"
        text scope "USER·DOCUMENT (건별 동의)"
        uuid document_id FK "문서 단위 동의·철회, 문서 삭제 시 NULL"
        text terms_version
        timestamptz created_at
    }
    social_accounts {
        bigint social_account_id PK
        bigint user_id FK
        text provider "KAKAO·NAVER·GOOGLE"
        text provider_user_id
    }
    auth_refresh_tokens {
        uuid jti PK
        bigint user_id FK
        text token_hash
        timestamptz expires_at "14일"
        timestamptz revoked_at
    }

    %% ───────────── DOC 문서·OCR·약 연결 ─────────────
    documents {
        uuid document_id PK
        bigint user_id FK
        bigint consent_log_id FK "DOCUMENT_PROCESSING AGREE"
        text doc_type "PRESCRIPTION·MED_BAG·MEDICAL_RECORD_PDF"
        text source_track "A_PDF_PARSE·B_OCR"
        text status "UPLOADED→…→CONFIRMED / NEEDS_RETAKE"
        numeric ocr_avg_confidence "DOC-006"
        jsonb ocr_raw
        jsonb structured_json "DOC-003 Pydantic"
        jsonb diagnoses
        timestamptz purge_after "+24h SYS-001"
    }
    document_items {
        bigint item_id PK
        uuid document_id FK
        smallint line_no
        text drug_name
        char9 edi_code
        numeric dose_per_time "0.5정 허용"
        smallint times_per_day
        smallint total_days
        text timing_text "처방 원문"
        item_seq_t matched_item_seq FK "→ medicines"
        text match_method "EDI_EXACT·NAME_TRGM·USER_SELECTED·NONE"
        numeric match_score "0~1"
        boolean needs_review "score<0.7"
        boolean user_confirmed
        boolean include_in_analysis "DOC-007 과거약 선택"
    }
    ocr_typo_dictionary {
        bigint typo_id PK
        text wrong_text
        text correct_text
        boolean approved "사람 승인 후 반영"
        bigint from_item_id FK
    }

    %% ───────────── MED 주의 문구·DUR ─────────────
    drug_warnings {
        bigint warning_id PK
        item_seq_t item_seq FK
        bigint data_version_id FK
        text article_title "허가 원문 항목 제목"
        text warning_type "6유형"
        text_array life_flags "DROWSY·DIZZY·DRIVING·ALCOHOL"
        boolean is_emergency "SAF-002"
        text sentence "원문"
    }
    dur_alerts {
        bigint alert_id PK
        uuid document_id FK
        bigint item_id_a FK
        bigint item_id_b FK "병용 상대 (nullable)"
        bigint dur_rule_id FK
        text dur_type
        text trigger_reason "PAIR_IN_DOCUMENT·PROFILE_PREGNANCY·AGE_CHECK·ELDERLY_65·ITEM_RULE"
    }

    %% ───────────── RAG 지식 (pgvector) ─────────────
    kb_documents {
        bigint kb_doc_id PK
        bigint data_version_id FK
        text disease_name
        text_array kcd_codes
        text source_url UK
        text raw_text
    }
    kb_chunks {
        bigint chunk_id PK
        bigint kb_doc_id FK
        int chunk_no
        text content
        vector embedding "vector(384) HNSW cosine"
    }

    %% ───────────── MED 안내서·시간표 ─────────────
    guides {
        uuid guide_id PK
        bigint user_id FK
        uuid document_id FK
        char64 cache_key "MED-008 (user_id, cache_key) READY UNIQUE"
        text status "GENERATING·READY·STALE·FAILED"
        jsonb input_snapshot "비식별"
        jsonb pii_mask_counts "SYS-005 마스킹 건수"
        jsonb sections
        text emergency_notice "SAF-002"
        text disclaimer "SAF-001"
        uuid regenerated_from FK "MED-009 self"
    }
    guide_feedback {
        bigint feedback_id PK
        uuid guide_id FK
        bigint user_id FK
        smallint rating "-1 / 1"
    }
    medication_schedules {
        bigint schedule_id PK
        bigint user_id FK
        uuid document_id FK
        bigint item_id FK
        uuid guide_id FK
        text slot "MORNING·LUNCH·DINNER·BEDTIME·AS_NEEDED"
        text meal_relation
        smallint offset_minutes
        text source_text "처방 원문"
    }
    evidence_citations {
        bigint citation_id PK
        uuid guide_id FK "둘 중 하나만"
        bigint message_id FK "둘 중 하나만"
        smallint ref_no "본문 [n]"
        text source_kind "MEDICINE_TEXT·DRUG_WARNING·EASY_TEXT·KB_CHUNK·DUR_RULE"
        item_seq_t item_seq FK
        bigint warning_id FK
        bigint chunk_id FK
        bigint dur_rule_id FK
        bigint data_version_id FK
        text quoted_text "원문 스냅샷"
        date base_date
    }

    %% ───────────── CHT 챗봇 ─────────────
    chat_preset_questions {
        text preset_code PK "GEN-·BND-·SIT-"
        text category "GENERAL·BOUNDARY·SITUATION"
        text question_text
        jsonb show_when
    }
    chat_sessions {
        uuid session_id PK
        bigint user_id FK
        uuid document_id FK
        uuid guide_id FK
        jsonb context_snapshot "비식별 약·건강 플래그"
        text summary "10회 초과 요약"
        int message_count
    }
    chat_messages {
        bigint message_id PK
        uuid session_id FK
        text role "USER·ASSISTANT·SYSTEM"
        text input_mode "PRESET·FREE_TEXT·SITUATION"
        text preset_code FK
        text safety_label "SAFE·BOUNDARY·EMERGENCY"
        jsonb pii_mask_counts "SYS-005 마스킹 건수"
        boolean is_refusal
        text answer_status
        jsonb visit_questions "CHT-004"
    }

    %% ───────────── SAF-003 AI 답변 신고 ─────────────
    ai_output_reports {
        bigint report_id PK
        bigint user_id FK
        uuid guide_id FK "둘 중 하나만"
        bigint message_id FK "둘 중 하나만"
        text reason_code "WRONG_INFO·UNSAFE_ADVICE·PRIVACY_EXPOSURE·NO_SOURCE·OTHER"
        text detail "마스킹 후 저장"
        text status "RECEIVED·REVIEWING·RESOLVED·REJECTED"
    }

    %% ───────────── SYS 운영 로그 ─────────────
    pipeline_metrics {
        bigint metric_id PK
        uuid document_id FK
        uuid guide_id FK
        uuid session_id FK
        text stage
        int duration_ms
    }
    deletion_logs {
        bigint deletion_id PK
        text kind "USER_WITHDRAW·USER_DELETE_RECORD·ORIGINAL_FILE_PURGE"
        text subject_hash "sha256, FK 없음"
        jsonb deleted_counts
    }

    %% ================= 관계 =================
    medicines             ||--o{ medicine_edi_codes   : "EDI 코드 (1:N)"
    medicine_edi_codes    }o..o{ dur_rules            : "성분코드 논리 연결 (FK 없음)"
    medicines             ||--o{ drug_warnings        : "주의 문구"
    data_versions         |o--o{ drug_warnings        : "기준일"
    data_versions         |o--o{ kb_documents         : "기준일"
    data_versions         |o--o{ evidence_citations   : "기준일"

    users                 ||--o| user_profiles        : "건강정보 1:1"
    users                 ||--o{ consent_logs         : "동의 이력"
    users                 ||--o{ social_accounts      : "소셜 연결"
    users                 ||--o{ auth_refresh_tokens  : "토큰"
    consent_logs          |o--o{ user_profiles        : "건강 민감정보 동의"

    users                 ||--o{ documents            : "업로드"
    consent_logs          ||--o{ documents            : "업로드 동의"
    documents             ||--o{ document_items       : "추출 약"
    medicines             |o--o{ document_items       : "매칭 item_seq"
    document_items        |o--o{ ocr_typo_dictionary  : "수정 → 오타 후보"

    documents             ||--o{ dur_alerts           : "DUR 결과"
    document_items        ||--o{ dur_alerts           : "약 A"
    document_items        |o--o{ dur_alerts           : "약 B (병용)"
    dur_rules             ||--o{ dur_alerts           : "근거 규칙"

    kb_documents          ||--o{ kb_chunks            : "문단 임베딩"

    users                 ||--o{ guides               : "안내서"
    documents             ||--o{ guides               : "처방별 안내서"
    guides                |o--o{ guides               : "다시 만들기"
    guides                ||--o{ guide_feedback       : "평가"
    users                 ||--o{ guide_feedback       : "평가자"
    guides                |o--o{ evidence_citations   : "안내서 근거"
    medicines             |o--o{ evidence_citations   : "약 원문"
    drug_warnings         |o--o{ evidence_citations   : "주의 원문"
    kb_chunks             |o--o{ evidence_citations   : "생활 수칙"
    dur_rules             |o--o{ evidence_citations   : "DUR 원문"

    users                 ||--o{ medication_schedules : "시간표"
    documents             ||--o{ medication_schedules : "처방"
    document_items        ||--o{ medication_schedules : "약별 칸"
    guides                |o--o{ medication_schedules : "안내서 표시"

    users                 ||--o{ chat_sessions        : "대화방"
    documents             |o--o{ chat_sessions        : "처방 컨텍스트"
    guides                |o--o{ chat_sessions        : "안내서 컨텍스트"
    chat_sessions         ||--o{ chat_messages        : "메시지"
    chat_preset_questions |o--o{ chat_messages        : "버튼 질문"
    chat_messages         |o--o{ evidence_citations   : "답변 근거"

    documents             |o--o{ pipeline_metrics     : "단계 시간"
    guides                |o--o{ pipeline_metrics     : "생성 시간"
    chat_sessions         |o--o{ pipeline_metrics     : "답변 시간"

    users                 ||--o{ ai_output_reports    : "신고자"
    guides                |o--o{ ai_output_reports    : "안내서 신고"
    chat_messages         |o--o{ ai_output_reports    : "답변 신고"
```

> Mermaid 표기: `||--o|` 1:0..1 · `||--o{` 1:0..N · `|o--o{` 0..1:0..N(nullable FK) · 점선 `..` 은 FK 없는 논리 연결

## 2. 관계 요약표

| # | 부모 (1) | 자식 (N) | 카디널리티 | FK 컬럼 | ON DELETE | 요구사항 |
|---|---|---|---|---|---|---|
| 1 | medicines | medicine_edi_codes | 1:N | item_seq | CASCADE (NOT VALID) | DOC-004 |
| 2 | medicine_edi_codes | dur_rules | N:M 논리 | main_ingredient_code / ingredient_group_code ↔ ingr_code_a/b | — (뷰 `v_item_ingredients`) | MED-010, 화면 3 |
| 3 | medicines | drug_warnings | 1:N | item_seq | CASCADE | MED-002~005 |
| 4 | data_versions | drug_warnings / kb_documents / evidence_citations | 1:N | data_version_id | SET NULL | DAT-001 |
| 5 | users | user_profiles | **1:1** | user_profiles.user_id (PK=FK) | CASCADE | USR-005 |
| 6 | users | consent_logs | 1:N | user_id | CASCADE | USR-004 |
| 7 | consent_logs | user_profiles | 1:N | health_consent_log_id | SET NULL | USR-004·005 |
| 8 | users | social_accounts | 1:N (provider별 1) | user_id | CASCADE | USR-007 |
| 9 | users | auth_refresh_tokens | 1:N | user_id | CASCADE | USR-002·003 |
| 10 | users | documents | 1:N | user_id | CASCADE | DOC-001, USR-006 |
| 11 | consent_logs | documents | 1:N | consent_log_id (NOT NULL) | NO ACTION* | DOC-001, USR-004 |
| 12 | documents | document_items | 1:N | document_id | CASCADE | DOC-003 |
| 13 | medicines | document_items | 1:N (nullable) | matched_item_seq | SET NULL | DOC-004·005 |
| 14 | document_items | ocr_typo_dictionary | 1:N (nullable) | from_item_id | SET NULL | DOC-004·005 |
| 15 | documents | dur_alerts | 1:N | document_id | CASCADE | 화면 3 |
| 16 | document_items | dur_alerts | 1:N ×2 | item_id_a, item_id_b | CASCADE | 화면 3 |
| 17 | dur_rules | dur_alerts | 1:N | dur_rule_id → `uq_dur_rules_dur_rule_id` | CASCADE | 화면 3 |
| 18 | kb_documents | kb_chunks | 1:N | kb_doc_id | CASCADE | MED-006, CHT-002 |
| 19 | users / documents | guides | 1:N | user_id, document_id | CASCADE | MED-006 |
| 20 | guides | guides | 1:N self | regenerated_from | SET NULL | MED-009 |
| 21 | guides | guide_feedback | 1:N (사용자당 1) | guide_id | CASCADE | MED-008 |
| 22 | guides / chat_messages | evidence_citations | 1:N (둘 중 정확히 1) | guide_id / message_id | CASCADE | MED-004·006, CHT-002 |
| 23 | medicines / drug_warnings / kb_chunks / dur_rules | evidence_citations | 1:N (nullable) | item_seq / warning_id / chunk_id / dur_rule_id | SET NULL | MED-004 |
| 24 | document_items | medication_schedules | 1:N (slot별 1) | item_id | CASCADE | MED-007 |
| 25 | guides | medication_schedules | 1:N (nullable) | guide_id | SET NULL | MED-007 |
| 26 | users | chat_sessions | 1:N | user_id | CASCADE | CHT-001 |
| 27 | documents / guides | chat_sessions | 1:N (nullable) | document_id / guide_id | CASCADE / SET NULL | CHT-001 |
| 28 | chat_sessions | chat_messages | 1:N | session_id | CASCADE | CHT-001~004 |
| 29 | chat_preset_questions | chat_messages | 1:N (nullable) | preset_code | SET NULL | CHT-002·003 |
| 30 | documents / guides / chat_sessions | pipeline_metrics | 1:N (nullable) | 각 ID | SET NULL | SYS-003 |
| 31 | users | ai_output_reports | 1:N | user_id | CASCADE | SAF-003 |
| 32 | guides / chat_messages | ai_output_reports | 1:N (둘 중 정확히 1) | guide_id / message_id | CASCADE | SAF-003 |
| — | (없음) | deletion_logs | 독립 | subject_hash | — | USR-006, SYS-001 |

\* `documents`와 `consent_logs`는 둘 다 `users`에서 CASCADE로 함께 지워지므로 탈퇴 시 충돌하지 않습니다(테스트 확인). 동의 철회는 새 `WITHDRAW` 행을 쌓는 방식이라 기존 동의 행이 지워질 일이 없습니다.

## 3. 테이블 카탈로그

| 테이블 | 구분 | 역할 | 요구사항 | 사용 화면 |
|---|---|---|---|---|
| medicines | 🟦 기존 | 약 마스터 46,305건(정상 35,187건) | MED-001, DOC-004 | 2, 3 |
| medicine_edi_codes | 🟦 기존 | EDI 23,824건 → 주성분코드 21,402건 | DOC-004 | 2, 3 |
| dur_rules | 🟦 기존 | DUR 성분단위 28,502건 | 화면 3, MED-010(선택) | 3 |
| data_versions | 신규 | 출처별 자료 기준일 | DAT-001 | 3, 4, 5 |
| users | 신규 | 회원 (user_id=1 시연 고정) | USR-001~003, 006 | 전체 |
| user_profiles | 신규 | 임부·수유·지병·알레르기 | USR-005 | 1, 3, 5 |
| consent_logs | 신규 | 동의 누적 이력 | USR-004 | 1 |
| social_accounts | 신규 | 소셜 로그인 | USR-007(선택) | — |
| auth_refresh_tokens | 신규 | refresh 토큰 폐기 목록 | USR-002·003 | — |
| documents | 신규 | 처방전·약봉투·진료기록 PDF | DOC-001·002·006·007 | 1, 2 |
| document_items | 신규 | 추출 약·매칭 결과·사용자 확인 | DOC-003~005·007 | 2, 3, 4 |
| ocr_typo_dictionary | 신규 | OCR 오타 사전 | DOC-004·005 | 2 |
| drug_warnings | 신규 | 허가 주의사항 6유형 | MED-002~005, SAF-002 | 3 |
| dur_alerts | 신규 | 처방별 DUR 경고 | 화면 3 | 3 |
| kb_documents / kb_chunks | 신규 | 생활 수칙 원문·임베딩(384차원, HNSW) | MED-006, CHT-002 | 3, 4, 5 |
| guides | 신규 | 맞춤 안내서 (캐시·재생성) | MED-006~009, SAF-001·002 | 3, 4 |
| guide_feedback | 신규 | 좋아요/싫어요 | MED-008 | 3 |
| evidence_citations | 신규 | 안내서·챗봇 근거 인용 | MED-004, CHT-002 | 3, 5 |
| medication_schedules | 신규 | 아침·점심·저녁·자기 전 칸 | MED-007 | 4 |
| chat_preset_questions | 신규 | 추천·경계·상황 질문 | CHT-001~004 | 5 |
| chat_sessions / chat_messages | 신규 | 대화방·메시지·안전 라벨 | CHT-001~004, SAF-001 | 5 |
| ai_output_reports | 신규 | AI 답변 신고·이의 제기 | SAF-003 | 3, 5 |
| pipeline_metrics | 신규 | 단계별 응답 시간 | SYS-003 | — |
| deletion_logs | 신규 | 탈퇴·개별 기록 삭제·원본 삭제 기록 | USR-006, SYS-001 | — |
| kcd_codes | 신규(11/27) | 심평원 상병마스터 기반 상병코드 사전(코드 검증·이름 표시용, 진단 근거 아님) | 진단서 병명 | 2, 3 |
| benefit_list_versions / benefit_list_entries | 신규(11/27) | 급여목록 월별 판 이력과 EDI별 주성분코드 | DOC-004, DAT-001 | 2, 3 |
| medicine_permit_detail / medicine_permit_ingredients / medicine_permit_detail_history | 신규(11/27) | 식약처 허가 상세 원문(효능효과·용법용량·주의사항 XML), 원료(M코드), 변경 이력 | MED-002~005 | 3 |
| dur_api_loads / dur_api_items / dur_api_pairs | 신규(11/30) | DUR 공공 API 적재 이력, 품목 단위 7유형, 품목 간 병용금기 쌍 | MED-010, 화면 3 | 3 |
| medicine_std_codes | 신규(11/30) | 품목 ↔ 일반명코드(표준코드 바코드 자료) | DOC-004 | 2 |
| approval_check_drugs | 신규(12/2) | 병용·사용 승인을 따로 확인할 수 있는 약 목록(사전승인·중증·항암 병용) | 화면 3 | 3 |
| medicine_permit_flags | 신규(12/2) | 희귀의약품 여부·ATC·신약 분류(승인 확인 보조) | 화면 3 | 3 |
| drug_max_dose | 신규(12/3) | 성분별 1일 최대 투여량(용량 점검 보조) | 화면 3 | 3 |
| drug_reevaluation | 신규(12/3) | 의약품 재평가 대상 목록과 품목 연결 | 화면 3 | 3 |

## 4. 설계상 핵심 결정

1. **기존 테이블은 구조를 바꾸지 않습니다.** `schema.sql`은 인덱스, `dur_rules.dur_rule_id`(UNIQUE identity), `medicine_edi_codes → medicines` FK(NOT VALID)만 추가합니다. `item_seq_t` 도메인은 `medicines.item_seq`의 실제 타입을 읽어서 만들기 때문에 서비스 테이블의 FK 타입이 항상 일치합니다.
2. **DUR 연결은 FK가 아니라 뷰와 함수입니다.** `dur_rules.ingr_code_a/b`는 성분 단위라 품목과 직접 연결되지 않습니다. `v_item_ingredients`(item_seq → 주성분코드·그룹코드)를 거쳐 `fn_dur_alerts_for_document()`가 계산하고, 결과를 `dur_alerts`에 저장합니다. 첫 적용 후 `schema.sql` 맨 아래의 연결률 점검 쿼리를 꼭 실행해야 합니다.
3. **LLM은 Claude API를 쓰고, 보내기 전에 식별정보를 가립니다.** 국외 처리위탁(Anthropic, 미국)은 개인정보 처리방침에 공개하고 건강 민감정보 동의 안내문에 전송 사실을 적으므로 별도 '외부 AI 전송' 동의 항목은 두지 않습니다. LLM 입력과 DB 저장 전에 이름·주민번호·병원등록번호·전화번호를 가리고, 가린 건수를 `guides.pii_mask_counts`·`chat_messages.pii_mask_counts`에 남깁니다(SYS-005).
4. **벡터는 생활 수칙에만 씁니다.** 처방 약 근거는 `medicines`·`drug_warnings`에서 정확히 조회하고, 임베딩은 `kb_chunks.embedding vector(384)` 하나만 둡니다(계획서 7장, 엑셀 조건 2).
5. **근거는 스냅샷으로 남깁니다.** `evidence_citations.quoted_text`·`base_date`를 저장하므로 원천 데이터가 갱신되어도 당시 안내서의 근거를 그대로 보여줄 수 있습니다(MED-004, QAT-001 근거 일치 검증).
6. **동의는 DB에서도 강제합니다.** `user_profiles`는 `HEALTH_SENSITIVE` 동의가 없으면 트리거가 저장을 막고(`HEALTH_CONSENT_REQUIRED`), `documents`는 본인의 `DOCUMENT_PROCESSING` AGREE 행이 있어야 INSERT됩니다. 건강 민감정보 동의를 철회하면 앱에서 `user_profiles` 행을 삭제해야 합니다.
7. **보관은 이용자가 정합니다.** 정리된 처방 기록·안내서·시간표·대화는 회원 탈퇴 시 또는 이용자가 직접 삭제할 때까지 보관하고, 원본 사진·PDF만 24시간 뒤 지웁니다. 처방 기록 하나는 `fn_delete_document(user_id, document_id)`로 지우며, 연결된 안내서·시간표·DUR 결과·대화방·신고가 CASCADE로 함께 지워집니다.
8. **탈퇴는 `fn_withdraw_user(user_id)` 한 번으로 처리합니다.** `deletion_logs`에 해시와 건수를 남기고 CASCADE로 삭제한 뒤, 앱이 지울 원본 파일 경로 배열을 돌려줍니다.

## 5. 261125 변경 사항

| 대상 | 변경 | 근거 |
|---|---|---|
| `consent_logs` | `scope`(USER·DOCUMENT), `document_id`(FK → documents, ON DELETE SET NULL, 지연 검사) 추가. 업로드마다 문서 단위 AGREE 2행, 기록 지우기 때 문서 단위 WITHDRAW 2행. 누적 전용 트리거는 FK가 `document_id`만 비우는 경우만 허용 | D-02, D-19, D-20 |
| `fn_has_active_consent` | 사람 단위 행과 모든 AGREE 행 중 최신이 AGREE면 유효. 문서 단위 철회는 다른 문서·사람 단위 상태에 영향 없음 | D-02 |
| `documents` 업로드 트리거 | 넘겨받은 동의 행 + 현재 유효한 문서 처리·건강 민감정보 동의 모두 확인, 오류 코드 `CONSENT_REQUIRED` | S-01, F-01, P-11 |
| `documents.ocr_raw` | 가림 후 저장, `fn_purge_original`(확인 완료 즉시·24시간 예약)에서 원본 경로와 함께 비움 | D-03, PR-01 |
| `document_items` | `confirmed_by`(AUTO·USER), `ai_excluded`(AI 안내 받지 않기) 추가. `include_in_analysis`는 진료기록 PDF 과거 약 선택용으로 유지 | W-01, D-14 |
| `dur_alerts` | 이유 코드 `PAIR_ACROSS_DOCUMENTS`·`AGE_MATCHED`·`AGE_CHECK_NEEDED` 추가, `period_check_needed` 추가. 1차는 병용금기·임부·연령·노인 4종만 계산, 나이는 서버에서 `age_limit` 해석 | D-05, D-07, F-03, S-02 |
| 관계 추가 | `dur_alerts.item_id_b` → 다른 문서의 `document_items`도 가리킬 수 있음(처방 간). 그 문서를 지우면 CASCADE로 함께 삭제 | D-05 |
| `medication_schedules` | `slot`에 `DAILY_UNSPECIFIED`, `slot_source`(PRESCRIPTION·USER) 추가 | D-01, S-03 |
| `deletion_logs.subject_hash` | `fn_subject_hash` = HMAC-SHA256(값, `app.hash_pepper`) | P-09 |
| 새 함수 | `fn_withdraw_health_consent`(건강정보 동의 전체 철회), `fn_purge_original`(원본·OCR 원문 삭제), `fn_subject_hash` | P-10, D-03, P-09 |
| `fn_delete_document` | 문서 단위 WITHDRAW 기록, 승인 전 오타 후보 삭제, 반환 건수 키 `items·guides·chat_sessions` | D-11, D-20 |
| 시드 | `SIT-OTHERHOSP` → `SIT-OTHERDRUG`(다른 약도 먹고 있어요), `SIT-DROWSY` 추가, `SIT-PREG`에 임신·수유 조건, 경계 질문 `BND-WHY`(처방 이유) 추가 | D-09, D-12, S-04 |

설계 결정 추가: 안내서와 대화는 문서 하나의 정보만 쓰고, 문서 경계를 넘는 것은 처방 간 병용금기뿐이다(D-04). 2차에서 문서를 섞는 기능을 넣을 때는 `guides`·`chat_sessions`에 `source_document_ids`를 둔다.

## 6. 11/27~12/3 변경 사항 (이 장이 앞 장보다 우선)

> 근거: `infra/db/patches/20261126_*`~`20261203_*` (21개). `schema.sql`에는 합쳐지지 않았고 패치로만 적용됩니다. 12/11 동결 전에 합치거나 적용 순서를 문서화합니다.

### 6-1. 새 테이블 14개

| 테이블 | 키 | 주요 컬럼 | 연결·용도 |
|---|---|---|---|
| `benefit_list_versions` | `list_month` | `base_date`, `source_file`, `row_count` | 급여목록 월별 판 |
| `benefit_list_entries` | (`list_month`, `edi_code`) | `main_ingredient_code`, `same_form_code`, `product_name`, `note` | → `benefit_list_versions`. EDI별 주성분코드 이력 |
| `kcd_codes` | `sick_cd` | `name_ko`, `name_en`, `sex_flag`, `max_age`, `min_age` | 진단서 병명·상병코드 검증, 이름 표시 |
| `medicine_permit_detail` | `item_seq` | `ee_doc_data`(효능효과), `ud_doc_data`(용법용량), `nb_doc_data`(주의사항), `atc_code`, `chart`, `storage_method` | 안내 문구의 근거 원문. DUR 판정 근거 아님 |
| `medicine_permit_ingredients` | (`item_seq`, `m_code`) | `ingr_name` | 식약처 원료 코드(M…). 심평원 주성분코드와 다른 체계 |
| `medicine_permit_detail_history` | 해시 기준 | 변경 시점 본문 스냅샷 | `snapshot_permit_detail()`, `permit_detail_hash()` |
| `dur_api_loads` | `batch_id` | `loaded_at`, `source_dir`, `note` | DUR API 적재 회차 |
| `dur_api_items` | `row_hash` | `dur_type`(노인주의·임부금기·용량주의·투여기간주의·특정연령대금기·효능군중복·분할주의), `item_seq`, `ingr_code`, `prohbt_content` | → `dur_api_loads`. 품목 단위 DUR |
| `dur_api_pairs` | `row_hash` | `item_seq_a/b`, `ingr_code_a/b`, `prohbt_content` | → `dur_api_loads`. 품목 간 병용금기 쌍 |
| `medicine_std_codes` | (`item_seq`, `generic_code`) | `source_file` | 일반명코드 연결 |
| `approval_check_drugs` | `id` | `category`(PRIOR_APPROVAL·SEVERE_DISEASE·ANTICANCER_COMBO), `match_kind`(PRODUCT_NAME·INGREDIENT), `match_value`, `source_title`, `source_note` | 승인 확인 목록(일부). 판정하지 않고 "확인할 내용"으로만 표시 |
| `medicine_permit_flags` | `item_seq` | `rare_drug_yn`, `atc_code`, `newdrug_class_name` | 승인 확인 보조 |
| `drug_max_dose` | `row_hash` | `cpnt_kor_nm`, `max_qy`, `max_qy_unit`, `route` | 1일 최대 투여량 |
| `drug_reevaluation` | `row_hash` | `item_name`, `reevalt_year`, `result_date`, `item_seq`(→ `medicines`, SET NULL), `link_method` | 재평가 대상 |

### 6-2. 기존 테이블 컬럼 추가

| 대상 | 변경 | 근거 |
|---|---|---|
| `documents` | `patient_fp JSONB` 추가. 같은 사람 서류 비교용 지문 `{b, n, y}`(비밀키 HMAC 해시만, 이름·생년 원문은 저장하지 않음). 회원 본인 확인(`member_fp`)에도 사용 | 12/3 `20261203_patient_fp.sql`, 12/4 |
| `medicine_edi_codes` | `ingredient_source_list`(주성분코드를 가져온 급여목록 판), `ingredient_in_current_list`(그 판이 최신인지), `ingredient_code_prev`, `ingredient_code_changed_at`(교정 전 값·시각) | 11/27 급여목록 이력, 주성분코드 교정 |
| `document_items.confirmed_by` | 값 `UNKNOWN` 허용 추가 | 11/27 `confirmed_by_unknown.sql` |

### 6-3. 뷰·함수

| 이름 | 용도 |
|---|---|
| `v_item_ingredients_src` | 품목별 주성분코드와 출처 판·최신 여부 |
| `fn_medicine_status_inputs(item_seq)` | 약 상태(허가·급여·정지 등) 판단 입력 모음 |
| `fn_dur_items_for_medicine(item_seq)` | 품목의 DUR 항목 조회 |
| `fn_dur_pairs_for_items(item_seqs[])` | 품목 묶음의 병용금기 쌍 조회 |
| `fn_norm_drug_name(text)` | 약 이름 정규화(단위·변형 처리), 정규화 이름 인덱스 |
| `search_medicines` 패치 3종 | 기본 이름·원문 이름 검색, 수출용 제외 |
| `snapshot_permit_detail`, `permit_detail_hash` | 허가 상세 이력 스냅샷 |

### 6-4. 설계 결정 추가

1. **같은 사람 서류와 회원 본인 확인은 해시 지문으로 합니다.** 이름·생년 원문은 DB에 저장하지 않습니다(`patient_fp`). 생년이 다르게 읽혀도 이름이 같으면 `UNKNOWN`으로 두고 다른 사람이라고 단정하지 않습니다.
2. **허가 상세는 안내 문구의 근거 원문이고 DUR 판정 근거가 아닙니다.** 진단서 병명과 약 효능 연결(`dx_match`)은 허가 효능효과 문구를 그대로 보여 주고 맞는지 판단하지 않습니다.
3. **승인 확인 약 목록(`approval_check_drugs`)은 일부 목록입니다.** 심평원 공고 전체가 아니며, 화면에 "승인 여부는 병원·약국에 확인" 안내만 합니다.
4. **회원 성별 `users.gender`는 `M`·`F`·`OTHER`입니다.** 남성 회원은 임부 금기 항목을 회색(참고용)으로 표시하고, 쉬운 약 설명에서 임신·수유 문장을 뺍니다. 화면에는 남성·여성으로 표시합니다.

### 6-5. 코드가 실제로 쓰는 테이블 (12/6 기준)

| 구분 | 테이블 |
|---|---|
| 저장·조회에 사용 | `users`, `consent_logs`, `documents`, `document_items`, `chat_sessions`, `chat_messages`, `evidence_citations` |
| 조회에 사용 | `drug_warnings`, `medicine_permit_detail`, `kcd_codes`, `dur_api_items`, `approval_check_drugs` |
| 적재만 됨(화면 연결은 12/11 이후) | `dur_api_pairs`(병용금기 쌍은 함수·뷰 경유 확인 필요), `drug_max_dose`, `drug_reevaluation`, `medicine_permit_flags` |
| 아직 저장 안 함 | `guides`, `guide_feedback`, `medication_schedules`, `dur_alerts`, `ai_output_reports`. 안내서·시간표는 요청 때 계산해 화면에 보여 주고 저장하지 않음 |

> 위 표는 `app/` 코드의 SQL 사용처 검색 결과이며, 12/11 동결 전에 다시 점검합니다. 로그인(12/7) 전이라 `user_id=1` 한 명만 사용합니다.


## 12/7 저녁 추가: 서류 본인 확인 칸

패치 파일: `infra/db/patches/20261207_owner_check.sql` (아직 `schema.sql`에 합치지 않음)

| 표 | 칸 | 설명 |
|---|---|---|
| `documents` | `owner_check TEXT NOT NULL DEFAULT 'PENDING'` | `PENDING` / `BLOCKED` / `CONFIRMED_AUTO` / `CONFIRMED_SELF` 중 하나(검사 제약 `ck_documents_owner_check`) |
| `documents` | `owner_confirmed_at TIMESTAMPTZ` | 본인 확인(직접 확인 포함)이 기록된 시각 |

- 패치 이전에 올린 서류는 기본값 `PENDING`이라 열리지 않습니다(개발 데이터만 해당).
- 다른 사람으로 판정된 서류는 `BLOCKED`로 남기지 않고 `fn_delete_document`로 지웁니다(삭제 기록은 `deletion_logs`).
