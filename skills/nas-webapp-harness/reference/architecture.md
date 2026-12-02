# 표준 아키텍처 — 사내 NAS 웹앱 (work_review 방식)

기준 구현: work_review (팀별 주요 이슈 현황 — 하네스 작성자의 사내 앱). **선택 참고 자료**이며, 없으면 `templates/starter/` 골격과 이 문서만으로 진행한다. 아래에서 `work_review/…` 로 적힌 모듈은 그 앱이 있을 때만 가져온다
시작 골격: `templates/starter/` — 이 규칙을 모두 지키는, 실제로 동작하는 범용 앱(업무 요청 관리 예시)

---

## 1. 한 장 요약

```
[사용자 PC 브라우저]                        [시놀로지 NAS — Web Station(Apache 2.4) + PHP 8.x]
 index.html + app/*.js  ──fetch JSON──▶   /volume1/web/<slug>/api/app.php  ──flock──▶  data/*.json
 (빌드 없음 · CDN 라이브러리)               (단일 API · 오류도 HTTP 200)                (DB 없음 · 자동 백업)

[개발 PC]  dev_server.py (Python 표준 라이브러리만) — api/app.php 와 같은 규약 · 같은 data 형식
           build_nas_zip.py → dist/<slug>_NAS_업데이트_*.zip (data 없음) + _최초설치_*.zip (빈 data)
```

- **Docker 를 쓰지 않는다.** NAS 에 파일만 올리는 웹 방식. 서버 코드는 PHP 한 파일.
- **화면·데이터 정의는 `api/schema.json` 한 곳.** PHP · Python · 화면이 같은 파일을 읽는다.
- **로컬에서 만든 `data/` 를 그대로 NAS 로 옮길 수 있다.** (두 서버의 데이터 형식이 같기 때문)

## 2. 반드시 지킬 규칙 (위반 시 실제로 장애가 났거나 날 수 있는 것)

| # | 규칙 | 이유 | 골격 위치 · 점검 |
|---|---|---|---|
| R1 | API 응답은 **오류도 HTTP 200** + `{ok:false, code, error}` | 시놀로지 nginx 가 4xx/5xx 본문을 자체 오류 페이지로 바꿔치기 → 화면이 오류 원인을 못 읽음 | `fail()` · static_checks |
| R2 | 치명적 오류도 JSON (`register_shutdown_function`) · `display_errors 0` | PHP 오류 HTML 이 섞이면 화면이 "서버 응답 오류"만 표시 | app.php 상단 |
| R3 | **요청 처리부는 파일 맨 끝**, 모든 함수 정의는 그 위 | 일부 PHP/opcache 환경에서 뒤에 정의된 함수를 못 찾음 | static_checks |
| R4 | 파일 쓰기는 `withFile()` — `flock` 잠금 → 읽기 → 백업 → 수정 → 쓰기 | 동시 저장 시 데이터 유실 방지, 저장마다 이전본 백업(30개) | app.php / dev_server.py `with_file` |
| R5 | 이슈 같은 **레코드 수정은 `updatedAt` 낙관적 잠금**(불일치 409), 메모·진행사항은 **추가 방식** | 두 사람이 동시에 고쳐도 덮어쓰지 않음 | `saveRecord` · `addNote` |
| R6 | `data/` 직접 접근 차단 `.htaccess`, 없으면 API 가 자동 생성 | 업데이트 ZIP 에는 data 폴더가 없음 | app.php 처리부 |
| R7 | `_auth.php` 첫 줄 `<?php exit; ?>` + JSON | 웹으로 열어도 내용이 나오지 않음 | `authJson()` |
| R8 | 비밀번호는 **PBKDF2-SHA256(100,000회) 해시만** 저장. 관리자 비밀번호는 `set_admin_password.py` → `api/_admin.php`(해시) | 코드·문서·저장소에 평문 금지 (work_review 는 평문 상수였음 → 개선) | static_checks |
| R9 | 토큰 = HMAC-SHA256 서명(비밀키는 `_auth.php` 자동 생성). 자동 접속 토큰에는 **비밀번호 지문** | 비밀번호를 바꾸면 저장된 자동 접속이 모두 무효화 | `makeToken` · `pwFp` · `adminFp` |
| R10 | 권한 판단은 **서버**에서. 화면 숨김은 편의일 뿐 | 팀 사용자는 자기 팀으로만 등록, 등록팀 변경은 관리자만 | `actSaveRecord` |
| R11 | 쓰기 동작은 결과에 `_audit` 를 실어 보내면 처리부가 떼어 내 `audit.json` 에 기록 (삭제는 `snap` 에 전체 내용) | 누가 무엇을 바꿨는지 · 삭제 내용 복구 참고 | `respond()` |
| R12 | 첨부: 실행 파일 확장자 차단, 저장명 `날짜_시각_난수_원본`, **다운로드는 API 경유**(`basename` 으로 경로 조작 차단) | 업로드한 .php 실행 · `../` 경로 탈출 방지 | `actUpload` · `doDownload` |
| R13 | `.htaccess` 로 `.txt .md .py .bat .zip .bak .log` 열람 차단, 설치 가이드·README 는 **NAS 에 올리지 않음** | 관리 정보 노출 방지 | `.htaccess` · build_nas_zip |
| R14 | `.user.ini` 로 업로드 한도·오류 표시를 폴더 단위 설정 | DSM PHP 프로파일을 건드리지 않아도 됨 | `.user.ini` |
| R15 | **ZIP 두 종류**: 업데이트용(data 없음) · 최초설치용(빈 data) | 업데이트하다 운영 데이터를 덮어쓰는 사고 방지 | build_nas_zip `check()` |
| R16 | 화면 파일 주소 `?v=dev` → 빌드 시 `?v=YYYYMMDDHHMM` + `.htaccess` `Cache-Control: no-cache` | 업로드 후 휴대폰이 예전 JS 를 쓰는 문제 | index.html · build |
| R17 | **테스트 버전은 `<slug>-test/` 별도 폴더** + `data/TEST_MODE` 스위치(화면 'TEST 중') | 운영과 데이터·비밀키·브라우저 저장이 모두 분리 | build `--test` |
| R18 | 브라우저 저장 키는 **앱·주소별 접두어**(`lsGet/lsSet`) | 운영 `/app/` 과 테스트 `/app-test/` 의 자동 접속이 섞이지 않음 | core.js `NS` |
| R19 | `api/app.php` 와 `dev_server.py` 는 **항상 함께 수정** → `tools/parity_test.py` 통과 | 로컬에서 되는데 NAS 에서 안 되는 문제 | parity_test |
| R20 | 화면에 넣는 모든 값은 `esc()` | XSS (사용자 입력이 다른 사람 화면에서 실행) | static_checks 경고 |
| R21 | 외부 라이브러리는 **버전 고정 CDN**, 필요할 때만 로드(PDF·PPTX 등) | 빌드 없음 · 사용자 PC 는 인터넷(CDN) 허용 필요 → README 에 명시 | index.html |
| R22 | mbstring 없는 PHP 대비 함수 · PHP 7.1+ 호환 문법 · `check.php` 는 구버전 문법 | 시놀로지 기본 프로파일에 확장이 꺼져 있을 수 있음 | app.php 상단 · check.php |
| R23 | 시각은 `Asia/Seoul`, ISO 8601 문자열로 저장·비교 | 기간 필터가 문자열 비교로 동작 | `nowIso` · `since_iso` |
| R24 | 접속 기록 20,000건 · 사용 이력 50,000건 · 백업 30개 상한 | JSON 파일이 무한히 커지지 않게 | 상수 |
| R25 | 1분마다 데이터 동기화, **입력 창이 열려 있으면 다시 그리지 않음** | 입력 중 내용이 사라지는 문제 | core.js `S.modal` |
| R26 | **휴대폰 전용 화면**(`app/mobile.js` · `app/mobile.css`)을 기본 포함. 폭 820px 이하 · 휴대폰이면 자동 전환, 창 폭이 바뀌면 다시 판단, `?ui=m` / `?ui=pc` 강제 · 더보기 → PC 화면 / PC 의 📱 버튼으로 복귀 | 현장·출장 중 휴대폰 사용. PC 화면은 그대로 | mobile_check · static_checks |
| R27 | 휴대폰 스타일은 **`body.mobile` 범위에만** (PC 화면 회귀 방지). 훅 판별은 `typeof MOB !== 'undefined'` (`const` 는 window 속성이 아님) | 실제로 `window.MOB` 판별 때문에 휴대폰 화면이 켜지지 않았던 사례 | static_checks |
| R28 | 휴대폰 **입력칸 글자 16px 이상**, **누르는 영역 44px 이상**, `viewport-fit=cover` + safe-area 여백 | iPhone Safari 는 16px 미만 입력칸을 누르면 화면을 확대함 · 손가락 오터치 · 홈 표시줄 가림 | mobile_check |
| R29 | 휴대폰 구성: 하단 탭(🏠 홈 + 메뉴 최대 3 + ☰ 더보기) · 등록 ＋ 버튼 · 카드 목록(검색 · 필터 접기 · 내 팀만 · 40건씩 더 보기) · 창은 전체 화면 · **뒤로가기 = 창 닫기** · 가로 스크롤 없음 | 한 손 조작 · 안드로이드 뒤로가기로 앱을 벗어나는 문제 | mobile_check |
| R30 | 앱 고유 화면은 `VIEWS.x.mobile(main)` 을 함께 만들거나, 표는 `class="list"` + `td data-l="이름"` 으로 카드화 | 넓은 표 · 매트릭스는 휴대폰에서 옆으로 넘침 | static_checks 경고 |

## 3. 데이터 형식

| 파일 | 형식 |
|---|---|
| `config.json` | `{title, teams:[{id,name,div}], …앱 고유 설정}` (없으면 schema.defaults) |
| `<컬렉션>.json` | `{items:[레코드…], updatedAt}` |
| 레코드 | `{id, …schema 필드, notes:[{id,at,teamId,by,admin,text}], createdAt, updatedAt, createdBy:{teamId,name}, updatedBy, lastNoteAt}` |
| `access.json` / `audit.json` | `{entries:[…], updatedAt}` |
| `_auth.php` | `<?php exit; ?>` + `{secret, teams:{팀ID: 해시}}` |
| `attachments/` · `backup/` | 첨부 원본 · 저장 직전 사본 |
| `TEST_MODE` | 있으면 테스트 표시 (운영 금지) |

필드 type: `text · longtext · date · number · select · multi · team · bool · files` (정의는 `spec-schema.md`)

## 4. 확장 방법 — 범용 골격으로 부족할 때

### 4-1. 앱 고유 서버 액션 추가 (PHP · Python 동시)
1. `api/app.php`: `function actXxx($b, $ctx)` 를 **처리부 위**에 추가 → 처리부 `switch` 에 `case 'xxx': respond(actXxx($body, $ctx), $ctx);`
2. `dev_server.py`: `def act_xxx(b, ctx)` 추가 → `ACTIONS` 에 `'xxx': act_xxx`
3. 쓰기면 `withFile`/`with_file` 사용 · `who()` 로 요청자 확인 · 결과에 `'_audit' => audit(...)`
4. 같은 입력에 같은 출력(메시지 문구 포함). 숫자·문자 정규화 함수는 기존 것을 재사용
5. `python tools/parity_test.py .` → 새 액션은 `tests/` 에 수동 시나리오(curl 또는 parity_test 확장)로 확인

### 4-2. 앱 고유 화면 추가
- `app/<화면>.js` 를 만들고 `VIEWS.<키> = { label:'📊 대시보드', admin:false, render(main){…}, mobile(main){…} }` 등록
  - `mobile` 은 휴대폰 화면용(선택). 없으면 PC 화면이 그대로 쓰이므로 표는 `class="list"` + `data-l` 로 카드화하고 `tools/mobile_check.py` 로 확인
  - 하단 탭에는 메뉴 순서(VIEWS → 컬렉션) 앞 3개가 들어가고 나머지는 ☰ 더보기 — 휴대폰에서 자주 쓰는 화면을 앞에 등록
- `index.html` 에 `<script src="app/<화면>.js?v=dev"></script>` (core.js 다음)
- 데이터는 `S.data[컬렉션]`, 설정은 `S.config`, 저장은 `api(action, body)`

### 4-3. work_review 에서 가져올 수 있는 검증된 모듈 (필요할 때만)

| 기능 | 위치 (`work_review/`) | 비고 |
|---|---|---|
| 엑셀 원본 양식 그대로 저장(병합 머리글) | `app/views.js` 엑셀 부분 · ExcelJS 4.4.0 | 매트릭스(행 × 열) 양식 |
| 행 × 열 매트릭스 현황판 · 그룹 2단 머리글 | `app/views.js` 현황판 | 팀 × 사업장 |
| 주간 리포트 PDF / PPTX | `app/report.js` · html2canvas 1.4.1 + jsPDF 2.5.1 + PptxGenJS 3.12.0 | 버튼 클릭 시 로드 |
| 대형 모니터 상황판 `?display` | `app/display.js` | 로그인 없는 조회 전용, 화면 자동 순환·자동 분할 |
| 휴대폰 전용 화면 | **골격에 포함** (work_review `app/mobile.js` 구조를 범용화) | 지시사항 · 주간 일정 탭 같은 앱 고유 탭은 work_review 참고 |
| 월간 캘린더 · 공휴일 | `app/core.js` `HOLI_FIXED` · `HOLI_YEAR` | 설·추석은 연도별 추가 필요 |
| 임원·본부장·실장 역할, 지시사항(확인·회신·종료) | `api/issue.php` `actSaveDirective` 등 | 이름 입력 없는 역할 접속 |
| 지원 요청 알림 · 피드백 알림 카드 | `app/core.js` | `remindMin` 간격 |
| 모든 PC 소속 등록 초기화 | `actResetRegistrations` · `config.regEpoch` | 테스트 ZIP 재업로드 시 |
| 사내 시스템 바로가기 | `app/core.js` `SHORTCUTS` | 사이드바 버튼 |

가져올 때는 **그 모듈이 쓰는 서버 액션을 PHP · Python 둘 다** 옮기고 parity_test 로 확인한다.

## 5. 하지 않는 것

- Docker · Node 빌드(Vite·React) · 외부 DB · 외부 인증(SSO) — 요구가 명확히 있을 때만 별도 설계
- 코드·문서에 비밀번호 평문, 실제 개인정보가 담긴 샘플 데이터
- 운영 NAS 에 직접 접속해 파일을 바꾸는 작업 (ZIP 을 만들어 사람이 올린다)
