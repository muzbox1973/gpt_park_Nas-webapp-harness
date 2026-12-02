# -*- coding: utf-8 -*-
"""
사내 NAS 웹앱 정적 점검 — 아키텍처 규칙 위반을 코드에서 찾는다 (서버 실행 없음)
  python static_checks.py <앱 폴더>
결과: [오류] 는 반드시 고칠 것 (종료 코드 1), [경고] 는 검토 후 판단
"""
import json, os, re, sys, zipfile

APP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
FIELD_TYPES = {'text', 'longtext', 'date', 'number', 'select', 'multi', 'team', 'bool', 'files'}
CDN_OK = ('cdn.sheetjs.com', 'cdn.jsdelivr.net', 'cdnjs.cloudflare.com', 'unpkg.com')
ERR, WARN = [], []


def p(*a):
    return os.path.join(APP, *a)


def read(*a):
    try:
        with open(p(*a), encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return None


# 1. 필수 파일
for f in ['index.html', 'app', 'api/app.php', 'api/schema.json', 'api/check.php', 'dev_server.py', 'build_nas_zip.py',
          'make_demo_data.py', 'set_admin_password.py', '.htaccess', '.user.ini', 'data/.htaccess', '시놀로지_설치방법.txt', '앱실행.bat', '.gitignore',
          'app/mobile.js', 'app/mobile.css']:
    if not os.path.exists(p(f)):
        ERR.append('필수 파일 없음: ' + f)
for f in ['README.md', 'manual.html', '앱실행_테스트데이터.bat']:
    if not os.path.exists(p(f)):
        WARN.append('권장 파일 없음: ' + f)

# 2. schema.json
sc = None
try:
    sc = json.loads(read('api', 'schema.json') or 'null')
except Exception as e:
    ERR.append('api/schema.json JSON 오류: %s' % e)
if isinstance(sc, dict):
    app = sc.get('app', {})
    if not re.match(r'^[a-z0-9][a-z0-9\-]{1,30}$', str(app.get('slug', ''))):
        ERR.append('app.slug 는 영문 소문자·숫자·하이픈 2~31자 (NAS 폴더 이름): %r' % app.get('slug'))
    teams = sc.get('defaults', {}).get('teams', [])
    tids = [t.get('id') for t in teams]
    if not teams:
        ERR.append('defaults.teams 가 비어 있음 (최소 1개)')
    if len(set(tids)) != len(tids) or any(not re.match(r'^[A-Za-z0-9_\-]{1,40}$', str(t or '')) for t in tids):
        ERR.append('defaults.teams 의 id 가 중복이거나 영문·숫자·_- 이외 문자를 포함')
    cols = sc.get('collections')
    if not isinstance(cols, dict) or not cols:
        ERR.append('collections 가 비어 있음')
        cols = {}
    reserved = {'config', 'access', 'audit', '_auth'}
    for cname, d in cols.items():
        if not re.match(r'^[a-z][a-z0-9_]{1,30}$', cname) or cname in reserved:
            ERR.append('컬렉션 이름 %r — 영문 소문자로 시작, 예약어(config·access·audit) 불가' % cname)
        keys = [f.get('key') for f in d.get('fields', [])]
        if len(set(keys)) != len(keys):
            ERR.append('%s: 필드 key 중복' % cname)
        for k in keys:
            if k in ('id', 'notes', 'createdAt', 'updatedAt', 'createdBy', 'updatedBy', 'lastNoteAt'):
                ERR.append('%s: 필드 key %r 는 시스템 예약어' % (cname, k))
        for f in d.get('fields', []):
            if f.get('type', 'text') not in FIELD_TYPES:
                ERR.append('%s.%s: 알 수 없는 type %r' % (cname, f.get('key'), f.get('type')))
            if f.get('type') in ('select',) and not f.get('options'):
                ERR.append('%s.%s: select 는 options 필요' % (cname, f.get('key')))
            if f.get('type') == 'multi' and not f.get('options') and f.get('source') != 'teams':
                ERR.append('%s.%s: multi 는 options 또는 source:"teams" 필요' % (cname, f.get('key')))
            if not f.get('label'):
                ERR.append('%s.%s: label 없음' % (cname, f.get('key')))
        of = d.get('ownerField')
        if of and not any(f.get('key') == of and f.get('type') == 'team' for f in d.get('fields', [])):
            ERR.append('%s: ownerField %r 는 type "team" 필드여야 함' % (cname, of))
        if not of:
            WARN.append('%s: ownerField 없음 → 등록자 팀(createdBy) 기준으로 권한 판단' % cname)
        for k in d.get('listColumns', []) + ([d['titleField']] if d.get('titleField') else []):
            if k not in keys and k not in ('createdAt', 'updatedAt'):
                ERR.append('%s: listColumns/titleField 의 %r 가 fields 에 없음' % (cname, k))

# 3. PHP API 규칙
php = read('api', 'app.php') or ''
if php:
    if not re.search(r"ini_set\('display_errors',\s*0\)", php):
        ERR.append("api/app.php: ini_set('display_errors', 0) 없음 (오류가 화면에 노출됨)")
    codes = re.findall(r'http_response_code\((\d+)\)', php)
    bad = [c for c in codes if c not in ('200', '404')]
    if bad:
        ERR.append('api/app.php: HTTP %s 응답 사용 — 시놀로지 nginx 가 본문을 바꿔치기함. 오류도 200 + {ok:false, code}' % ','.join(bad))
    m = re.search(r'^\$action\s*=', php, re.M)
    if not m:
        ERR.append('api/app.php: 요청 처리부($action = …)를 찾지 못함')
    elif re.search(r'^\s*function\s+\w+\s*\(', php[m.start():], re.M):
        ERR.append('api/app.php: 요청 처리부 뒤에 함수 정의가 있음 — 모든 함수는 처리부보다 앞에 (opcache 문제)')
    if re.search(r"define\('ADMIN_PW'|ADMIN_PW\s*=|\$password\s*=\s*'[^']{4,}'", php):
        ERR.append('api/app.php: 비밀번호 평문이 코드에 있음 — set_admin_password.py 해시 방식 사용')
    if 'JSON_UNESCAPED_UNICODE' not in php:
        WARN.append('api/app.php: JSON_UNESCAPED_UNICODE 미사용 (한글이 \\uXXXX 로 저장됨)')
    if 'flock' not in php:
        ERR.append('api/app.php: flock 잠금 없이 파일을 씀 (동시 저장 시 데이터 손실)')
    if re.search(r'\becho\s+\$_(GET|POST|REQUEST)', php):
        ERR.append('api/app.php: 요청 값을 그대로 echo (XSS)')

# 4. PHP ↔ Python 동등성 (액션 · 상수)
py = read('dev_server.py') or ''
if php and py:
    pa = set(re.findall(r"case\s+'(\w+)'\s*:\s*respond\(", php))
    m = re.search(r'ACTIONS\s*=\s*\{(.*?)\n\}', py, re.S)
    ya = set(re.findall(r"'(\w+)'\s*:", m.group(1))) if m else set()
    if pa != ya:
        ERR.append('액션 목록 불일치 — PHP 에만: %s / Python 에만: %s' % (sorted(pa - ya) or '-', sorted(ya - pa) or '-'))
    for c in ('TOKEN_TTL', 'REMEMBER_TTL', 'ADMIN_REMEMBER_TTL', 'BACKUP_KEEP', 'ACCESS_KEEP', 'AUDIT_KEEP'):
        a = re.search(r"define\('%s',\s*([^)]+)\)" % c, php)
        b = re.search(r'^%s\s*=\s*(.+?)(\s*#.*)?$' % c, py, re.M)
        if not a or not b:
            ERR.append('상수 %s 가 양쪽에 모두 있어야 함' % c)
        elif eval(a.group(1).replace(' ', '')) != eval(b.group(1).replace(' ', '')):   # noqa: 숫자 식만
            ERR.append('상수 %s 값 불일치: PHP %s / Python %s' % (c, a.group(1), b.group(1)))
    a = re.search(r"define\('BLOCKED_EXT',\s*\[(.*?)\]\)", php)
    b = re.search(r'^BLOCKED_EXT\s*=\s*\{(.*?)\}', py, re.M)
    if a and b and set(re.findall(r"'(\w+)'", a.group(1))) != set(re.findall(r"'(\w+)'", b.group(1))):
        ERR.append('BLOCKED_EXT 불일치 (업로드 차단 확장자)')

# 5. 화면
html = read('index.html') or ''
for src in re.findall(r'<script[^>]+src="([^"]+)"', html) + re.findall(r'<link[^>]+href="([^"]+\.css[^"]*)"', html):
    if src.startswith('http'):
        if not any(h in src for h in CDN_OK):
            WARN.append('index.html: 허용 목록 밖 CDN %s (사내 PC 방화벽 확인)' % src)
        if '@' not in src and not re.search(r'\d+\.\d+', src):
            WARN.append('index.html: CDN 버전 고정 안 됨 %s' % src)
    elif '?v=dev' not in src:
        ERR.append('index.html: 로컬 파일 %s 에 ?v=dev 없음 (업데이트 후 휴대폰 캐시 문제)' % src)
for dp, _, fns in os.walk(p('app')):
    for fn in fns:
        if not fn.endswith('.js'):
            continue
        rel = os.path.relpath(os.path.join(dp, fn), APP)
        js = read(rel) or ''
        if re.search(r'localStorage\.(set|get)Item\(\s*[\'"`]', js):
            WARN.append('%s: 접두어(NS) 없는 localStorage 키 — 운영·테스트 앱이 섞임. lsGet/lsSet 사용' % rel)
        risky = []
        # 한 줄씩: '// safe-text' 표시가 있는 줄(textContent · 엑셀 등 HTML 이 아닌 곳)과 조건식은 건너뜀
        for line in js.split('\n'):
          if 'safe-text' in line:
            continue
          for expr in re.findall(r'\$\{([^{}]{1,120})\}', line):
            e = expr.strip()
            if re.search(r'===|!==|\?', e):
                continue
            if re.search(r'\b(name|title|text|label|detail|orig|by|note|owner|value)\b', e) and not re.match(r'(esc|encodeURIComponent|Number|fmt\w*|\w+\.length|JSON\.stringify)\(', e) and 'esc(' not in e:
                risky.append(e)
        if risky:
            WARN.append('%s: esc() 없이 화면에 넣는 값 %d곳 (XSS 의심) — 예: %s' % (rel, len(risky), ' | '.join(risky[:3])))
        if re.search(r'\beval\(|new Function\(', js):
            ERR.append('%s: eval/new Function 사용' % rel)

# 5-2. 휴대폰 화면
if not re.search(r'<meta[^>]+name="viewport"[^>]+width=device-width', html):
    ERR.append('index.html: viewport meta(width=device-width) 없음 — 휴대폰에서 축소된 PC 화면으로 보임')
for f in ('app/mobile.css', 'app/mobile.js'):
    if f not in html:
        ERR.append('index.html: %s 를 불러오지 않음' % f)
mcss = read('app', 'mobile.css') or ''
if mcss:
    if not re.search(r'body\.mobile\s+input[^{]*\{[^}]*font-size:\s*1[6-9]px', mcss):
        ERR.append('app/mobile.css: 휴대폰 입력칸 글자 16px 이상 규칙 없음 (iPhone 이 입력할 때 화면을 확대함)')
    if 'min-height: 44px' not in mcss and 'min-height:44px' not in mcss:
        ERR.append('app/mobile.css: 누르는 영역 44px 규칙 없음')
    if 'safe-area-inset-bottom' not in mcss:
        WARN.append('app/mobile.css: safe-area 미사용 — 아이폰 홈 표시줄에 하단 탭이 가려질 수 있음')
    css_nc = re.sub(r'/\*.*?\*/', '', mcss, flags=re.S)
    css_nc = re.sub(r'@media[^{]*\{', '', css_nc)
    loose = []
    for sel in re.findall(r'([^{}]+)\{', css_nc):
        for one in sel.split(','):
            one = one.strip()
            if one and not re.match(r'(body\.(mobile|test\.mobile|admin-mode\.mobile)|#m[A-Z]|\.m-|\.lnk|\.chipbtn|\.seg2)', one):
                loose.append(one)
    if loose:
        WARN.append('app/mobile.css: body.mobile 범위 밖 선택자 %d개 (PC 화면에 영향 가능) — 예: %s' % (len(loose), ' | '.join(loose[:3])))
core = read('app', 'core.js') or ''
if 'window.MOB' in core:
    ERR.append("app/core.js: window.MOB 사용 — const 는 window 속성이 아니어서 휴대폰 화면이 켜지지 않음. typeof MOB !== 'undefined' 사용")
for dp, _, fns in os.walk(p('app')):
    for fn in fns:
        if fn.endswith('.js') and fn not in ('core.js', 'mobile.js'):
            rel = os.path.relpath(os.path.join(dp, fn), APP)
            js = read(rel) or ''
            if re.search(r'<table(?![^>]*class="[^"]*list)', js):
                WARN.append('%s: class="list" 없는 표 — 휴대폰에서 카드로 바뀌지 않고 옆으로 넘침 (data-l 도 함께)' % rel)
            for k in re.findall(r'VIEWS\.(\w+)\s*=', js):
                if not re.search(r'VIEWS\.%s\.mobile\s*=|mobile\s*\(\s*main' % k, js):
                    WARN.append('%s: VIEWS.%s 에 휴대폰 화면(mobile) 없음 — PC 화면이 그대로 표시됨. 휴대폰에서 확인 필요' % (rel, k))

# 6. 배포 · 보안 설정
ht = read('.htaccess') or ''
if 'txt|md|py|bat|zip' not in ht.replace(' ', ''):
    ERR.append('.htaccess: 문서·개발 파일(.txt .md .py .bat .zip) 차단 규칙 없음')
if 'Require all denied' not in (read('data', '.htaccess') or ''):
    ERR.append('data/.htaccess: 직접 접근 차단 규칙 없음')
gi = read('.gitignore') or ''
for k in ('data/*', 'api/_admin.php', 'demo_data/', 'dist/'):
    if k not in gi:
        ERR.append('.gitignore 에 %s 없음' % k)
ui = read('.user.ini') or ''
if 'display_errors' not in ui or 'upload_max_filesize' not in ui:
    WARN.append('.user.ini: display_errors / upload_max_filesize 설정 확인')
for doc in ('README.md', '시놀로지_설치방법.txt', 'manual.html'):
    t = read(doc) or ''
    for mm in re.finditer(r'(비밀번호|password|PW)\s*[:：=]\s*[`\'"]?([^\s`\'"<]{4,})', t, re.I):
        if not re.search(r'(set_admin|입력|설정|해시|문의|\.py|없음|x{3,}|\*{3,})', mm.group(2)):
            ERR.append('%s: 비밀번호 값처럼 보이는 문자열이 문서에 있음 → "%s"' % (doc, mm.group(0)[:40]))
left = [f for f in os.listdir(APP) if f.endswith(('.html', '.md')) and re.search(r'\{\{[^}]+\}\}', read(f) or '')]
if left:
    WARN.append('치환되지 않은 {{…}} 자리표시가 남은 문서: %s (앱 내용으로 채울 것)' % ', '.join(sorted(left)))
if os.path.isfile(p('data', 'TEST_MODE')):
    WARN.append('data/TEST_MODE 가 있음 — 개발 PC 운영 data 라면 삭제 (테스트는 demo_data 사용)')

# 7. 만들어 둔 ZIP
dist = p('dist')
if os.path.isdir(dist):
    for z in sorted(os.listdir(dist)):
        if not z.endswith('.zip'):
            continue
        try:
            names = zipfile.ZipFile(os.path.join(dist, z)).namelist()
        except Exception:
            continue
        if '업데이트' in z and any('/data/' in n for n in names):
            ERR.append('dist/%s: 업데이트 ZIP 에 data 폴더가 들어 있음 (운영 데이터 덮어쓰기 위험)' % z)
        if 'TEST' not in z and any(n.endswith('/TEST_MODE') for n in names):
            ERR.append('dist/%s: 운영 ZIP 에 TEST_MODE' % z)
        if any(re.search(r'/[^/]+\.(py|bat|md)$', n) for n in names):
            ERR.append('dist/%s: 개발 파일(.py .bat .md)이 웹 폴더에 포함' % z)

for e in ERR:
    print('[오류]', e)
for w in WARN:
    print('[경고]', w)
print('\n정적 점검: 오류 %d · 경고 %d  (%s)' % (len(ERR), len(WARN), APP))
sys.exit(1 if ERR else 0)
