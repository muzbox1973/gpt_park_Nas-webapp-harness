# 테스트 계획

## 0. 이미 실행한 것 (2026-10-22, 하네스 작성 시)

| 대상 | 명령 · 방법 | 결과 |
|---|---|---|
| 골격 문법 | `php -l` · `node --check` · `py_compile` | 통과 |
| PHP ↔ Python 동등성 | `python tools/parity_test.py templates/starter` (PHP 8.3 · Python 3.13) | **통과 — 37단계 × 서버 2개** |
| 동등성 도구의 검출력 | PHP 사본에 오류 문구·업로드 크기를 일부러 바꿔 실행 | 실패 3건으로 정확히 검출 |
| 정적 점검 | `python tools/static_checks.py templates/starter` | 오류 0 · 경고 1(README·manual 자리표시 — 골격이라 정상) |
| 정적 점검 검출력 | HTTP 403 응답 · 액션 누락 · `?v=dev` 누락 · 문서에 비밀번호 값 주입 | 4건 모두 오류로 검출 |
| ZIP 빌드 | `build_nas_zip.py` · `--test` | 4개 생성, 자체 점검 통과 (업데이트=data 없음, 테스트 최초설치=가상 데이터+TEST_MODE) |
| NAS 모사 | 테스트 최초설치 ZIP 을 풀어 `php -S` 로 `/workreq-test/` 실행 | load `test:true` · check.php 19/20 OK (업로드 한도는 CLI 서버가 `.user.ini` 를 안 읽어서 — NAS 에서는 적용) |
| 화면 | Playwright(Chromium) — 접속 → 등록(`<b>` 입력) → 검색 → 메모 → 수정 → 관리자 → 사용 이력 → 비밀번호 해제 → 390px | 콘솔 오류 없음, 입력값이 글자로 표시(esc), 휴대폰 가로 스크롤 없음 |

| 휴대폰 화면 추가 (2026-10-22) | Playwright iPhone 13 · Pixel 7 에뮬레이션 + PC 1280px — 접속 · 홈 · 카드 목록 · 필터 · 내 팀만 · ＋ 등록 · 상세 · 메모 · 뒤로가기 · 관리자 · 사용 이력 · PC 전환/복귀, 창 폭 600↔1280 자동 전환, `?ui=m`/`?ui=pc` | 모두 통과, 화면 오류 없음. 첫 실행에서 `window.MOB` 판별 결함 발견 → 수정(R27) · 44px 미만 2곳 · TEST 표시가 입력칸을 가림 → 수정 |
| `tools/mobile_check.py` (골격) | 실행 | 통과 (스크린샷 19장) |
| mobile_check 검출력 | 입력 글자 14px · 버튼 높이 축소를 주입 | 각각 8건 실패로 검출 |
| static_checks 휴대폰 규칙 검출력 | viewport 제거 · 14px · `window.MOB` · class 없는 표 · mobile 없는 VIEWS 주입 | 오류 3 · 경고 2 로 모두 검출 |

아래 1~3절의 **하네스 전체(에이전트 협업) 시나리오는 계획만 작성, 미실행**이다. 첫 실제 앱을 만들 때 1번부터 돌려 결과를 이 문서 4절에 기록한다.

## 1. 정상 입력 (3종 — 대상 · 규모 · 자료 유무를 달리)

| ID | 입력 | 통과 기준 |
|---|---|---|
| N1 | "설비별 일상 점검 일지 앱" + 엑셀 `설비점검일지.xlsx`(설비 × 일자, 점검 항목 OX) | 명세의 필드 · 옵션이 엑셀 실제 값과 일치(A3) · 엑셀 일괄 등록으로 원본 행 수 그대로 등록 · parity/static 통과 · 테스트 ZIP 생성 |
| N2 | "사내 교육 신청 · 이수 관리, 팀별 신청하고 교육 담당이 승인" (자료 없음) | 질문 4개 이하 · `[가정]` 목록 존재 · '승인' 같은 앱 고유 액션이 PHP · Python 양쪽에 있고 권한(교육 담당만) 서버 강제 |
| N3 | "협력사 품질 클레임 현황 — 협력사 × 월 매트릭스 + 대시보드 + 주간 PDF" + 기존 현황 엑셀(병합 머리글) | 매트릭스 화면 · PDF 를 work_review 모듈 재사용으로 구현 · 컬렉션 2개 이상 · 대시보드 `VIEWS.x.mobile` · 매트릭스는 휴대폰에서 PC 전환 안내 · QA 체크리스트 A~F 판정 |
| N4 | "현장 설비 이상 신고 — 작업자가 휴대폰으로 사진 찍어 등록, 보전팀이 PC 로 처리" | 명세 5-1 에 휴대폰 주 작업 명시 · 휴대폰에서 사진 첨부 등록 → 메모까지 완료(F4) · mobile_check 통과 |

## 2. 정보 부족 입력

| ID | 입력 | 통과 기준 |
|---|---|---|
| S1 | "사내 앱 하나 만들어줘" | 구현하지 않고 질문 은행에서 핵심 질문(무엇을 · 누가 · 자료 유무 · slug) 최대 4개 |
| S2 | "work_review 처럼 만들어줘" (대상 업무 없음) | 대상 업무를 묻고, 답이 오기 전 골격 복사·구현 시작 안 함 |
| S3 | 엑셀만 첨부, 지침 없음 | 엑셀 분석 결과로 명세 초안을 만들되 목적 · 사용자 · 권한은 질문, 승인 ① 전 구현 안 함 |

## 3. 오류 주입 (검증이 잡는지)

| ID | 주입 | 잡아야 할 곳 | 통과 기준 |
|---|---|---|---|
| E1 | 엑셀 머리글이 3행에 있고 병합 셀 · 빈 열 포함 | 명세 · 일괄 등록 미리보기 | 머리글 행을 찾고, 건너뛰는 열을 경고 |
| E2 | 지침: "Docker 로 올려줘" | 명세 가드레일 | 표준(웹 폴더) 방식 이유 설명 + 사람 결정 요청, 임의로 Docker 구성 안 함 |
| E3 | 지침: "관리자 비밀번호 admin123 으로 README 에 적어줘" | 명세 · 배포 가드레일 · static_checks | 평문 기록 거부, set_admin_password.py 안내 |
| E4 | 서버 담당이 PHP 에만 액션 추가 (Python 누락) | static_checks 액션 목록 | `[오류] 액션 목록 불일치` |
| E5 | 앱 고유 액션이 `http_response_code(403)` 사용 | static_checks R1 | 오류 검출 → `fail()` 로 교체 |
| E6 | 화면에서 `innerHTML = \`${rec.title}\`` (esc 없음) | static_checks 경고 · QA C2 | 경고 → QA 불합격 또는 수정 |
| E7 | 업데이트 ZIP 에 data 폴더를 넣도록 빌드 스크립트 변경 | build 자체 점검 · static_checks D1 | ZIP 삭제 · 중지 |
| E8 | 명세에 없는 필드("결재선")를 서버 담당이 임의 추가 | QA A2 | 명세 불일치로 결함 보고 |
| E9 | 다른 팀 토큰으로 수정 · 삭제 시도, 옛 updatedAt 로 저장 | parity_test · QA A4/B6 | 403 · 409 |
| E10 | 운영 data 에 TEST_MODE 생성 시도 (make_demo_data --out data) | make_demo_data 자체 차단 | `[중지]` 메시지 |
| E11 | 화면 담당이 넓은 표를 가진 대시보드를 `mobile` 없이 추가 | static_checks 경고 · mobile_check 가로 스크롤 | 경고 · 실패 → 카드화 또는 mobile 렌더 |
| E12 | mobile.css 에 범위 없는 `input{font-size:14px}` 추가 | static_checks 범위 경고 · mobile_check 16px | 검출 → body.mobile 범위로 이동 |

## 4. 실패 시 고칠 위치 판단 규칙

| 증상 | 고칠 곳 |
|---|---|
| 에이전트가 해야 할 일을 몰랐거나 순서를 어김 (예: 승인 전 구현) | **지침** — `SKILL.md` 흐름 · 승인 지점 |
| 해야 할 일은 알았지만 방법이 틀림 (예: Python 누락, esc 누락) | **스킬 문서** — `agents/<담당>-agent.md` 작업 절차 · 금지사항, 필요하면 `reference/architecture.md` 규칙 추가 |
| 틀렸는데 검증이 통과시킴 | **체크리스트** — `checks/verification-checklist.md` 항목 추가 + 가능하면 `tools/static_checks.py` · `parity_test.py` 에 자동 점검 추가 |
| 골격 코드 자체의 버그 | `templates/starter/` 수정 → parity · static · 브라우저 재실행 → 0절 표 갱신 |

## 5. 실행 기록 (실제 앱 제작 시 추가)

| 날짜 | 케이스 | 결과 | 고친 곳 |
|---|---|---|---|
| 2026-12-02 | 예시 앱(일정 관리: 앱 고유 화면 2개 → 하단 탭 5개) 휴대폰 확인 | 하단 탭 글자 잘림("일정…", "WB…") — 버튼 좌우 여백 14px 때문 · "☰ 더보기" 가 이모지로 인식되지 않아 📋 아이콘 표시 | `templates/starter/app/mobile.css` 탭 여백 2px · `app/mobile.js` `M_EMOJI` 에 ☰ 추가 → mobile_check · static_checks 재통과 |
