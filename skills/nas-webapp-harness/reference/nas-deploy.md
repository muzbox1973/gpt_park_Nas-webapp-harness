# 시놀로지 NAS 배포 표준 (Docker 미사용 · Web Station 웹 폴더 방식)

## 1. 원칙

- 하네스(에이전트)는 **ZIP 과 설치 가이드까지만** 만든다. NAS 업로드 · SSH 권한 변경은 **사람이 한다.**
- 처음에는 **테스트 폴더(`<slug>-test/`)** 에 올려 확인 → 승인 후 운영(`<slug>/`).
- 운영 업데이트는 **항상 업데이트 ZIP(data 없음)**. 최초설치 ZIP 은 처음 한 번만.

## 2. 순서

| 단계 | 누가 | 내용 | 확인 |
|---|---|---|---|
| D0 | 사람 | `python set_admin_password.py` (관리자 비밀번호 — 에이전트에게 알려 주지 않음) | `api/_admin.php` 생성 |
| D1 | 배포 에이전트 | `python build_nas_zip.py --test` → `dist/<slug>_TEST_NAS_최초설치_*.zip` | ZIP 자체 점검 통과 |
| D2 | 사람 | 압축 해제 → `<slug>-test/` 폴더째 `/volume1/web/` 업로드 → SSH 권한 | 아래 명령 |
| D3 | 사람 | `http://<NAS>/<slug>-test/api/check.php` 모두 OK → check.php 삭제 | 진단 화면 |
| D4 | 사람 | 테스트 사용 (`TEST 중` 표시 · 가상 데이터) — 실제 사용자 몇 명, **휴대폰(iPhone Safari · 안드로이드 크롬)으로 사내 와이파이 접속 확인** | 피드백 |
| D5 | 사람 | **운영 배포 승인** | 승인 기록 |
| D6 | 배포 에이전트 | `python build_nas_zip.py` → 최초설치 ZIP (처음) / 업데이트 ZIP (이후) | ZIP 자체 점검 |
| D7 | 사람 | `/volume1/web/<slug>/` 업로드 · 권한 · check.php · 삭제 | `data/config.json` 이 403 인지 |

```bash
sudo chown -R http:http /volume1/web/<slug>
sudo chmod -R 755 /volume1/web/<slug>
sudo chmod -R 775 /volume1/web/<slug>/data
```

## 3. Web Station 설정 (처음 한 번)

- 패키지 센터: **Web Station**, **PHP 8.x** (7.4 이상)
- Web Station → 웹 서비스 포털 → 기본 서비스(또는 가상 호스트): 백엔드 **Apache 2.4** (`.htaccess` 동작), PHP 8.x 프로파일
- PHP 프로파일: `mbstring` 확장 권장, `open_basedir` 에 `/volume1/web` 포함
- 같은 NAS 에 여러 앱이 있으면 폴더(slug)로 구분 → `http://<NAS>/<slug>/`

## 4. 운영 중 체크

- 백업: `data/backup/` (자동, 파일별 30개) + DSM Hyper Backup 으로 `/web/<slug>/data` 정기 백업 권장
- 데이터 이전: `data/` 폴더 통째(`_auth.php` 포함) 복사
- 업데이트 후 화면이 예전 그대로면: 업데이트 ZIP 의 `index.html` 이 `?v=<빌드시각>` 인지, `.htaccess` 가 올라갔는지

## 5. 자주 나는 문제

| 증상 | 원인 → 조치 |
|---|---|
| 화면에 "서버에 연결할 수 없습니다" | PHP 프로파일 미지정 · 포털 문서 루트 오류 → check.php |
| 저장 시 "data 폴더 쓰기 권한 없음" / 상단 '읽기 전용' | D7 권한 명령 누락 |
| check.php 업로드 한도 2M | `.user.ini` 누락 또는 반영 대기(최대 5분) |
| `data/config.json` 이 열림 | 백엔드가 nginx → Apache 로 변경, `data/.htaccess` 확인 |
| 한글 파일명 첨부 실패 | PHP 7.x PCRE 유니코드 미지원 → PHP 8.x |
| 관리자 로그인 "비밀번호가 설정되지 않았습니다" | ZIP 에 `api/_admin.php` 없음 → D0 후 다시 빌드 |
| 엑셀·차트 버튼 무반응 | 사용자 PC 의 CDN 차단 → 라이브러리를 `app/lib/` 에 포함하는 방식으로 변경 |
| 휴대폰에서 접속 안 됨 | 휴대폰이 사내망(사내 와이파이)이 아님 — NAS 는 사내 주소라 LTE 로는 접속 불가 (외부 공개는 별도 보안 검토 필요) |
| 휴대폰에서 예전 화면 | 업데이트 ZIP 의 `?v=` 치환 · `.htaccess` no-cache 확인, 그래도 안 되면 브라우저 탭을 닫았다 다시 열기 |
