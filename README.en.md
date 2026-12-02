# GPT PARK NAS Webapp Harness (v2)

[한국어](README.md) · **English**

**Developer: GPT PARK** — [YouTube @AIFACT-GPTPARK](https://www.youtube.com/@AIFACT-GPTPARK) · [Website gptparkai.com](https://gptparkai.com/)

A Claude skill (plugin) that turns your spreadsheets and work instructions into an **internal business web app**, then packages it as a ZIP you can deploy to a **Synology NAS** without Docker.
Five agents (spec · backend · frontend · independent QA · packager) split the work, with three human approval gates. The finished app runs **only on your company NAS**, and its data never leaves it.

> The skill's documents, generated specs and the starter template's UI text are in Korean. The screenshots on this page come from copies of the same apps with the UI text translated to English for illustration (see [FAQ](#11-faq)).

---

## Contents

1. [Who it is for](#1-who-it-is-for)
2. [What you get](#2-what-you-get)
3. [Screenshots](#3-screenshots)
4. [Security and operational benefits of running on your own NAS](#4-security-and-operational-benefits-of-running-on-your-own-nas)
5. [How it works — five agents, three approvals](#5-how-it-works--five-agents-three-approvals)
6. [Example prompts](#6-example-prompts)
7. [Installation](#7-installation)
8. [Quick start — from local run to NAS](#8-quick-start--from-local-run-to-nas)
9. [Requirements](#9-requirements)
10. [Repository layout](#10-repository-layout)
11. [FAQ](#11-faq)
12. [Limitations](#12-limitations)

---

## 1. Who it is for

- Teams that collect status by emailing spreadsheets back and forth
- Companies whose customer contracts or internal rules **forbid putting business data in external cloud SaaS**
- Offices that have a Synology NAS but no staff to run servers or databases
- People who want to build internal tools themselves without missing the basics: security, backups, permissions

## 2. What you get

| Part | Details |
|---|---|
| Frontend | Plain HTML/JavaScript, no build step — edit a file, refresh the browser |
| Backend | A single PHP file (`api/app.php`) — no Docker, no database; just copy files to Synology Web Station |
| Storage | `data/*.json` with file locking and an automatic backup on every save (30 per file) |
| Local testing | `dev_server.py` — Python standard library only, same API contract as the PHP server |
| App definition | One `api/schema.json`, read by PHP, Python and the frontend |

Editing `schema.json` alone gives a working app with:

- List (search · filters · sorting · "my team only") · create/edit · detail with notes (progress updates)
- Excel export and Excel bulk import (header row = field names)
- Team-based sign-in (optional team passwords) and an admin mode
- Sign-in log and audit history (who changed what and when, before → after, deleted content)
- Attachments and a 1-minute auto-refresh that never redraws while you are typing
- **A dedicated mobile UI**, switched on automatically on phones or windows ≤ 820 px (bottom tabs, card lists, full-screen dialogs, back button closes dialogs)

Field types: text · long text · date · number · select · multi-select · team · yes/no · attachments.
Views the starter does not include, such as Gantt charts, Kanban boards, dashboards or reports, are added as `app/<view>.js` (see Example 2).

## 3. Screenshots

All teams, names, tasks and projects are fictional. Mobile shots use iPhone emulation. UI text was translated to English for these screenshots; the shipped template's UI is Korean.

### Example 1 — Work requests (starter schema)

**PC — list view**

![PC list view](docs/screenshots/en/pc-list.png)

**Mobile — dedicated UI, switched on automatically**

<table>
<tr>
<td align="center"><img src="docs/screenshots/en/mobile-login.png" width="200"><br><sub>Sign-in</sub></td>
<td align="center"><img src="docs/screenshots/en/mobile-home.png" width="200"><br><sub>Home summary</sub></td>
<td align="center"><img src="docs/screenshots/en/mobile-list.png" width="200"><br><sub>Card list</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/screenshots/en/mobile-detail.png" width="200"><br><sub>Detail</sub></td>
<td align="center"><img src="docs/screenshots/en/mobile-form.png" width="200"><br><sub>New item</sub></td>
<td align="center"><img src="docs/screenshots/en/mobile-audit.png" width="200"><br><sub>Audit history (admin)</sub></td>
</tr>
</table>

### Example 2 — Project schedule: milestones · WBS Gantt · Kanban (IT services company)

Built by adding two files to the starter: [`schema.json`](examples/project-schedule/schema.json) and a custom view, [`schedule.js`](examples/project-schedule/schedule.js). No server code was changed. See [`examples/project-schedule`](examples/project-schedule/) for details.

**📅 Schedule — milestone cards (D-day) + WBS Gantt chart** (phase summary bars · progress bars · ◆ milestones · today line · overdue marking)

![Milestones and WBS Gantt](docs/screenshots/en/ps-gantt.png)

**🗂 Kanban — Planned · Active · Review · Done** (drag a card to change its status; permissions are enforced by the server)

![Kanban board](docs/screenshots/en/ps-kanban.png)

<table>
<tr>
<td align="center"><img src="docs/screenshots/en/ps-mobile-gantt.png" width="200"><br><sub>Mobile — milestones and schedule bars</sub></td>
<td align="center"><img src="docs/screenshots/en/ps-mobile-kanban.png" width="200"><br><sub>Mobile — Kanban cards by status</sub></td>
</tr>
</table>

## 4. Security and operational benefits of running on your own NAS

### 4-1. Why an internal NAS

| Aspect | External cloud SaaS / no-code tools | NAS app built with this harness |
|---|---|---|
| Where data lives | The vendor's servers | **The `data/` folder on your NAS** — it does not leave the company |
| Who can reach it | Anyone on the internet with an account | **Only your internal network (including office Wi-Fi)**, unless you expose the NAS |
| Customer security contracts | May conflict with "no external cloud" clauses | Runs on your own premises |
| AI or third-party API calls at runtime | Depends on the service | **None** — the finished app never calls an AI (the server code makes no outbound requests) |
| Accounts | Paid per-user accounts, external identity providers | Team-based sign-in plus admin, no external identity provider |
| Cost | Users × monthly subscription | Close to zero if you already own a NAS |
| Export / migration | Depends on the vendor's export features | Copy the `data/` folder (plain JSON files) |
| Vendor shutdown risk | Subject to the vendor | The files stay with you |

### 4-2. Security features built into every app (verified in code)

| Feature | Details |
|---|---|
| Hashed passwords | Admin and team passwords are stored **only as PBKDF2-SHA256 (100,000 iterations) hashes**. The admin password is set by a person with `set_admin_password.py` (8+ characters) and is never shared with the agents |
| Signed tokens | Session tokens are signed with HMAC-SHA256. Changing a password invalidates every saved auto sign-in |
| Server-side permissions | Team users can edit or delete only their own team's items; only an admin can change the owner team. The server rejects the request — this is not just a hidden button |
| Audit history | Create, update (before → after) and delete (full deleted content) are written to `audit.json`, visible to admins only |
| Sign-in log | Team and name are logged; IP address and browser are shown to admins only |
| Concurrent edits | File locking (flock) plus conflict detection (a save is rejected if someone else changed the item first) |
| Automatic backups | The previous state is kept on every save, 30 copies per file |
| Data folder blocked | `data/` cannot be opened over the web (`.htaccess`); all reads go through the API |
| Attachments | Executable extensions (php, exe, js, html, svg, …) are rejected, 25 MB limit (`.user.ini`), downloads go through the API with path traversal blocked |
| Output escaping | Every user-entered value is escaped before it is rendered (XSS protection) |
| No admin files exposed | `.txt .md .py .bat .zip` and similar are blocked over the web; install guides and READMEs are never uploaded to the NAS |
| Test / production separation | The test copy lives in its own folder (`<app>-test/`) with its own data and secret key, and shows a `TEST` badge |
| Production data protection | Update ZIPs contain no `data/` folder, so an update can never overwrite live data |

### 4-3. Safeguards while building

- **Agents never connect to the NAS.** They stop at the ZIP and the install guide; uploading and setting permissions is done by a person.
- **Three human approvals** — spec sign-off, accepting the QA verdict, production release. Nothing moves on without them.
- **An independent QA agent**, separate from the agents that wrote the code, re-runs every check itself. A check that was not run is never reported as passed.
- Adding personal-data fields, changing the format of live data, or bringing in non-standard technology (Docker, a database) is a human decision.

### 4-4. Things to know and recommended settings

- **Reading is open inside the internal network.** Writes (create, edit, delete) check team sign-in and permissions, but the data read API answers without signing in. For confidential data, restrict client IPs in the NAS firewall or add authentication to reads.
- **Use HTTPS.** Web Station serves HTTP by default; set up a certificate in DSM and use HTTPS even internally.
- **Excel features load SheetJS from a CDN.** If user PCs cannot reach the internet, bundle the library under `app/lib/`.
- **Claude sees what you give it while building.** The running app uses no AI, but any spreadsheet you hand over during design is sent to Claude. Share **the header row and fictional or de-identified sample rows** rather than real data.
- This harness is not a security certification. Agree NAS access policy and backups (e.g. Hyper Backup) with your security team.

## 5. How it works — five agents, three approvals

```
Instructions + spreadsheet → ① Spec → [Approval ①] → ② Backend ∥ ③ Frontend → ④ Independent QA → [Approval ②]
           → ⑤ Test ZIP → (a person tests it on a test NAS folder) → [Approval ③] → ⑤ Production ZIP
```

| Step | Agent | What it does | Rules it must follow |
|---|---|---|---|
| ① | Spec architect | Opens the spreadsheet and writes `app-spec.md` and `schema.json` | Anything not in the source material is marked `[assumption]`; at most 4 questions at a time |
| ② | Backend | Always changes `app.php` and `dev_server.py` together | Never only one side; errors are returned as HTTP 200 |
| ③ | Frontend | Custom views, mobile views, user manual | Escape every value; no build tools |
| ④ | Independent QA | Re-runs all checks and rules pass / conditional pass / fail | Does not edit code; anything it could not run is "unverified" |
| ⑤ | Packager | Demo data, install guide, ZIPs (test/production × update/first install) | Never uploads to the NAS |

Small changes, such as adding one or two fields, use a **quick-change mode**: one agent makes the change and QA re-checks only what changed.

**Automated checks**

| Tool | What it checks |
|---|---|
| `tools/static_checks.py` | Architecture rules R1–R30 — required files, schema errors, HTTP 4xx responses, missing escaping, plaintext passwords, mobile rules |
| `tools/parity_test.py` | Sends the same 37-step scenario (sign-in, permissions, conflicts, notes, attachments, import, audit) to the PHP and Python servers and compares the responses |
| `tools/mobile_check.py` | iPhone and Android emulation — horizontal scroll, 16 px input text, 44 px touch targets, back button, PC regression |

## 6. Example prompts

After installing the skill, just ask Claude. Phrases like "internal NAS web app", "like work_review", "build an internal app from this spreadsheet", "web app for our Synology NAS" or "internal management app" point Claude to this skill. Korean trigger phrases (사내 NAS 웹앱, 이 엑셀로 사내 앱, 시놀로지 웹 배포 앱) are listed in the [Korean README](README.md#6-요청-프롬프트-예시).

**Tips** — say ① what you are tracking, ② who uses it (teams, roles), ③ your existing spreadsheet or form (attach it), ④ whether people will use phones, and ⑤ which views you need (Gantt, Kanban, dashboard…). Anything missing is asked during the spec step, at most four questions at a time.

### 6-1. New app — you have a spreadsheet or form

```text
Build an internal NAS web app from the attached equipment-inspection.xlsx.
Production engineering and maintenance enter daily OX results per machine, and log fixes as notes on failed items.
```

```text
Make an internal app from this supplier-claims spreadsheet. I also need a supplier × month matrix board and a weekly PDF report.
Only the quality team can add records; other teams can only view.
```

```text
I want a team issue tracker like work_review. The format is the attached weekly-meeting spreadsheet.
```

### 6-2. New app — instructions only

```text
I want a training request and completion tracker on our NAS.
Each team submits requests; only the HR training coordinator can approve them.
```

```text
Build an equipment loan management app: check-out, return, overdue flag. We will deploy it to our Synology NAS as a web folder.
```

```text
Build an internal management app for meeting decisions and follow-up actions (owner, due date, done) by team.
```

### 6-3. Examples by industry or department

```text
[Manufacturing] Mold repair history — repairs per mold number, shot count, next inspection date, photo attachments.
[Construction] Site safety checklist — site managers tick items and upload photos on their phones; the HQ safety team reviews on PC.
[Logistics] Returns intake and processing — customer, item, reason, stage; manage stages on a Kanban board.
[IT services] Project schedule — milestones, WBS Gantt chart, Kanban board (the same setup as Example 2 in this repo).
[Hospital administration] Medical equipment inspection and calibration schedule — calibration cycle and expiry per device (no patient data).
[Sales] Quote requests and pipeline — customer, sales owner, estimated amount, stage, monthly dashboard.
[HR / general affairs] Mandatory training status — completion and expiry per employee, completion rate by department.
```

### 6-4. Mobile-first apps

```text
Build an equipment fault report app. Operators take a photo and submit it on their phone; maintenance receives and resolves it on PC.
Bottom tabs on mobile, in this order: Report · My reports · Status.
```

### 6-5. Adding views (to an existing or new app)

```text
Add a WBS Gantt chart view to this app. Show milestones as ◆, draw a line for today, and outline overdue tasks in red.
```

```text
Add a Kanban board by status. Drag cards to change status, and have the server block teams without permission.
```

```text
Add an admin dashboard — open and closed counts per team, a monthly trend chart, and a list of overdue items.
```

```text
Make a read-only status board for the large meeting-room monitor, cycling through screens automatically.
```

### 6-6. Changing an existing app (quick-change mode)

```text
Add a "Supplier" select field to our internal NAS web app with options A, B and C. Keep existing data as is.
```

```text
Add "On hold" to the status options and sort the list by due date, ascending, by default.
```

### 6-7. Deployment and checks

```text
QA passed — build the ZIP for the test NAS.
```

```text
Testing on the test NAS is done. Go ahead with the production release. The production folder already exists, so use the update ZIP.
```

```text
Run only the independent QA on this app folder. Review the mobile screenshots too and list defects by severity.
```

```text
After uploading to the NAS I get "Cannot reach the server". I will paste the check.php output — find the cause.
```

## 7. Installation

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

## 8. Quick start — from local run to NAS

In the app folder the harness produced:

```bash
python set_admin_password.py      # admin password (stored as a hash only — once)
앱실행.bat                         # local server → http://localhost:<devPort>/
앱실행_테스트데이터.bat              # run with demo data → http://localhost:<demoPort>/
python build_nas_zip.py --test    # ZIP for the test NAS (<app>-test/, demo data, TEST badge)
python build_nas_zip.py           # production ZIPs — first install (empty data) and update (no data)
```

(`앱실행.bat` = "run app", `앱실행_테스트데이터.bat` = "run app with test data".)

On the NAS (done by a person):

1. DSM Package Center → **Web Station** + **PHP 8.x**; set the web portal backend to **Apache 2.4** so `.htaccess` works
2. Upload the unzipped app folder to `/volume1/web/`
3. Set permissions over SSH
   ```bash
   sudo chown -R http:http /volume1/web/<app>
   sudo chmod -R 755 /volume1/web/<app>
   sudo chmod -R 775 /volume1/web/<app>/data
   ```
4. Open `http://<NAS>/<app>/api/check.php`, confirm every item is OK, then delete `check.php`
5. Confirm `http://<NAS>/<app>/data/config.json` returns **403** (direct data access blocked)
6. From then on, upload **update ZIPs only** (protects live data)

The full procedure and common problems are in [`reference/nas-deploy.md`](skills/nas-webapp-harness/reference/nas-deploy.md) (Korean).

## 9. Requirements

- Dev PC: Python 3.8+ (optional: PHP 8.x CLI for the PHP ↔ Python parity test, Playwright for mobile checks)
- NAS: Synology DSM 7.x, Web Station (Apache 2.4 backend), PHP 7.4+ (8.x recommended)
- User PCs: latest Chrome or Edge, access to the CDN (`cdn.sheetjs.com`) for Excel features — otherwise bundle the library with the app

## 10. Repository layout

```
.claude-plugin/              plugin.json · marketplace.json
skills/nas-webapp-harness/
├── SKILL.md                 Orchestrator (flow · approval gates · prohibitions)
├── agents/                  Instructions for the five agents
├── reference/               Architecture rules R1–R30 · spec/schema format · NAS deployment
├── templates/starter/       A working starter app
├── tools/                   static_checks.py · parity_test.py · mobile_check.py
├── checks/                  Verification checklist A–F · error recovery table
└── tests/test-plan.md       Record of checks run · test scenarios
examples/project-schedule/   Example 2 (schema.json · Gantt & Kanban views · demo data)
docs/screenshots/            README screenshots (en/ = English UI)
```

## 11. FAQ

**Q. Can I use it without a NAS?**
The app runs on your PC with `dev_server.py`. For a team to share it you need an internal server (a NAS or any web server with PHP).

**Q. Are JSON files enough without a database?**
The design targets department-scale internal apps (tens of users, thousands of records). File locking, conflict detection and automatic backups are built in. Far larger data or complex aggregation calls for a separate design with a database.

**Q. Can people connect from outside (home, business trips)?**
By default it is internal-network only. Exposing it to the internet (port forwarding, DDNS) needs its own security review; joining the internal network over VPN is the safer route.

**Q. Can the UI be in English?**
Labels and options in `schema.json` can be in any language. The starter's common UI text (buttons, menus) is Korean, so another language means translating those frontend files as well. The screenshots on this page were taken from copies translated that way.

**Q. Who owns the apps I build?**
You do. This repository (the harness) is MIT-licensed.

## 12. Limitations

- The skill's documents and the generated specs and UI text are in Korean.
- `work_review`, mentioned in the docs as the reference implementation, is the author's internal app and is not included. The skill works with the starter template and reference docs alone.
- Checks on the starter template (parity, static checks, ZIP build, mobile UI) and on Example 2 are recorded in [`tests/test-plan.md`](skills/nas-webapp-harness/tests/test-plan.md) and [`examples/project-schedule/README.md`](examples/project-schedule/README.md). The full five-agent scenario that builds an app end to end has not yet been run.
- The plugin marketplace commands follow this repository's layout; if installation fails, copy the skill folder instead.

---

## Developer

**GPT PARK**
- YouTube: https://www.youtube.com/@AIFACT-GPTPARK
- Website: https://gptparkai.com/

## License

[MIT](LICENSE) © 2026 GPT PARK
