# CTF Foundry

시드 하나로 웹, 포렌식, 리버싱, 암호 운용 실습 20개를 만드는 로컬 학습 포털입니다. 각 ZIP에는 합성 자료, 한국어 안내, 결과별 제출 토큰 후보가 들어 있습니다. 과제를 풀 때 인터넷 연결이나 Docker가 필요하지 않습니다.

![CTF Foundry의 4개 트랙, 진도 레이더와 실습 카드](docs/overview.png)

## Windows에서 시작하기

Python 3.11 이상과 Node.js 22.12 이상을 권장합니다. 저장소 루트에서 PowerShell을 열고 실행하세요. 첫 실행 시 의존성 설치에 인터넷 연결이 필요합니다.

```powershell
.\start.ps1
```

[학습 포털](http://127.0.0.1:5106)에서 시작합니다. [API 문서](http://127.0.0.1:8107/docs)와 [실습 서버 상태](http://127.0.0.1:8108/api/health)도 확인할 수 있습니다. `Ctrl+C`를 누르면 이 창에서 시작한 세 서버가 종료됩니다. `.\start.ps1 -Smoke`는 빌드와 상태 점검, 로컬 풀이 검증을 거쳐 종료합니다.

1. **WEB-01**을 열고 **WEB 실습 열기**를 선택합니다. 주문표에서 조건을 만족하는 결과를 고른 뒤 **실습 확인**을 누릅니다. 정확한 결과를 확인한 후 **결과 제출**을 눌러야 진도에 반영됩니다.
2. 다른 트랙에서는 **ZIP 다운로드**로 해당 문제의 자료를 받습니다. `guide.txt`와 `field_notes.txt`가 안내하는 표와 바이트를 읽어 결과를 구합니다. 자료를 프로그램으로 실행할 필요가 없습니다.
3. 포털의 **결과 선택**에서 결과를 제출하거나, `exercise.json`에서 결과와 같은 `label` 옆의 `token`을 **토큰 입력**에 붙여 넣습니다. 한 문제를 다시 맞혀도 완료 수는 한 번만 올라갑니다.

## 과제 구성

각 트랙의 열은 01번부터 05번까지 순서대로 읽습니다. [카탈로그](challenges/catalog.json)에 제목, 상위 보안 범주, 난이도와 개념 안내를 담았습니다.

| 트랙 | 01 | 02 | 03 | 04 | 05 |
| --- | --- | --- | --- | --- | --- |
| WEB | SQL 매개변수와 주문표 | 소유자 확인 | 검증 보고서 판정 | 고정 템플릿 | 가상 문서함 |
| FORENSICS | 손상된 헤더 | PNG 청크와 CRC | 중첩 ZIP의 시각 | 로그의 세션과 시각 | PCAP 스트림 |
| REVERSING | 상태 전이표와 소스 | 아이콘 재배열 | 모형 스택 기록 | 재고 수지와 다항식 검산 | 모의 섹션·문자열 표 |
| CRYPTO | 논스 발급 상태 | 인증 암호화 정책 | OS 난수 사용 | 서명용 키 등록 정책 | 표준 HMAC 시험 벡터 |

카탈로그 제목은 설계서의 학습 주제를 따릅니다. 리버싱 트랙은 공개된 작업표와 실행할 수 없는 모형 파일을 읽습니다. 암호 트랙은 안전한 설정과 표준 API의 사용을 점검합니다. 키 복구, 인증 우회, 실제 제품의 라이선스 변경은 실습 범위에 포함하지 않습니다.

### 격리 구조

```mermaid
flowchart LR
  S[시드와 카탈로그] --> B[표준 라이브러리 빌더]
  B --> A[실습 ZIP 20개]
  B --> D[(SQLite WAL)]
  U[학습 포털 5106] --> P[검증 API 8107]
  P --> A
  P --> D
  U --> W[모의 실습 8108]
  W --> M[요청별 메모리 상태]
```

포털은 `local-player` 한 명의 진도를 저장합니다. 실습 서버는 정해진 WEB 과제와 선택지만 받습니다. 메모리 테이블, 검증 판정표, 가상 문서함에서 응답을 계산하며 포털 DB를 열지 않습니다. 서버는 `127.0.0.1`에만 바인딩합니다.

시드를 ASCII 십진 문자열로 표현해 HMAC-SHA256 키로 사용하고 문제 ID를 메시지로 사용합니다. 빌드 단계에서 앞 16바이트를 16진수로 표기합니다. DB에는 토큰과 제출값의 SHA-256 다이제스트만 저장하며 비교에 `hmac.compare_digest`를 사용합니다. 제출 한도는 두 입력 방식 합계 60초당 60건입니다. 초과 시 HTTP 429와 `Retry-After`를 반환합니다.

이 포털은 자체 학습용입니다. 시드, 후보 토큰과 참고 풀이가 공개되어 있어 실제 계정 인증이나 비공개 대회 채점에는 적합하지 않습니다.

## 시드 변경과 명령줄

최초 시드는 2026이며 범위는 0~2,147,483,647입니다. **같은 시드**로 다시 만들면 학습 진도가 유지되고 누락된 관리 파일이 복구됩니다. **다른 시드**로 바꾸면 해당 학습자의 제출 기록과 진도가 초기화됩니다. 화면에서는 한 번 더 확인합니다. 다시 시작하면 마지막 시드를 사용합니다. CLI에서 다른 시드를 명시하면 즉시 적용됩니다.

아래 명령은 저장소 루트에서 실행합니다. `verify-health`는 실행 중인 실습 서버도 확인합니다. 서버를 껐을 때는 `--local-only`를 붙여 파일과 DB만 검증하세요.

```powershell
$py = '.\backend\.venv\Scripts\python.exe'
& $py solve.py --all
& $py solve.py --id FOR-02
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -m app.cli build-all --seed 2026 --keep-current
& $py -m app.cli verify-health
```

`solve.py --all`은 ZIP 자료만 읽고 20개 문제의 풀이 가능 여부를 확인합니다. `--id FOR-02 --show-token`처럼 한 문제를 지정할 때만 토큰을 표시합니다. 자동으로 제출하지 않습니다. `verify-health`가 풀이 결과와 DB의 다이제스트까지 대조합니다. 현재 시드를 유지하면서 모든 진도와 제출 기록을 지우는 명령은 `python -m app.cli reset --yes`입니다.

분석 자료와 DB는 `challenges/artifacts/`와 `data/ctffoundry.db`에 저장합니다. 실행 전 `CTFFOUNDRY_ARTIFACT_DIR`과 `CTFFOUNDRY_DB_PATH`를 지정할 수 있습니다. 같은 이름의 미등록 파일이나 변경된 ZIP이 있으면 덮어쓰지 않습니다. 충돌한 파일은 내용을 확인한 뒤 별도로 보관하세요.

## API와 개발 검증

| 호출 | 용도 |
| --- | --- |
| `GET /api/health`, `GET /api/stats/progress` | 서버 연결, 현재 시드, 트랙별 진도 |
| `GET /api/challenges?track=WEB` | 트랙별 카드 |
| `GET /api/challenges/{id}`, `GET /api/challenges/{id}/artifact` | 안내·선택지와 ZIP |
| `POST /api/submissions` | `{"challenge_id":"WEB-01","token":"<conceptual_placeholder>"}` |
| `POST /api/challenges/{id}/select` | `label`로 선택한 결과 제출 |
| `POST /api/factory/rebuild` | `{"seed":2026}`으로 자료 생성 |
| `GET`, `POST /sandbox/{id}` | 별도 서버에서 WEB 실습 조회 및 `choice_id` 평가 |

`backend`의 활성 가상환경에서 `python -m pip install -r requirements.txt -r requirements-dev.txt` 후 `python -m pytest -q`를 실행합니다. uv에서는 `uv pip install -r requirements.txt -r requirements-dev.txt`도 사용할 수 있습니다. `frontend`에서는 `npm ci`, `npx tsc --noEmit`, `npm test -- --run`, `npm run build` 순으로 확인합니다.

운용 실습은 [Python 보안 난수](https://docs.python.org/3/library/secrets.html), [HMAC 비교 함수](https://docs.python.org/3/library/hmac.html), [인증 암호화 API](https://cryptography.io/en/latest/hazmat/primitives/aead/), [서명용 키와 패딩](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/rsa/) 문서를 참고할 수 있습니다. 수치 조건은 과제에 제시된 가상 기관의 정책입니다.

[설계서](DESIGN.md) · [감사 결과](AUDIT_REPORT.md) · [MIT 라이선스](LICENSE)
