# {{앱 제목}} ({{slug}})

{{한두 문장: 누가 · 무엇을 · 왜 쓰는 앱인지. 기존 양식/엑셀이 있으면 그 이름}}

- **운영**: 시놀로지 NAS (Web Station + PHP) — Docker 미사용, 별도 DB 없이 JSON 파일 저장
- **로컬 테스트**: Python 개발 서버 (`dev_server.py`) — PHP 와 같은 API · 같은 데이터 형식
- **화면**: 빌드 과정 없는 순수 HTML/JavaScript (라이브러리는 CDN)
- **주소**: 운영 `http://<NAS>/{{slug}}/` · 테스트 `http://<NAS>/{{slug}}-test/`

---

## 1. 주요 기능

| 구분 | 기능 |
|---|---|
| {{메뉴}} | {{기능 설명}} |
| 엑셀 | 목록 엑셀 저장 · 관리자 엑셀 일괄 등록(머리글 = 필드 이름) |
| 접속 현황 | 접속할 때마다 팀 · 이름 기록 (IP · 브라우저는 관리자만) |
| 사용 이력 | 관리자 전용 — 누가 언제 무엇을 등록·수정·삭제했는지, 수정 전→후, 삭제된 내용 |
| 관리자 | 앱 제목 · 팀 편집, 팀 비밀번호, 전체 데이터 백업(JSON) |
| 휴대폰 화면 | 휴대폰 또는 폭 820px 이하 창이면 자동 전환 — 하단 탭(🏠 홈 · {{탭}} · ☰ 더보기) · ＋ 등록 · 카드 목록 · 전체 화면 창 · 뒤로가기로 창 닫기. `?ui=m` 모바일 강제 · `?ui=pc` PC 화면 (PC 화면은 그대로) |

## 2. 사용자 · 권한

| 작업 | 팀 | 관리자 |
|---|---|---|
| 조회 | ✅ | ✅ |
| 등록 | 자기 팀으로만 | 모든 팀 |
| 수정 · 삭제 | 등록팀 | ✅ |
| 메모 · 진행사항 | ✅ (삭제는 작성자) | ✅ |
| 설정 · 비밀번호 · 일괄 등록 · 사용 이력 | – | ✅ |

- 처음 접속: 팀 선택 + 이름(+ 팀 비밀번호) → 이 PC 브라우저에 저장, 다음부터 자동 접속 (180일)
- 관리자: 상단 🔑 → 비밀번호 → ‘관리자 PC로 저장’(90일) · 상단 [관리자 | 팀] 전환
- {{앱 고유 역할(임원·실장 등)이 있으면 여기에}}

## 3. 폴더 구조

```
{{slug}}/
├── index.html          화면 (HTML + CSS)
├── manual.html         사용자 매뉴얼
├── app/core.js         공통: 상태 · API · 접속 · 목록/등록/상세 · 엑셀 · 관리자
├── app/mobile.js       휴대폰 전용 화면 (하단 탭 · 홈 · 카드 목록 · 더보기)
├── app/mobile.css      휴대폰 전용 스타일 (body.mobile 범위에만 적용)
├── app/{{화면}}.js      앱 고유 화면 (VIEWS 에 등록)
├── api/app.php         서버 API (NAS 운영)
├── api/schema.json     컬렉션 · 필드 정의 (PHP · Python · 화면이 함께 읽음)
├── api/_admin.php      관리자 비밀번호 해시 (set_admin_password.py 로 생성, git 제외)
├── api/check.php       설치 진단 (설치 확인 후 삭제)
├── data/               런타임 데이터 (git 제외)
├── dev_server.py       로컬 개발 서버 (api/app.php 와 동일 규약)
├── build_nas_zip.py    NAS ZIP (업데이트용 · 최초설치용, --test)
├── make_demo_data.py   가상 데이터
├── set_admin_password.py
├── 앱실행.bat · 앱실행_테스트데이터.bat
└── 시놀로지_설치방법.txt   (NAS 에 올리지 말 것)
```

CDN: SheetJS xlsx 0.20.2 (`cdn.sheetjs.com`) {{추가 라이브러리}}

## 4. 실행 · 배포

```bash
python set_admin_password.py      # 처음 한 번 (관리자 비밀번호 → 해시 저장)
앱실행.bat                         # http://localhost:{{devPort}}/
앱실행_테스트데이터.bat              # 가상 데이터 http://localhost:{{demoPort}}/
python build_nas_zip.py           # dist/ 업데이트 · 최초설치 ZIP
python build_nas_zip.py --test    # 테스트 NAS 용
```

NAS 설치 절차는 `시놀로지_설치방법.txt`.

## 5. 데이터 구조

모든 데이터는 `data/` 의 UTF-8 JSON — `config.json`(제목·팀) · `<컬렉션>.json`(`{items:[…]}`) · `access.json` · `audit.json` · `_auth.php`(비밀키 · 팀 비밀번호 해시) · `attachments/` · `backup/`(파일별 최근 30개)

{{컬렉션별 필드 표}}

## 6. 서버 API

`api/app.php` (로컬: `dev_server.py`) — 응답은 항상 HTTP 200, 성공 `{ok:true,…}` / 실패 `{ok:false, code, error}`

| action | 권한 | 설명 |
|---|---|---|
| `load` (GET) | – | 설정 · 스키마 · 데이터 |
| `login` | – | 팀/관리자 로그인, 자동 접속 토큰 |
| `saveRecord` / `deleteRecord` | 등록팀 · 관리자 | `col`, `record`, `baseUpdatedAt`(충돌 시 409) |
| `addNote` / `deleteNote` | 접속자 / 작성자 · 관리자 | 메모 · 진행사항 |
| `importRecords` | 관리자 | 엑셀 일괄 등록 (추가만) |
| `saveConfig` · `setTeamPassword` · `auditLog` | 관리자 | 설정 · 비밀번호 · 사용 이력 |
| `accessLog` | 접속자 | 접속 기록 (IP 는 관리자만) |
| `upload` (multipart) · `download` (GET) · `deleteFile` | 접속자 | 첨부 (25MB, 실행 파일 차단) |
| {{앱 고유 액션}} | | |

## 7. 개발 메모

- `api/app.php` 와 `dev_server.py` 는 **반드시 함께 수정** → `python tools/parity_test.py .` 로 동등성 확인
- 문법 확인: `php -l api/app.php` · `node --check app/core.js` · `python -m py_compile dev_server.py`
- 화면에 넣는 값은 모두 `esc()` · 브라우저 저장은 `lsGet/lsSet`(앱 주소별 접두어)
- 휴대폰: 스타일은 `body.mobile` 범위에만 · 입력칸 16px · 누르는 영역 44px → `python tools/mobile_check.py .`
