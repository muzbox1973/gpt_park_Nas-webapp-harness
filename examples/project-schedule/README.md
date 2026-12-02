# 예시 — 프로젝트 일정 관리 (마일스톤 · WBS 간트 · 칸반)

IT 서비스 회사(기획 · 디자인 · 개발 · QA 팀)가 여러 프로젝트의 WBS 작업을 함께 관리하는 예시입니다.
시작 골격(`skills/nas-webapp-harness/templates/starter/`)에 **파일 2개만 더해** 만듭니다. 서버 코드(`api/app.php` · `dev_server.py`)는 고치지 않습니다.

| 파일 | 역할 |
|---|---|
| `schema.json` | `api/schema.json` 으로 복사 — WBS 작업 컬렉션(프로젝트 · WBS 번호 · 구분(작업/단계/마일스톤) · 상태 · 담당 · 시작/종료일 · 진척률) |
| `schedule.js` | `app/schedule.js` 로 복사 — 앱 고유 화면 2개 (PC · 휴대폰 각각) |
| `make_schedule_demo.py` | 테스트용 가상 WBS 35건 (실행일 기준 날짜) |

## 화면

- **📅 일정** — 마일스톤 카드(D-day) + WBS 간트 차트. 단계는 요약 막대, 작업은 진척률이 채워진 막대(대기 · 진행 · 검토 · 완료 색 구분, 지연은 빨간 테두리), 마일스톤은 ◆, 오늘은 빨간 세로선. 행을 누르면 상세 · 메모 창
- **🗂 칸반** — 대기 · 진행 · 검토 · 완료 4열. 카드를 끌어 다른 열에 놓으면 상태가 바뀜(완료로 옮기면 진척률 100). 권한은 서버가 판단 — 등록팀 · 관리자만 이동 가능
- **휴대폰** — 일정은 다가오는 마일스톤 + 작업별 미니 막대, 칸반은 상태 버튼 4개로 전환하는 카드 목록
- 기본 화면(WBS 작업 목록 · 등록 · 엑셀 저장/일괄 등록 · 사용 이력 · 관리자)은 골격 그대로

## 적용 방법

```bash
cp schema.json        <앱 폴더>/api/schema.json
cp schedule.js        <앱 폴더>/app/schedule.js
# index.html — mobile.js 다음 줄에 추가
#   <script src="app/schedule.js?v=dev"></script>

cd <앱 폴더>
python make_demo_data.py --out demo_data
python <이 폴더>/make_schedule_demo.py demo_data
python dev_server.py 8786 --data demo_data
```

프로젝트 목록은 `schema.json` 의 `project` 필드 `options` 로 정합니다(관리자 화면에서 바꾸려면 앱 고유 설정으로 확장).

## 확인한 것

- 정적 점검(`tools/static_checks.py`) 오류 0
- 휴대폰 점검(`tools/mobile_check.py`) 통과 — iPhone · Android 에뮬레이션, PC 회귀
- 칸반 드래그: 개발팀 사용자가 개발팀 카드를 진행 → 검토로 옮기면 저장됨, 기획팀 카드를 옮기면 서버가 거부하고 "등록한 팀(또는 관리자)만 수정할 수 있습니다" 표시
- 화면 오류(pageerror) 없음

팀 · 이름 · 프로젝트는 모두 가상 값입니다.
