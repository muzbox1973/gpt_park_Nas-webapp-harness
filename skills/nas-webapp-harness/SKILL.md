---
name: nas-webapp-harness
description: 지침과 제공 데이터(엑셀·양식·문서)를 받아 work_review(팀별 주요 이슈 현황) 방식의 사내 업무 웹앱 — 빌드 없는 HTML/JS 화면 + PHP 단일 API + JSON 파일 저장 + 같은 규약의 Python 개발 서버 — 을 어떤 업무 목적이든 구성하고, 시놀로지 NAS 에 Docker 없이 Web Station 웹 폴더 방식으로 배포할 ZIP 까지 만드는 5-에이전트 하네스. "사내 NAS 웹앱", "work_review 처럼", "이 엑셀로 사내 앱", "NAS 에 올릴 웹앱", "시놀로지 웹 배포 앱", "사내 관리 앱 만들어줘" 요청이나 기존 NAS 웹앱 기능 추가·수정에 사용한다.
---

# 사내 NAS 웹앱 하네스 (nas-webapp-harness)

지침 + 제공 데이터 → **명세(승인) → 서버·화면 구현 → 독립 검증 → 테스트 ZIP → (사람 테스트) → 운영 ZIP**

이 폴더 구성
```
nas-webapp-harness/
├── SKILL.md                         ← 지금 문서 (오케스트레이터)
├── agents/                          5개 에이전트 지침 (Claude Code 서브에이전트 형식)
│   ├── spec-architect-agent.md      명세·설계
│   ├── backend-agent.md             서버 (PHP + Python 동등)
│   ├── frontend-agent.md            화면 (빌드 없는 HTML/JS)
│   ├── qa-reviewer-agent.md         독립 검증 (코드 수정 안 함)
│   └── packager-agent.md            NAS 배포 묶음 (업로드는 사람)
├── reference/
│   ├── architecture.md              표준 아키텍처 · 필수 규칙 R1~R30 · 확장 방법 · work_review 재사용 모듈
│   ├── spec-schema.md               app-spec.md 양식 · schema.json 필드 type · 엑셀 → 스키마 요령 · 질문 은행
│   └── nas-deploy.md                시놀로지 배포 순서 · Web Station 설정 · 자주 나는 문제
├── templates/starter/               ★ 바로 동작하는 시작 골격 (schema.json 만 바꿔도 CRUD 앱 + 휴대폰 전용 화면)
├── tools/
│   ├── parity_test.py               PHP ↔ Python 동등성 시나리오 테스트 (37단계)
│   ├── static_checks.py             아키텍처 규칙 정적 점검 (휴대폰 규칙 포함)
│   └── mobile_check.py              휴대폰 화면 점검 (iPhone · Android 에뮬레이션 + PC 회귀, 스크린샷)
├── checks/verification-checklist.md 검증 항목 A~F(F = 휴대폰) · 가드레일
├── checks/error-recovery.md         승인 지점 ①②③ · 오류 복구표 · 중지 보고 양식
└── tests/test-plan.md               실행한 검증 기록 · 정상/정보부족/오류주입 케이스
```
아래에서 `<H>` = 이 하네스 폴더, `<A>` = 만들 앱 폴더.

## 왜 에이전트 5개인가

| 판단 기준 | 해당 여부 |
|---|---|
| 서로 다른 전문성 | 업무 분석(엑셀·양식 해석) / PHP·Python 동등 서버 / 빌드 없는 화면 / NAS 배포 — 실수 유형이 다름 |
| 병렬 처리 | 명세의 액션 계약이 확정되면 서버 · 화면을 동시에 진행 가능 |
| 독립 검토 | 권한 우회 · 비밀번호 노출 · 운영 데이터 덮어쓰기는 작성자 스스로 놓치기 쉬움 → 별도 검증자 |

작은 수정(필드 1~2개 추가, 문구 변경)은 팀을 다 돌리지 않는다 → **6. 간단 수정 모드**.

## 1. 전체 흐름

```
 사용자 지침 + 제공 데이터
          │
          ▼
 ┌─────────────────┐   spec/app-spec.md · api/schema.json
 │ ① 명세·설계      │──────────────────────────────┐
 └─────────────────┘                              │
          │  ◆ 승인 ① (사람: 명세 확정)              │
          ▼                                        ▼
 ┌─────────────────┐  액션 계약(spec 6절)  ┌─────────────────┐
 │ ② 서버          │ ◀───────────────────▶ │ ③ 화면          │   계약이 확정돼 있으면 병렬,
 │ app.php+dev_server│  backend-notes.md     │ app/*.js·manual │   아니면 서버 → 화면 순차
 └─────────────────┘                       └─────────────────┘
          └──────────────┬──────────────────────────┘
                         ▼
               ┌─────────────────┐  spec/qa-report.md (통과/조건부/불합격)
               │ ④ 독립 검증 QA   │── 불합격 → 결함별 ②/③ 로 반환 (같은 결함 2회 → 사람)
               └─────────────────┘
                         │  ◆ 승인 ② (사람: 판정 수용)
                         ▼
               ┌─────────────────┐  dist/<slug>_TEST_NAS_*.zip
               │ ⑤ 배포(테스트)   │
               └─────────────────┘
                         │  사람: 테스트 NAS 업로드 · 사용 → 피드백(있으면 ①~④ 부분 반복)
                         │  ◆ 승인 ③ (사람: 운영 배포)
                         ▼
               ┌─────────────────┐  dist/<slug>_NAS_업데이트/최초설치_*.zip + 안내
               │ ⑤ 배포(운영)     │──▶ 사람: 운영 NAS 업로드
               └─────────────────┘
```

| 단계 | 에이전트 | 입력 | 출력 | 다음으로 넘기는 조건 |
|---|---|---|---|---|
| 0 | 오케스트레이터 | 사용자 요청 | 작업 폴더 `<A>` (골격 복사) | 대상 업무가 정해짐 |
| ① | spec-architect | 지침 · 제공 데이터 · 골격 | `spec/app-spec.md` · `api/schema.json` | static_checks schema 오류 0 + **사람 승인 ①** |
| ② | backend | 승인 명세 | `api/app.php` · `dev_server.py` · `spec/backend-notes.md` | parity · static 통과 |
| ③ | frontend | 승인 명세 · backend-notes | `index.html` · `app/*.js` · `manual.html` · `README.md` · `spec/frontend-notes.md` | 화면 시나리오 확인 |
| ④ | qa-reviewer | `<A>` 전체 · 명세 · 노트 | `spec/qa-report.md` | 판정 + **사람 승인 ②** |
| ⑤ | packager | QA 통과 · `api/_admin.php`(사람이 생성) | 테스트 ZIP → (승인 ③) → 운영 ZIP · 배포 안내 | ZIP 자체 점검 통과 |

## 2. 단계별 실행 방법

### 0단계 — 입력 확인 · 작업 폴더
1. 요청에서 확인: 무엇을 관리하는 앱인지 / 누가 쓰는지 / 제공 데이터(파일) / **신규인지 기존 앱 수정인지**
   - 없는 것만 한 번에 최대 4개 질문 (`reference/spec-schema.md` 4절). 사람이 자리에 없으면 무난한 값으로 정하고 `[가정]` 기록
2. 신규: `<H>/templates/starter/` 를 `<A>` (예: `<작업 폴더>/<slug>/`) 로 복사, `spec/` 폴더 생성. **골격의 `README.md`·`manual.html` 자리표시는 ③에서 채운다**
3. 기존 앱 수정(예: work_review): 그 폴더가 `<A>`. 골격과 구조가 다르면 architecture.md 규칙을 기준으로 판단하고 **기존 data 형식 호환**을 최우선
4. 진행 상황을 작업 목록(Task)으로 만든다: ① 명세 ② 서버 ③ 화면 ④ QA ⑤ 테스트 ZIP ⑥ 운영 ZIP

### ①~⑤ — 에이전트 호출
- Claude Code 에서: `Agent` 도구로 각 단계를 서브에이전트로 실행하고, 프롬프트에 **해당 `agents/*-agent.md` 전문 + `<A>` 경로 + 이전 단계 산출물 경로**를 넣는다.
  (또는 `agents/*.md` 를 `.claude/agents/` 에 복사하면 이름으로 호출 가능 — frontmatter `name · description · tools` 형식)
- 한 세션에서 직접 수행할 때도 **④ QA 는 반드시 별도 서브에이전트**(작성 맥락을 모르는 상태)로 실행한다.
- ② ③ 병렬 조건: app-spec 6절(앱 고유 액션의 입력 · 결과 · 권한)이 비어 있지 않고 승인됨. 앱 고유 액션이 없으면(골격 범용 기능만) ②는 생략 가능 — 이때도 parity_test 는 실행
- 각 단계 종료 시 오케스트레이터가 확인: 산출물 파일 존재 · 노트의 검증 결과가 "실행한 결과"인지(명령과 출력이 있는지)

### 사람에게 보여 줄 때
- 승인 ①: 컬렉션 · 필드 수 · 권한 요약 표 · 추가 화면 · **휴대폰 사용 · 하단 탭 3개** · `[가정]` 목록 · slug/주소 — 한 화면 분량
- 승인 ②: 판정 · 결함(상/중) · 미검증 항목
- 테스트 ZIP 전달: 어느 파일을 · `/volume1/web/` 에 · 권한 명령 3줄 · 확인 주소 3개 (`nas-deploy.md` D2~D4) · **휴대폰 실기기 확인 요청(iPhone · 안드로이드 각 1대)**
- 승인 ③ 후: 처음이면 최초설치 ZIP, 이후는 **업데이트 ZIP 만**

## 3. 사람만 하는 일 (에이전트가 대신하지 않음)
- 관리자 비밀번호: `python set_admin_password.py` (해시만 `api/_admin.php` 에 저장 — 비밀번호를 채팅으로 받지 않는다)
- NAS 업로드 · SSH 권한 · check.php 삭제 · 운영 data 복구
- 승인 ① ② ③, 개인정보 필드 · 운영 data 형식 변경 · 표준 밖 기술 결정

## 4. 검증
- 자동: `python <H>/tools/static_checks.py <A>` (오류 0) · `python <H>/tools/parity_test.py <A>` (통과) · `python <H>/tools/mobile_check.py <A>` (통과) · `php -l` · `node --check`
- 체크리스트: `checks/verification-checklist.md` A~F — 각 항목 ✅/❌/⚠️미검증 + 근거
- **휴대폰은 기본 대상**이다. 명세 5-1 에 "PC 전용"이라고 명시된 앱만 휴대폰 점검(F2~F5)을 생략할 수 있고, 그래도 휴대폰 화면 골격은 지우지 않는다(접속 시 깨지지 않게)
- 실행하지 않은 검증은 "통과"라고 하지 않는다. php CLI · 브라우저가 없으면 ⚠️미검증으로 두고 테스트 NAS 확인을 조건으로 건다

## 5. 오류 · 반복 실패
`checks/error-recovery.md` 의 복구표를 따른다. 같은 문제로 2회 실패하면 멈추고 중지 보고 양식으로 사람에게 알린다.

## 6. 간단 수정 모드 (기존 앱 · 작은 변경)
조건: 필드 추가/옵션 변경/문구/화면 일부 — 서버 데이터 형식이 깨지지 않는 변경
1. app-spec 에 변경 항목만 추가(버전 +0.1) → 사람에게 한 줄 확인
2. 한 에이전트가 schema · 서버(양쪽) · 화면 수정
3. static_checks · parity_test → **QA 서브에이전트로 해당 항목만 재검증**
4. 업데이트 ZIP (data 없음) — 운영 반영은 사람

## 7. 산출물 (앱 폴더 `<A>`)
```
<A>/ index.html · manual.html · app/ · api/(app.php · schema.json · check.php · _admin.php*) · data/(git 제외)
     dev_server.py · build_nas_zip.py · make_demo_data.py · set_admin_password.py · 앱실행*.bat
     시놀로지_설치방법.txt · README.md · .htaccess · .user.ini · .gitignore
     spec/ app-spec.md · backend-notes.md · frontend-notes.md · qa-report.md · mobile_shots/(휴대폰 스크린샷)
     dist/ <slug>_TEST_NAS_*.zip · <slug>_NAS_업데이트_*.zip · <slug>_NAS_최초설치_*.zip
* _admin.php 는 사람이 set_admin_password.py 로 생성
```

## 8. 금지
- 승인 ① 전 구현, 승인 ③ 전 운영 ZIP 안내
- Docker · DB · 빌드 도구 도입(사람 결정 없이), NAS 직접 조작
- 비밀번호 평문(코드 · 문서 · 채팅 · ZIP), 실제 개인정보가 든 가상 데이터
- PHP 와 Python 중 한쪽만 수정, 실행하지 않은 검증의 통과 보고
