# GPT PARK NAS Webapp Harness (v2)

[한국어](#한국어) · [English](#english)

**개발 / Developer: GPT PARK** — [YouTube @AIFACT-GPTPARK](https://www.youtube.com/@AIFACT-GPTPARK) · [공식 사이트 / Website gptparkai.com](https://gptparkai.com/)

---

## 한국어

업무 지침과 엑셀·양식을 넣으면 **사내 업무 웹앱**을 만들고, **시놀로지 NAS** 에 Docker 없이 올릴 ZIP 까지 만드는 Claude 스킬(플러그인)입니다.
에이전트 5개(명세 · 서버 · 화면 · 독립 검증 · 배포)가 나눠 일하고, 사람이 세 번 승인합니다.

### 만들어지는 앱

| 구성 | 내용 |
|---|---|
| 화면 | 빌드 과정 없는 HTML/JavaScript — 파일을 고치고 새로고침하면 반영 |
| 서버 | PHP 파일 하나 (`api/app.php`) — Docker · DB 없음 |
| 저장 | `data/*.json` — 파일 잠금, 저장마다 자동 백업(파일별 30개) |
| 로컬 테스트 | `dev_server.py` — Python 표준 라이브러리만, PHP 와 같은 요청·응답 규약 |
| 앱 정의 | `api/schema.json` 한 파일 — PHP · Python · 화면이 함께 읽음 |

`schema.json` 만 바꿔도 목록 · 등록/수정 · 상세+메모 · 엑셀 저장/일괄 등록 · 접속 기록 · 사용 이력 · 관리자 화면 · **휴대폰 전용 화면**이 있는 앱이 바로 동작합니다.

### 스크린샷

시작 골격(`templates/starter/`)을 하네스의 가상 데이터로 실행한 화면입니다. 팀·이름·업무·프로젝트는 모두 가상 값이고, 휴대폰 화면은 iPhone 에뮬레이션으로 찍었습니다.

#### 예시 1 — 업무 요청 관리 (골격 기본 스키마)

**PC — 목록 화면**

![PC 목록 화면](docs/screenshots/pc-list.png)

**휴대폰 — 자동 전환되는 전용 화면**

<table>
<tr>
<td align="center"><img src="docs/screenshots/mobile-login.png" width="200"><br><sub>접속</sub></td>
<td align="center"><img src="docs/screenshots/mobile-home.png" width="200"><br><sub>홈 요약</sub></td>
<td align="center"><img src="docs/screenshots/mobile-list.png" width="200"><br><sub>카드 목록</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/screenshots/mobile-detail.png" width="200"><br><sub>상세</sub></td>
<td align="center"><img src="docs/screenshots/mobile-form.png" width="200"><br><sub>등록</sub></td>
<td align="center"><img src="docs/screenshots/mobile-audit.png" width="200"><br><sub>사용 이력(관리자)</sub></td>
</tr>
</table>

#### 예시 2 — 프로젝트 일정 관리: 마일스톤 · WBS 간트 · 칸반 (IT 서비스 회사)

골격에 [`schema.json`](examples/project-schedule/schema.json) 과 앱 고유 화면 [`schedule.js`](examples/project-schedule/schedule.js) 두 파일만 더해 만든 화면입니다. 서버 코드는 고치지 않았습니다. 자세한 내용은 [`examples/project-schedule`](examples/project-schedule/) 을 보세요.

**📅 일정 — 마일스톤 카드(D-day) + WBS 간트 차트** (단계 요약 막대 · 진척률 막대 · ◆ 마일스톤 · 오늘 선 · 지연 표시)

![마일스톤·WBS 간트](docs/screenshots/ps-gantt.png)

**🗂 칸반 — 대기 · 진행 · 검토 · 완료** (카드를 끌어 놓으면 상태 변경, 권한은 서버가 판단)

![칸반 보드](docs/screenshots/ps-kanban.png)

<table>
<tr>
<td align="center"><img src="docs/screenshots/ps-mobile-gantt.png" width="200"><br><sub>휴대폰 — 마일스톤 · 일정 막대</sub></td>
<td align="center"><img src="docs/screenshots/ps-mobile-kanban.png" width="200"><br><sub>휴대폰 — 칸반(상태별 카드)</sub></td>
</tr>
</table>

### 작업 흐름

```
지침 + 엑셀 → ① 명세·설계 → [승인①] → ② 서버 ∥ ③ 화면 → ④ 독립 검증 → [승인②]
          → ⑤ 테스트 ZIP → (사람이 테스트 NAS 에서 사용) → [승인③] → ⑤ 운영 ZIP
```

관리자 비밀번호 설정, NAS 업로드, SSH 권한 설정은 **사람이 직접** 합니다. 에이전트는 NAS 에 접속하지 않습니다.

### 설치

**Claude Code — 플러그인 마켓플레이스**
```
/plugin marketplace add muzbox1973/gpt_park_Nas-webapp-harness
/plugin install nas-webapp-harness@gpt-park-nas-webapp-harness
```

**Claude Code — 스킬 폴더에 직접 복사**
```bash
git clone https://github.com/muzbox1973/gpt_park_Nas-webapp-harness
cp -r gpt_park_Nas-webapp-harness/skills/nas-webapp-harness ~/.claude/skills/
```

**Claude 앱** — `skills/nas-webapp-harness` 폴더를 ZIP 으로 묶어 Claude 앱의 스킬 설정에서 업로드합니다.

설치 후 “이 엑셀로 사내 NAS 웹앱 만들어줘”, “work_review 처럼 사내 관리 앱 만들어줘”처럼 요청하면 됩니다.

### 요구사항

- 개발 PC: Python 3.8+ (선택: PHP 8.x CLI — PHP↔Python 동등성 테스트, Playwright — 휴대폰 화면 점검)
- NAS: Synology DSM 7.x, Web Station (Apache 2.4 백엔드), PHP 7.4+ (8.x 권장)
- 사용자 PC: Chrome/Edge 최신, 엑셀 기능용 CDN(`cdn.sheetjs.com`) 접근 — 막혀 있으면 라이브러리를 `app/lib/` 에 넣는 방식으로 변경

### 폴더 구성

```
.claude-plugin/              plugin.json · marketplace.json
skills/nas-webapp-harness/
├── SKILL.md                 오케스트레이터 (전체 흐름 · 승인 지점 · 금지 사항)
├── agents/                  에이전트 5개 지침
├── reference/               아키텍처 규칙 R1~R30 · 명세/스키마 양식 · NAS 배포 순서
├── templates/starter/       바로 동작하는 시작 골격 앱
├── tools/                   static_checks.py · parity_test.py · mobile_check.py
├── checks/                  검증 체크리스트 A~F · 오류 복구표
└── tests/test-plan.md       실행한 검증 기록 · 테스트 시나리오
examples/project-schedule/   일정 관리 예시 (schema.json · 간트·칸반 화면 · 가상 데이터)
docs/screenshots/            README 스크린샷
```

### 참고

- `work_review` 는 하네스 작성자의 사내 앱으로, 문서에 기준 구현으로 언급됩니다. 이 저장소에는 포함되지 않으며, 없어도 시작 골격과 reference 문서만으로 동작합니다.
- 시작 골격의 검증(PHP↔Python 37단계 동등성 · 정적 점검 · ZIP 빌드 · 휴대폰 화면 점검)은 실행 기록이 `tests/test-plan.md` 에 있습니다. 에이전트 5개가 앱 하나를 끝까지 만드는 전체 시나리오는 아직 실행 기록이 없습니다.
- 사내 네트워크용 앱을 전제로 합니다. 인터넷에 공개하려면 별도 보안 검토가 필요합니다.

### 개발자

**GPT PARK**
- 유튜브: https://www.youtube.com/@AIFACT-GPTPARK
- 공식 사이트: https://gptparkai.com/

### 라이선스

[MIT](LICENSE) © 2026 GPT PARK

---

## English

A Claude skill (plugin) that turns work instructions and spreadsheets/forms into an **internal business web app**, then packages it as a ZIP for deployment to a **Synology NAS** without Docker.
Five agents (spec · backend · frontend · independent QA · packager) split the work, with three human approval gates.

> The skill's documents and generated apps are written in Korean.

### What the generated app looks like

| Part | Details |
|---|---|
| Frontend | Plain HTML/JavaScript with no build step |
| Backend | A single PHP file (`api/app.php`) — no Docker, no database |
| Storage | `data/*.json` with file locking and automatic backups (30 per file) |
| Local testing | `dev_server.py` — Python standard library only, same API contract as the PHP server |
| App definition | One `api/schema.json`, read by PHP, Python and the frontend |

Editing `schema.json` alone gives a working app with list, create/edit, detail + notes, Excel export/bulk import, access log, audit history, admin screen and a **dedicated mobile UI**.

### Screenshots

The starter template (`templates/starter/`) running with the harness's demo data. All teams, names, tasks and projects are fictional; mobile shots use iPhone emulation.

#### Example 1 — Work requests (starter schema)

**PC — list view**

![PC list view](docs/screenshots/pc-list.png)

**Mobile — dedicated UI, switched automatically**

<table>
<tr>
<td align="center"><img src="docs/screenshots/mobile-login.png" width="200"><br><sub>Sign-in</sub></td>
<td align="center"><img src="docs/screenshots/mobile-home.png" width="200"><br><sub>Home summary</sub></td>
<td align="center"><img src="docs/screenshots/mobile-list.png" width="200"><br><sub>Card list</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/screenshots/mobile-detail.png" width="200"><br><sub>Detail</sub></td>
<td align="center"><img src="docs/screenshots/mobile-form.png" width="200"><br><sub>Create</sub></td>
<td align="center"><img src="docs/screenshots/mobile-audit.png" width="200"><br><sub>Audit history (admin)</sub></td>
</tr>
</table>

#### Example 2 — Project schedule: milestones · WBS Gantt · Kanban (IT services company)

Built by adding just two files to the starter: [`schema.json`](examples/project-schedule/schema.json) and a custom view, [`schedule.js`](examples/project-schedule/schedule.js). No server code was changed. See [`examples/project-schedule`](examples/project-schedule/) for details.

**📅 Schedule — milestone cards (D-day) + WBS Gantt chart** (phase summary bars · progress bars · ◆ milestones · today line · overdue marking)

![Milestones and WBS Gantt](docs/screenshots/ps-gantt.png)

**🗂 Kanban — To do · In progress · Review · Done** (drag a card to change its status; permissions are enforced by the server)

![Kanban board](docs/screenshots/ps-kanban.png)

<table>
<tr>
<td align="center"><img src="docs/screenshots/ps-mobile-gantt.png" width="200"><br><sub>Mobile — milestones and schedule bars</sub></td>
<td align="center"><img src="docs/screenshots/ps-mobile-kanban.png" width="200"><br><sub>Mobile — Kanban cards by status</sub></td>
</tr>
</table>

### Workflow

```
Instructions + spreadsheet → ① Spec → [Approval ①] → ② Backend ∥ ③ Frontend → ④ Independent QA → [Approval ②]
          → ⑤ Test ZIP → (human tests on a test NAS folder) → [Approval ③] → ⑤ Production ZIP
```

Setting the admin password, uploading to the NAS and setting folder permissions over SSH are always done **by a human**. Agents never connect to the NAS.

### Installation

**Claude Code — plugin marketplace**
```
/plugin marketplace add muzbox1973/gpt_park_Nas-webapp-harness
/plugin install nas-webapp-harness@gpt-park-nas-webapp-harness
```

**Claude Code — copy into your skills folder**
```bash
git clone https://github.com/muzbox1973/gpt_park_Nas-webapp-harness
cp -r gpt_park_Nas-webapp-harness/skills/nas-webapp-harness ~/.claude/skills/
```

**Claude app** — zip the `skills/nas-webapp-harness` folder and upload it in the Claude app's skill settings.

### Requirements

- Dev PC: Python 3.8+ (optional: PHP 8.x CLI for PHP↔Python parity tests, Playwright for mobile UI checks)
- NAS: Synology DSM 7.x, Web Station (Apache 2.4 backend), PHP 7.4+ (8.x recommended)
- User PCs: latest Chrome/Edge, CDN access (`cdn.sheetjs.com`) for Excel features

### Notes

- `work_review`, mentioned in the docs as the reference implementation, is the author's internal app and is not included. The skill works with the starter template and reference docs alone.
- Validation of the starter template is recorded in `tests/test-plan.md`. The full five-agent scenario has not yet been run end to end.
- Designed for apps on an internal network. Exposing them to the internet needs a separate security review.

### Developer

**GPT PARK**
- YouTube: https://www.youtube.com/@AIFACT-GPTPARK
- Website: https://gptparkai.com/

### License

[MIT](LICENSE) © 2026 GPT PARK
