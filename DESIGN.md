# 06. CTF Foundry 설계서 (`ctf-foundry`)

로컬 Windows 환경에서 호스트 보안을 유지하며 결정론적 시드 기반 보안 학습 챌린지 아티팩트를 빌드하고, CTFd 스타일 웹 포털로 진척도를 관리하는 교육용 워게임 팩토리 설계서다.

---

## Section 1. Domain Research & Standards

### 1.1 안전 샌드박스 교육 아키텍처
로컬 학습 포털은 호스트 OS 명령 실행이나 실제 위험 컨텍스트를 노출하지 않는다.
- 모든 웹 계열 실습은 OS 쉘이나 템플릿 엔진 `eval` 대신 제한된 인메모리 상태 머신 및 전용 모의 파서 내부에서만 동작한다.
- 아티팩트 생성기(`build.py`)는 시드(`seed`)와 HMAC 기반 파생 토큰으로 각 문제 인스턴스의 고유 검증 토큰을 결정론적으로 생성하며, 정적 정답표나 실제 익스플로잇 입력은 저장소에 하드코딩하지 않는다.

### 1.2 상위 보안 학습 분류 (3대 상위 범주)
20개 학습 모듈은 아래 3개 상위 개념 범주로 통합 정리한다.
1. **Input & Access Control Boundaries**: 입력 검증 경계, 인증/권한 분리, 안전한 파싱 설계 원리.
2. **Data Integrity & Forensic Analysis**: 파일 구조 헤더, 메타데이터 보존, 로그 및 아카이브 무결성 조사 원리.
3. **Logic, Binary & Cryptographic Guarantees**: 프로그램 제어 흐름 분석, 상태 불변식, 키 관리 및 암호 운용 모드 안전성 원리.

---

## Section 2. System Architecture & Directory Tree

```mermaid
flowchart LR
    subgraph Factory["Challenge Factory (Seeded Builder)"]
        Manifest["20 Challenge Specs (Web/For/Rev/Cry)"]
        Builder["Deterministic Artifact Builder"]
        Sandbox["Isolated Mock Service (:8108)"]
    end

    subgraph Portal["CTFd-Style Portal Backend (:8107)"]
        Auth["Local Learner Session"]
        Verify["Token Verifier & Progress Tracker"]
        DB[("SQLite WAL: data/ctffoundry.db")]
    end

    subgraph Frontend["React + Vite Portal (:5106)"]
        Board["Challenge Grid & Category Filters"]
        Detail["Artifact Download & Verification Drawer"]
        Radar["Category Completion Radar Chart"]
    end

    Manifest --> Builder --> Sandbox
    Builder --> DB
    Verify --> DB
    DB --> Board & Detail & Radar
```

### 디렉터리 구조

```text
ctf-foundry/
├── DESIGN.md
├── README.md
├── LICENSE
├── AUDIT_REPORT.md
├── .gitignore
├── .gitattributes
├── .env.example
├── start.ps1
├── .github/workflows/ci.yml
├── challenges/
│   ├── catalog.json                 # 20개 모듈 메타데이터 매니페스트
│   └── artifacts/                   # 시드 빌드 시 생성되는 배포 아티팩트
├── backend/
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py                  # 포털 FastAPI (:8107)
│   │   ├── sandbox_app.py           # 격리 모의 실습 FastAPI (:8108)
│   │   ├── database.py              # SQLite WAL 스키마
│   │   ├── models.py                # Pydantic v2 스키마
│   │   ├── token_factory.py         # 시드 기반 HMAC 토큰 생성 및 상수시간 검증
│   │   ├── artifact_builder.py      # 20개 모듈 오프라인 아티팩트 빌드 파이프라인
│   │   ├── cli.py                   # build-all, verify-health, reset CLI
│   │   └── routers/
│   │       ├── challenges.py
│   │       ├── submissions.py
│   │       └── stats.py
│   └── tests/
│       ├── test_token_factory.py
│       ├── test_artifact_builder.py
│       ├── test_sandbox_isolation.py
│       └── test_portal_api.py
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts
    └── src/
        ├── App.tsx
        ├── types/ctf.ts
        ├── api/client.ts
        ├── components/
        │   ├── ChallengeGrid.tsx
        │   ├── ChallengeDrawer.tsx
        │   ├── CategoryRadarChart.tsx
        │   └── ProgressSummaryBar.tsx
        └── __tests__/
            └── ChallengeGrid.test.tsx
```

---

## Section 3. Data Models & Persistence Schema

### 3.1 SQLite DDL (`backend/app/database.py`)

```sql
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS challenges (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    track TEXT NOT NULL CHECK (track IN ('WEB', 'FORENSICS', 'REVERSING', 'CRYPTO')),
    security_domain TEXT NOT NULL CHECK (security_domain IN (
        'Input & Access Control Boundaries',
        'Data Integrity & Forensic Analysis',
        'Logic, Binary & Cryptographic Guarantees'
    )),
    tier TEXT NOT NULL CHECK (tier IN ('INTRO', 'INTERMEDIATE', 'ADVANCED')),
    summary TEXT NOT NULL,
    artifact_filename TEXT,
    sandbox_route TEXT,
    token_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    challenge_id TEXT NOT NULL REFERENCES challenges(id) ON DELETE CASCADE,
    learner_name TEXT NOT NULL DEFAULT 'local-player',
    submitted_hash TEXT NOT NULL,
    is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    submitted_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS learner_progress (
    challenge_id TEXT PRIMARY KEY REFERENCES challenges(id) ON DELETE CASCADE,
    completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
    guidance_viewed INTEGER NOT NULL DEFAULT 0,
    completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_submissions_chal ON submissions(challenge_id, submitted_at DESC);
```

### 3.2 핵심 TypeScript 인터페이스 (`frontend/src/types/ctf.ts`)

```typescript
export type ChallengeTrack = "WEB" | "FORENSICS" | "REVERSING" | "CRYPTO";

export interface ChallengeCard {
  id: string;
  title: string;
  track: ChallengeTrack;
  security_domain: string;
  tier: "INTRO" | "INTERMEDIATE" | "ADVANCED";
  summary: string;
  artifact_filename: string | null;
  sandbox_route: string | null;
  completed: boolean;
}

export interface SubmissionRequest {
  challenge_id: string;
  token: string; // e.g. "<conceptual_placeholder>"
}

export interface SubmissionResponse {
  challenge_id: string;
  accepted: boolean;
  message: string;
}
```

---

## Section 4. Core Algorithms, Math & Domain Rules

### 4.1 결정론적 토큰 파생 및 검증 (`token_factory.py`)
- 각 챌린지의 검증 토큰은 `HMAC-SHA256(master_seed_bytes, challenge_id.encode())`의 앞 16바이트를 포맷팅해 빌드 시점에만 생성하고, DB에는 토큰 평문 대신 `SHA-256` 다이제스트만 저장한다.
- 제출 검증은 `hmac.compare_digest` 상수시간 비교로 수행하며, API 명세 및 샘플 문서에서는 토큰 값을 `<conceptual_placeholder>`로 표기한다.

### 4.2 20개 학습 챌린지 개념 설계 카탈로그
각 모듈은 2~3문장 수준의 핵심 보안 원리와 안전한 로컬 시뮬레이션 빌드 구조를 정의한다. 정답 키, 구체적 익스플로잇 입력, 점수 산정 루브릭은 의도적으로 분리해 설계서에 포함하지 않는다.

| ID | 트랙 | 제목 | 상위 보안 범주 | 개념적 보안 메커니즘 요약 (2문장) |
| :--- | :--- | :--- | :--- | :--- |
| `WEB-01` | `WEB` | 파라미터 바인딩 경계 | Input & Access Control Boundaries | 문자열 결합 조회가 질의 의도를 왜곡하는 원리를 격리된 읽기 전용 SQLite 모의 테이블로 설명한다. 파라미터 바인딩이 데이터와 구문을 어떻게 분리하는지 확인한다. |
| `WEB-02` | `WEB` | 객체 참조 인가 분리 | Input & Access Control Boundaries | 식별자 기반 자원 조회 시 소유권 검증이 누락되면 타 세션 데이터에 노출되는 구조를 보여준다. 서버 측 세션 소유자 일치 검사의 필요성을 다룬다. |
| `WEB-03` | `WEB` | 서명 토큰 검증 일관성 | Input & Access Control Boundaries | 무상태 인증 토큰에서 알고리즘 화이트리스트와 서명 검증을 엄격히 강제해야 하는 이유를 설명한다. 헤더 신뢰에 의존할 때 발생하는 무결성 약점을 개념적으로 다룬다. |
| `WEB-04` | `WEB` | 템플릿 표현식 격리 | Input & Access Control Boundaries | 사용자 입력을 템플릿 원본으로 직접 렌더링할 때 발생하는 컨텍스트 경계 붕괴를 제한된 모의 렌더러로 설명한다. 자동 이스케이프와 고정 템플릿 분리 원칙을 다룬다. |
| `WEB-05` | `WEB` | 경로 정규화 및 화이트리스트 | Input & Access Control Boundaries | 상대 경로 표현이 파일 조회 범위를 이탈시키는 원리를 가상 파일시스템 딕셔너리에서 재현한다. 정규화 경로와 기준 루트 포함 여부 검사의 중요성을 설명한다. |
| `FOR-01` | `FORENSICS` | 파일 시그니처 헤더 복구 | Data Integrity & Forensic Analysis | 확장자와 실제 매직 바이트가 불일치하거나 헤더가 손상된 파일의 구조를 식별하는 원리를 다룬다. 바이너리 오프셋 기반 파일 형식 판별 방법을 학습한다. |
| `FOR-02` | `FORENSICS` | PNG 청크 및 메타데이터 검사 | Data Integrity & Forensic Analysis | 이미지 컨테이너 내부 보조 텍스트 청크와 CRC 무결성 구조를 파싱하는 기법을 설명한다. 시각적으로 보이지 않는 메타데이터 노출 위험을 확인한다. |
| `FOR-03` | `FORENSICS` | 다중 계층 아카이브 타임라인 | Data Integrity & Forensic Analysis | 중첩 압축 파일의 디렉터리 엔트리와 수정 시각 메타데이터를 추적해 변경 이력을 복원한다. 아카이브 해제 시 경로 이탈 및 압축 폭탄 방어 개념을 함께 다룬다. |
| `FOR-04` | `FORENSICS` | 웹 액세스 로그 이상 상관분석 | Data Integrity & Forensic Analysis | 정상 요청 사이에 섞인 비정상 상태 코드와 사용자 에이전트 흐름을 시간순으로 필터링한다. 로그 타임스탬프 정규화와 세션 추적 절차를 설명한다. |
| `FOR-05` | `FORENSICS` | 모의 패킷 캡처 스트림 재조립 | Data Integrity & Forensic Analysis | 소규모 PCAP 캡처에서 TCP 시퀀스 순서에 따라 분산된 애플리케이션 페이로드를 재구성한다. 평문 프로토콜이 네트워크 도청에 취약한 구조적 이유를 확인한다. |
| `REV-01` | `REVERSING` | 상태 머신 검증 흐름 분석 | Logic, Binary & Cryptographic Guarantees | 조건 분기와 상태 전이 테이블로 구성된 Python 바이트코드/소스의 논리 제약을 정적으로 해석한다. 제어 흐름 그래프를 통해 입력 검증 구조를 이해한다. |
| `REV-02` | `REVERSING` | 순열 및 치환 역변환 원리 | Logic, Binary & Cryptographic Guarantees | 가역적 바이트 치환과 인덱스 순열이 데이터를 변환하는 수학적 성질을 분석한다. 단순 난독화가 암호학적 기밀성을 대체할 수 없는 이유를 설명한다. |
| `REV-03` | `REVERSING` | 가상 명령어 인터프리터 해독 | Logic, Binary & Cryptographic Guarantees | 소형 스택 기반 가상 머신의 옵코드 표와 레지스터 변화 규칙을 정적 분석한다. 커스텀 바이트코드가 동작 의미를 어떻게 추상화하는지 확인한다. |
| `REV-04` | `REVERSING` | 라이선스 체크섬 불변식 | Logic, Binary & Cryptographic Guarantees | 다항식 체크섬과 자리수 제약이 결합된 검증 루틴의 구조적 성질을 해석한다. 클라이언트 측 검증만으로 무결성을 보장할 수 없는 설계 한계를 다룬다. |
| `REV-05` | `REVERSING` | ELF/PE 구조 메타데이터 분석 | Logic, Binary & Cryptographic Guarantees | 모의 실행 파일 섹션 테이블과 문자열 테이블 오프셋을 안전하게 정적 파싱한다. 실행 없이 바이너리 구조를 판독하는 정적 분석 기본 원리를 학습한다. |
| `CRY-01` | `CRYPTO` | 스트림 키 재사용 위험 | Logic, Binary & Cryptographic Guarantees | 동일 키스트림을 두 평문에 재사용할 때 기밀성이 무너지는 대수적 성질을 설명한다. 일회성 논스(Nonce) 고유성 보장의 중요성을 다룬다. |
| `CRY-02` | `CRYPTO` | 블록 암호 모드 패턴 보존 | Logic, Binary & Cryptographic Guarantees | 초기화 벡터 없이 독립 블록을 암호화하는 모드가 동일 평문 블록 구조를 그대로 노출하는 원리를 보여준다. 인증 암호화(AEAD) 선택 기준을 설명한다. |
| `CRY-03` | `CRYPTO` | 약한 의사난수 시드 예측 | Logic, Binary & Cryptographic Guarantees | 암호학적으로 안전하지 않은 PRNG가 작은 시드 공간에서 재현 가능함을 설명한다. 보안 토큰 생성에 OS 엔트로피 기반 CSPRNG가 필수인 이유를 다룬다. |
| `CRY-04` | `CRYPTO` | 공개키 소인수 선택 결함 | Logic, Binary & Cryptographic Guarantees | 공개키 생성 시 소수 간격이 지나치게 가깝거나 지수가 부적절할 때 안전성이 저하되는 원리를 개념적으로 설명한다. 표준 패딩과 키 길이 검증의 역할을 확인한다. |
| `CRY-05` | `CRYPTO` | 해시 길이 확장 및 MAC 분리 | Logic, Binary & Cryptographic Guarantees | 단순 접두사 해시 인증과 표준 HMAC 구조의 구조적 차이를 비교한다. 메시지 무결성 검증에서 표준 HMAC 또는 AEAD를 사용해야 하는 이유를 설명한다. |

---

## Section 5. API / CLI / MCP Interface Contract

### 5.1 포털 REST API (`http://127.0.0.1:8107`)

| Method | Endpoint | 요청 | 응답 | 에러 |
| :--- | :--- | :--- | :--- | :---: |
| `GET` | `/api/health` | 없음 | `{"status":"ok","challenges_loaded":20,"sandbox_reachable":true}` | `500` |
| `GET` | `/api/challenges` | `?track=WEB` | `{"items":[ChallengeCard]}` | `422` |
| `GET` | `/api/challenges/{id}` | Path `id: str` | `{"challenge":ChallengeCard,"concept_guide":"..."}` | `404` |
| `GET` | `/api/challenges/{id}/artifact` | Path `id: str` | 생성된 아티팩트 바이너리 다운로드 | `404` |
| `POST` | `/api/submissions` | `{"challenge_id":"WEB-01","token":"<conceptual_placeholder>"}` | `{"challenge_id":"WEB-01","accepted":false,"message":"checked"}` | `404`, `422` |
| `GET` | `/api/stats/progress` | 없음 | `{"total":20,"completed":0,"by_track":{"WEB":0,"FORENSICS":0,"REVERSING":0,"CRYPTO":0}}` | `500` |
| `POST` | `/api/factory/rebuild` | `{"seed":2026}` | `{"rebuilt":20,"seed":2026}` | `422` |

### 5.2 CLI (`python -m app.cli`)
- `build-all --seed 2026`: 20개 모듈의 아티팩트와 해시 다이제스트를 시드 기반으로 생성.
- `verify-health`: 20개 아티팩트 존재 여부, DB 무결성, 격리 샌드박스 엔드포인트 헬스 체크.

---

## Section 6. Synthetic Seed / Offline Fallback Spec

- `artifact_builder.py`는 외부 네트워크나 Docker 없이 로컬 파이썬 표준 라이브러리만으로 20개 모듈의 교육용 아티팩트(손상 헤더 모의 파일, PNG 텍스트 청크, 중첩 ZIP, 액세스 로그, 미니 PCAP, 모의 바이트코드 등)와 격리 샌드박스 데이터를 즉시 생성한다.
- 모든 시드 재빌드는 멱등적이며 이전 아티팩트 디렉터리를 깨끗이 교체한다.

---

## Section 7. UI/UX & Visual Design Spec

- **컬러 팔레트 (Foundry Terminal Graphite)**:
  - Background: `#0A0E14`, Surface: `#111822`, Border: `#233044`
  - Web Cyan: `#38BDF8`, Forensics Emerald: `#34D399`, Reversing Amber: `#F59E0B`, Crypto Violet: `#A78BFA`
  - Text Primary: `#F1F5F9`, Text Secondary: `#94A3B8`
- **화면 구성**: 상단 트랙 필터 탭(`ALL`/`WEB`/`FORENSICS`/`REVERSING`/`CRYPTO`) + 좌측 4축 트랙 완료율 레이더 차트 및 시드 리빌드 컨트롤 + 중앙 20개 챌린지 카드 그리드 + 우측 상세 드로어(개념 가이드, 아티팩트 다운로드, 검증 토큰 입력창).

---

## Section 8. Security & Edge-Case Hardening

1. **호스트 무영향 격리**: 샌드박스 서버(`:8108`)는 `127.0.0.1`에만 바인딩하고, 실제 `subprocess`, `os.system`, `eval`, `exec`, 호스트 파일시스템 쓰기를 일절 호출하지 않는다.
2. **제출 속도 제한 및 상수시간 비교**: 토큰 검증은 `hmac.compare_digest`를 사용하며, 단시간 반복 제출(분당 60회 초과)은 `429`로 제한한다.
3. **아티팩트 경로 보호**: 다운로드 엔드포인트는 `challenges/artifacts/` 하위의 등록된 파일명 화이트리스트만 서빙한다.

---

## Section 9. Verification & Adversarial Audit Plan

- **필수 `pytest` 테스트 (14건 이상)**:
  1. 시드 기반 결정론적 토큰 파생 일관성 및 시드 변경 시 해시 변경 확인.
  2. 20개 모듈 아티팩트 빌드 완결성(파일 생성, 비어있지 않음, DB 20건 등록).
  3. 포털 제출 API 정상/오류 토큰 검증 및 상수시간 비교 경로 확인.
  4. 격리 샌드박스(`:8108`) 호스트 무영향 테스트(경로 이탈/과대 입력 4xx 방어).
  5. 트랙별 진척도 통계 API 및 시드 리빌드 멱등성 확인.
- **필수 `vitest` 테스트 (4건 이상)**:
  6. 20개 챌린지 카드 렌더링, 트랙 필터링, `CategoryRadarChart` 마운트, 드로어 제출 피드백 확인.
- **런타임 스모크 & 감사**: 포트 `8107`/`8108`/`5106` 기동 후 `/api/health`, `/api/challenges`, `/api/stats/progress` 200 응답 확인 및 포트 정리.

---

## Section 10. One-Click Run (`start.ps1`) & GitHub Repo Metadata

- **GitHub Description**: `Local seeded security challenge factory and CTFd-style learning portal with isolated mock sandboxes and deterministic artifact generation.`
- **Topics**: `security-education`, `ctf-portal`, `fastapi`, `react`, `typescript`, `sqlite`, `sandbox`
- **README 구성**: 격리 교육 아키텍처 개요, 4개 트랙 20개 학습 모듈 요약, 원클릭 실행법(`.\start.ps1`), 시드 리빌드 가이드.
- **`start.ps1` 흐름**: UTF-8 헤더 -> 포트(`8107`, `8108`, `5106`) 정리 -> `.venv` 설치 -> `python -m app.cli build-all --seed 2026` -> 포털(`8107`), 샌드박스(`8108`), 프론트(`5106`) 기동 및 종료 정리.
