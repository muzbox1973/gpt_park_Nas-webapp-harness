# -*- coding: utf-8 -*-
"""
시놀로지 NAS 업로드용 ZIP 만들기 → dist/ (한 번에 두 개)
  python build_nas_zip.py          운영    <slug>/       → http://<NAS>/<slug>/
  python build_nas_zip.py --test   테스트  <slug>-test/  → http://<NAS>/<slug>-test/  (가상 데이터 · 'TEST 중' 표시)

  ① <slug>_NAS_업데이트_YYYYMMDD.zip   data 폴더 없음 — 평소 업데이트는 이것만 (운영 데이터 덮어쓸 위험 없음)
  ② <slug>_NAS_최초설치_YYYYMMDD.zip   data 폴더 포함(빈 폴더 · 접근 차단 파일, 테스트는 가상 데이터) — 처음 한 번만

slug · 제목은 api/schema.json 의 app.slug / app.title 에서 읽는다.
"""
import datetime, json, os, subprocess, sys, tempfile, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
TEST = '--test' in sys.argv
with open(os.path.join(ROOT, 'api', 'schema.json'), encoding='utf-8') as f:
    APP = json.load(f).get('app', {})
SLUG = APP.get('slug') or 'app'
TITLE = APP.get('title') or SLUG
TOP = (SLUG + '-test/') if TEST else (SLUG + '/')

# 웹에 올라가는 것: 화면(html · app/) · API(api/) · 서버 설정(.htaccess · .user.ini)
ROOT_FILES = ['.htaccess', '.user.ini']
WEB_DIRS = ['app', 'api']
DENY_EXT = ('.py', '.bat', '.cmd', '.txt', '.md', '.zip', '.bak', '.log', '.pyc')
DATA_DIRS = ['data/', 'data/attachments/', 'data/backup/']
DEMO_FILES = ['config.json', 'access.json', 'audit.json', 'TEST_MODE']

stamp = datetime.date.today().strftime('%Y%m%d')
ver = datetime.datetime.now().strftime('%Y%m%d%H%M')
os.makedirs(os.path.join(ROOT, 'dist'), exist_ok=True)


def web_files():
    files = [f for f in os.listdir(ROOT) if f.endswith('.html')] + [f for f in ROOT_FILES if os.path.isfile(os.path.join(ROOT, f))]
    for d in WEB_DIRS:
        for dp, dns, fns in os.walk(os.path.join(ROOT, d)):
            dns[:] = [x for x in dns if not x.startswith(('.', '_', '__'))]
            for fn in fns:
                if fn.endswith(DENY_EXT) or fn.startswith('secrets'):
                    continue
                files.append(os.path.relpath(os.path.join(dp, fn), ROOT).replace(os.sep, '/'))
    return sorted(set(files))


def out_path(kind):
    out = os.path.join(ROOT, 'dist', '%s_%sNAS_%s_%s.zip' % (SLUG, 'TEST_' if TEST else '', kind, stamp))
    try:   # 같은 이름 ZIP 을 다른 프로그램이 열고 있으면 시각을 붙인 새 이름으로
        open(out, 'ab').close()
    except PermissionError:
        out = out[:-4] + datetime.datetime.now().strftime('_%H%M.zip')
    return out


def build(kind, with_data):
    out = out_path(kind)
    files = web_files()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(zipfile.ZipInfo(TOP), '')
        dirs = sorted({f.rsplit('/', 1)[0] + '/' for f in files if '/' in f})
        for d in dirs + (DATA_DIRS if with_data else []):
            z.writestr(zipfile.ZipInfo(TOP + d), '')
        for f in files:
            src = os.path.join(ROOT, f.replace('/', os.sep))
            if f.endswith('.html'):   # 화면 파일 주소에 버전 → 업로드 후 예전 파일(캐시)을 쓰지 않음
                with open(src, encoding='utf-8') as fp:
                    z.writestr(TOP + f, fp.read().replace('?v=dev', '?v=' + ver))
            else:
                z.write(src, TOP + f)
        if with_data:
            z.write(os.path.join(ROOT, 'data', '.htaccess'), TOP + 'data/.htaccess')
            if TEST:
                with tempfile.TemporaryDirectory() as tmp:
                    subprocess.run([sys.executable, os.path.join(ROOT, 'make_demo_data.py'), '--out', tmp], check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
                    for f in sorted(os.listdir(tmp)):
                        if f.endswith('.json') or f == 'TEST_MODE':
                            z.write(os.path.join(tmp, f), TOP + 'data/' + f)
        guide = os.path.join(ROOT, '시놀로지_설치방법.txt')
        if os.path.isfile(guide):   # 설치 가이드는 웹 폴더 밖 (업로드하지 않음)
            with open(guide, encoding='utf-8') as fp:
                z.writestr('시놀로지_설치방법(업로드하지 말 것).txt', fp.read().replace('{{SLUG}}', TOP.rstrip('/')).replace('{{TITLE}}', TITLE))
    check(out, with_data)
    print('%s  %d bytes  data 폴더: %s' % (out, os.path.getsize(out), '포함' if with_data else '없음'))
    return out


def check(out, with_data):
    """만든 ZIP 자체 점검 — 하나라도 어기면 ZIP 을 지우고 중지"""
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        errs = []
        if with_data != any(n.startswith(TOP + 'data/') for n in names):
            errs.append('data 폴더 포함 여부가 ZIP 종류와 다름')
        if not TEST and any(n.endswith('/TEST_MODE') for n in names):
            errs.append('운영 ZIP 에 TEST_MODE 가 들어 있음')
        if TOP + 'api/_admin.php' not in names:
            errs.append('api/_admin.php 없음 → python set_admin_password.py 먼저 실행')
        for n in names:
            if n.startswith(TOP) and (n.endswith(DENY_EXT) or '/secrets' in n):
                errs.append('올리면 안 되는 파일: ' + n)
        for n in names:
            if n.startswith(TOP) and n.endswith('.html') and '?v=dev' in z.read(n).decode('utf-8', 'ignore'):
                errs.append('캐시 방지 버전 치환 누락: ' + n)
    if errs:
        os.remove(out)
        sys.exit('[중지] ' + out + '\n  - ' + '\n  - '.join(errs))


build('업데이트', False)
build('최초설치', True)
