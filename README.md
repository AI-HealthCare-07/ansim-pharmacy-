# 안심약국 (마이 복약 큐레이터)

처방전·약봉투·진료 기록을 읽어 공공기관 의약품 근거를 바탕으로 맞춤형 복약·생활 안내를 해 주는 웹 서비스입니다. (AI 헬스케어 7기 파이널 프로젝트)

> 이 문서는 12/9 기준 초안입니다. `[확인 필요]`는 팀에서 한 번 더 확인할 항목입니다.

---

## 🛠️ 기술 스택

| 구분 | 기술 |
|---|---|
| Backend | FastAPI, Tortoise ORM(aerich 마이그레이션), Pydantic, PyJWT |
| 화면 | FastAPI가 제공하는 정적 HTML(`app/static`) `[확인 필요: 화면 구성 범위]` |
| AI / LLM | Anthropic Claude API(기본 모델 Claude Haiku 4.5, 문서 구조화·안내 생성), 글자 읽기는 서버 안에서 처리 |
| OCR·문서 처리 | RapidOCR + ONNX Runtime, PyMuPDF(PDF), pillow-heif(HEIC 사진) |
| 검색·임베딩 | pgvector, sentence-transformers `[확인 필요: 실제 사용 범위]` |
| Database | PostgreSQL 16(pgvector), Redis |
| Infra / 배포 | Docker Compose, Nginx, 네이버 클라우드 서버(VPC, Ubuntu 24.04), 도메인 `ansimbogyak.com` |
| 패키지 관리 | uv |
| 코드 품질 | Ruff, Mypy, Pytest |
| 협업 도구 | GitHub (develop 기준 PR) |

---

## 🏗️ 시스템 구조

```text
사용자 ─ HTTPS ─▶ Nginx(80/443) ─▶ FastAPI ─┬▶ PostgreSQL(pgvector)
                                            ├▶ Redis
                                            ├▶ OCR(서버 안, 가린 글자만 외부 전송)
                                            └▶ Anthropic Claude API(위탁처)
```

```text
.
├── app/            # FastAPI 서버 (apis/v1, services, repositories, models, dtos, static, tests)
├── ai_worker/      # AI 작업 워커
├── infra/
│   ├── db/         # schema.sql, 기본 테이블, 날짜별 패치(23개)
│   ├── docker/     # 운영용 compose
│   ├── nginx/      # 리버스 프록시·로그 형식·HTTPS 설정
│   ├── postgres/   # 접속기록(감사) 설정
│   └── scripts/    # 로그 회전·보관 기간 삭제
├── scripts/        # 수집·배포 보조 스크립트
├── docs/           # 일지, 결정 문서, 개인정보 처리방침 초안
└── envs/           # 환경 변수 예시(.env는 저장소에 올리지 않음)
```

---

## ✅ 구현 현황 (12/9 기준)

| 영역 | 상태 |
|---|---|
| API | 인증, 사용자, 문서, 안내(guide), 챗, 검토(review), 개인정보, 확인(verify) 라우터 8개 |
| 서비스 로직 | 문서 읽기·구조화, 개인정보 가리기, 약·성분 매칭, 중복·상호작용 확인, 안내·복약 일정·챗 생성, 삭제·파기 등 30여 개 모듈 |
| DB | 서비스 테이블 24개 + 기본 테이블 3개, 패치 23개. 새 DB에서 처음부터 만들어 오류 없는 것 확인 |
| 테스트 | 테스트 파일 28개 |
| 근거 데이터 | 의약품 허가 정보 등 참조 테이블 보유. 질병청 건강정보(요청 콘텐츠 627건) 수집은 12/10부터 `[진행 중]`, `kb_documents`·`kb_chunks`는 아직 비어 있음 |
| 운영 서버 | 12/9 생성. 키 전용 접속, 방화벽 정리, Docker 설치까지 완료. 도메인 연결 확인과 HTTPS는 12/10 |

---

## 🔒 개인정보·보안

- 처리 근거표와 개인정보 처리방침 초안(17개 장), 공개 전 체크리스트로 관리(`docs/`)
- 접속기록: 운영자 DB 접속 2년, 웹 접근 로그 3개월(쿼리스트링 제외)
- 삭제 기록은 파일 경로 없이 건수만 보관(3년), 2년 미이용 시 사전 안내 후 삭제(구현 기한 2028-06)
- 문서 처리는 Anthropic에 위탁하며, 서면 답변(12/15)을 받기 전에는 일반 이용자에게 공개하지 않고 초대한 시연 계정만 사용
- 서버는 SSH 키로만 접속하고, 공개 포트는 80·443만 사용

---

## 📅 일정

| 날짜 | 내용 |
|---|---|
| 12/10~12/12 | 서버 구성과 연결(도메인, HTTPS, DB 옮기기, 질병청 자료 수집) |
| 12/14~12/18 | v1.0 배포 |
| 12/15 | Anthropic 서면 답변 기한, 새 환경 전체 재현 시험 |
| 12/21~12/22 | QA |
| 12/23~12/24 | 발표 |

---

## 🚀 로컬 실행

```bash
uv sync --group app --group dev      # 의존성 설치 (Python 3.13 이상)
cp envs/example.local.env .env       # 값은 직접 채우기
docker compose up -d postgres redis  # DB·Redis 실행
uv run uvicorn app.main:app --reload # 앱 실행
```

`[확인 필요: DB 만드는 순서(기본 테이블 → schema.sql → 패치)는 새 환경 재현 시험 때 최종 확인]`
