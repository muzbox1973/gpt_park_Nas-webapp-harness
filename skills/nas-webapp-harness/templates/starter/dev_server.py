# -*- coding: utf-8 -*-
"""
사내 NAS 웹앱 — 로컬 개발/테스트 서버 (PHP 없이 실행, 외부 패키지 없음)
  python dev_server.py [port] [--lan] [--data <폴더>]

api/app.php 와 같은 요청·응답 규약을 Python 으로 구현한다.
api/schema.json 과 data/ 형식을 공유하므로 로컬 data/ 를 그대로 NAS 로 옮길 수 있다.
※ api/app.php 를 고치면 이 파일도 반드시 같이 고친다 (tools/parity_test.py 로 확인).
"""
import base64, glob, hashlib, hmac, json, os, re, secrets, shutil, sys, threading, time
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, quote, unquote
from email.parser import BytesParser
from email.policy import HTTP

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, 'data')
if '--data' in sys.argv:
    DATA = os.path.abspath(sys.argv[sys.argv.index('--data') + 1])
ATT = os.path.join(DATA, 'attachments')
BAK = os.path.join(DATA, 'backup')
AUTH = os.path.join(DATA, '_auth.php')
SCHEMA_FILE = os.path.join(ROOT, 'api', 'schema.json')
ADMIN_FILE = os.path.join(ROOT, 'api', '_admin.php')
TOKEN_TTL = 12 * 3600
REMEMBER_TTL = 180 * 86400
ADMIN_REMEMBER_TTL = 90 * 86400
BACKUP_KEEP = 30
ACCESS_KEEP = 20000
AUDIT_KEEP = 50000
BLOCKED_EXT = {'php', 'phtml', 'php3', 'php4', 'php5', 'phar', 'cgi', 'pl', 'sh', 'exe', 'bat', 'cmd', 'js', 'html', 'htm', 'svg'}
FIELD_TYPES = ('text', 'longtext', 'date', 'number', 'select', 'multi', 'team', 'bool', 'files')
NUM_RE = re.compile(r'^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$')
LOCK = threading.RLock()

for d in (DATA, ATT, BAK):
    os.makedirs(d, exist_ok=True)


class ApiError(Exception):
    def __init__(self, code, msg, **extra):
        super().__init__(msg)
        self.code, self.msg, self.extra = code, msg, extra


def fail(code, msg, **extra):
    raise ApiError(code, msg, **extra)


def now_iso():
    return datetime.now().astimezone().replace(microsecond=0).isoformat()


def rhex(n):
    return secrets.token_hex(n)


def g(a, k, default=None):
    return a.get(k, default) if isinstance(a, dict) else default


def sv(v, n):
    if isinstance(v, bool) or not isinstance(v, (str, int)):
        return ''
    return str(v).strip()[:n]


def clean_date(v):
    return v if isinstance(v, str) and re.match(r'^\d{4}-\d{2}-\d{2}$', v) else ''


def clean_id(v, prefix):
    v = re.sub(r'[^A-Za-z0-9_\-]', '', v) if isinstance(v, str) else ''
    return v[:40] if v else prefix + rhex(5)


# ───────── 파일 저장 ─────────
def fpath(name):
    return os.path.join(DATA, name + '.json')


def read_json(name, default):
    p = fpath(name)
    if not os.path.isfile(p):
        return default
    try:
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else default
    except Exception:
        return default


def with_file(name, default, fn, backup=True):
    """잠금 → 읽기 → (백업) → 수정 → 쓰기. fn(data) 의 반환값을 돌려준다"""
    with LOCK:
        p = fpath(name)
        raw = ''
        if os.path.isfile(p):
            with open(p, encoding='utf-8') as f:
                raw = f.read()
        data = None
        if raw:
            try:
                data = json.loads(raw)
            except Exception:
                data = None
            if backup:
                with open(os.path.join(BAK, '%s_%s.json' % (name, datetime.now().strftime('%Y%m%d_%H%M%S'))), 'w', encoding='utf-8') as f:
                    f.write(raw)
                baks = sorted(glob.glob(os.path.join(BAK, name + '_*.json')))
                for o in baks[:max(0, len(baks) - BACKUP_KEEP)]:
                    os.remove(o)
        if not isinstance(data, dict):
            data = json.loads(json.dumps(default))
        ret = fn(data)
        data['updatedAt'] = now_iso()
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        os.replace(tmp, p)
        return ret


# ───────── 스키마 · 설정 ─────────
def schema():
    try:
        with open(SCHEMA_FILE, encoding='utf-8') as f:
            s = json.load(f)
    except Exception:
        s = None
    if not isinstance(s, dict) or not isinstance(s.get('collections'), dict):
        fail(500, 'api/schema.json 을 읽을 수 없습니다')
    return s


def col_def(col):
    cols = schema()['collections']
    if not isinstance(col, str) or col not in cols:
        fail(400, '알 수 없는 컬렉션')
    return cols[col]


def get_config():
    s = schema()
    c = read_json('config', {})
    title = sv(c.get('title', ''), 80)
    src = c['teams'] if isinstance(c.get('teams'), list) and c['teams'] else g(s.get('defaults', {}), 'teams', [])
    teams = []
    for t in src:
        if not isinstance(t, dict):
            continue
        tid = clean_id(t.get('id'), 't')
        teams.append({'id': tid, 'name': sv(t.get('name', ''), 40) or tid, 'div': sv(t.get('div', ''), 40)})
    return {'title': title or str(g(s.get('app', {}), 'title', '사내 웹앱')), 'teams': teams}


def team_ids(cfg):
    return [t['id'] for t in cfg['teams']]


def team_name(cfg, tid):
    for t in cfg['teams']:
        if t['id'] == tid:
            return t['name']
    return str(tid)


# ───────── 인증 ─────────
def auth_text(a):
    return '<?php exit; ?>\n' + json.dumps(a, ensure_ascii=False, indent=4)


def read_auth():
    a = None
    if os.path.isfile(AUTH):
        with open(AUTH, encoding='utf-8') as f:
            raw = f.read()
        if '\n' in raw:
            try:
                a = json.loads(raw.split('\n', 1)[1])
            except Exception:
                a = None
    if not isinstance(a, dict):
        a = {}
    if not a.get('secret'):
        a['secret'] = rhex(32)
        write_auth(a)
    if not isinstance(a.get('teams'), dict):
        a['teams'] = {}
    return a


def write_auth(a):
    with LOCK:
        with open(AUTH, 'w', encoding='utf-8') as f:
            f.write(auth_text(a))


def hash_pw(pw):
    salt = rhex(16)
    return 'pbkdf2$100000$%s$%s' % (salt, hashlib.pbkdf2_hmac('sha256', str(pw).encode(), salt.encode(), 100000, 32).hex())


def verify_pw(pw, stored):
    p = str(stored or '').split('$')
    if len(p) != 4 or p[0] != 'pbkdf2' or not p[1].isdigit() or int(p[1]) < 1:
        return False
    h = hashlib.pbkdf2_hmac('sha256', str(pw).encode(), p[2].encode(), int(p[1]), 32).hex()
    return hmac.compare_digest(h, p[3])


def admin_hash():
    """api/_admin.php 의  return 'pbkdf2$...';  에서 해시만 읽는다"""
    if not os.path.isfile(ADMIN_FILE):
        return ''
    with open(ADMIN_FILE, encoding='utf-8') as f:
        m = re.search(r"return\s+'([^']+)'", f.read())
    return m.group(1) if m else ''


def b64u(b):
    return base64.urlsafe_b64encode(b).decode().rstrip('=')


def b64ud(s):
    return base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))


def make_token(role, team_id, name, secret, ttl=TOKEN_TTL, fp=None):
    d = {'r': role, 't': team_id, 'n': name, 'e': int(time.time()) + ttl}
    if fp is not None:
        d['f'] = fp
    payload = b64u(json.dumps(d, ensure_ascii=False, separators=(',', ':')).encode())
    return payload + '.' + hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def parse_token(tok, secret):
    if not isinstance(tok, str) or '.' not in tok:
        return None
    payload, sig = tok.split('.', 1)
    if not hmac.compare_digest(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest(), sig):
        return None
    try:
        d = json.loads(b64ud(payload))
    except Exception:
        return None
    if not isinstance(d, dict) or int(d.get('e', 0)) < time.time():
        return None
    return d


def pw_fp(auth, tid):
    return hashlib.sha256(str(auth['teams'].get(tid, '')).encode()).hexdigest()[:12]


def admin_fp(auth):
    return hmac.new(auth['secret'].encode(), admin_hash().encode(), hashlib.sha256).hexdigest()[:12]


def is_admin_tok(b, auth):
    a = parse_token(g(b, 'adminToken'), auth['secret'])
    return a is not None and a.get('r') == 'admin'


def who(b, auth):
    t = parse_token(g(b, 'token'), auth['secret'])
    is_team = t is not None and t.get('r') == 'team'
    is_admin = is_admin_tok(b, auth)
    if not is_team and not is_admin:
        fail(401, '접속자 확인이 필요합니다', authRequired='team')
    return {'admin': is_admin, 'teamId': str(t.get('t', '')) if is_team else '', 'name': str(t.get('n', '')) if is_team else '관리자'}


def require_admin(b, auth):
    if not is_admin_tok(b, auth):
        fail(401, '관리자 로그인이 필요합니다', authRequired='admin')


# ───────── 레코드 정규화 ─────────
def clean_number(v):
    if isinstance(v, bool) or v is None or v == '':
        return None
    if isinstance(v, str):
        v = v.strip()
        if not NUM_RE.match(v):
            return None
    elif not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except Exception:
        return None
    if f != f or f in (float('inf'), float('-inf')):
        return None
    return int(f) if f.is_integer() and abs(f) < 1e15 else f


def clean_files(arr):
    out = []
    if not isinstance(arr, list):
        return out
    for a in arr:
        if not isinstance(a, dict):
            continue
        name = os.path.basename(str(a.get('name', '')))
        if not name or name.startswith('.'):
            continue
        size = a.get('size', 0)
        try:
            size = int(size) if not isinstance(size, bool) else int(size)
        except Exception:
            size = 0
        out.append({'name': name, 'orig': sv(a.get('orig', name), 200), 'size': size})
    return out


def clean_field(f, v, cfg):
    t = f.get('type', 'text')
    opts = f['options'] if isinstance(f.get('options'), list) else []
    if f.get('source') == 'teams':
        opts = team_ids(cfg)
    if t == 'longtext':
        return sv(v, int(f.get('max', 5000)))
    if t == 'date':
        return clean_date(v)
    if t == 'number':
        return clean_number(v)
    if t == 'bool':
        return v is True or (type(v) is int and v == 1) or v in ('1', 'true')
    if t == 'select':
        return v if isinstance(v, str) and v in opts else (opts[0] if opts else '')
    if t == 'team':
        return v if isinstance(v, str) and v in team_ids(cfg) else ''
    if t == 'multi':
        r = []
        if isinstance(v, list):
            for x in v:
                if isinstance(x, str) and x in opts and x not in r:
                    r.append(x)
        return r
    if t == 'files':
        return clean_files(v)
    return sv(v, int(f.get('max', 200)))


def is_empty(v):
    return v is None or v == '' or v == [] or v is False


def clean_record(d, src, cfg):
    r = {}
    for f in d['fields']:
        v = clean_field(f, g(src, f['key']), cfg)
        if f.get('required') and f.get('type') != 'bool' and is_empty(v):
            fail(400, f['label'] + ' 항목은 필수입니다')
        r[f['key']] = v
    return r


def can_edit(u, d, rec):
    if u['admin']:
        return True
    of = d.get('ownerField')
    if of:
        return str(rec.get(of, '')) == u['teamId']
    return str(g(rec.get('createdBy', {}), 'teamId', '')) == u['teamId']


def rec_title(d, rec):
    tf = d.get('titleField', '')
    return sv(rec.get(tf, ''), 120) if tf else ''


def show_val(f, v, cfg):
    t = f.get('type', 'text')
    if t == 'team':
        return '-' if v == '' else team_name(cfg, v)
    if t == 'multi':
        return ', '.join(team_name(cfg, x) if f.get('source') == 'teams' else x for x in v) if v else '-'
    if t == 'files':
        return '%d개' % len(v)
    if t == 'bool':
        return '예' if v else '아니오'
    if v is None or v == '':
        return '-'
    return (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))[:60]


def jcmp(v):
    return json.dumps(v, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def rec_diff(d, old, new, cfg):
    ch = []
    for f in d['fields']:
        k = f['key']
        if jcmp(old.get(k)) != jcmp(new.get(k)):
            ch.append('%s: %s → %s' % (f['label'], show_val(f, old.get(k, ''), cfg), show_val(f, new.get(k, ''), cfg)))
    return ' / '.join(ch)


# ───────── 이력 ─────────
def audit(u, act, col, target_id='', title='', detail='', snap=None):
    a = {'act': act, 'col': col, 'targetId': target_id, 'title': title, 'detail': detail,
         'teamId': u['teamId'], 'name': u['name'], 'admin': u['admin']}
    if snap is not None:
        a['snap'] = snap
    return a


def add_audit(a, ctx):
    a['at'] = now_iso()
    a['ip'] = ctx['ip']

    def fn(d):
        if not isinstance(d.get('entries'), list):
            d['entries'] = []
        d['entries'].append(a)
        d['entries'] = d['entries'][-AUDIT_KEEP:]
    with_file('audit', {'entries': []}, fn, False)


def add_access(e):
    def fn(d):
        if not isinstance(d.get('entries'), list):
            d['entries'] = []
        d['entries'].append(e)
        d['entries'] = d['entries'][-ACCESS_KEEP:]
    with_file('access', {'entries': []}, fn, False)


def since_iso(days):
    try:
        days = int(days)
    except Exception:
        days = 14
    days = max(1, min(3650, days))
    return (datetime.now().astimezone() - timedelta(days=days)).replace(microsecond=0).isoformat()


def find_idx(items, rid):
    for i, x in enumerate(items):
        if isinstance(x, dict) and x.get('id') == rid:
            return i
    return -1


# ───────── 액션 ─────────
def act_load():
    cfg = get_config()
    auth = read_auth()
    s = schema()
    teams = [dict(t, locked=t['id'] in auth['teams']) for t in cfg['teams']]
    data = {}
    for col in s['collections']:
        d = read_json(col, {'items': []})
        data[col] = d['items'] if isinstance(d.get('items'), list) else []
    return {'ok': True, 'app': s.get('app', {}), 'schema': {'collections': s['collections']},
            'config': {'title': cfg['title'], 'teams': teams}, 'data': data,
            'serverTime': now_iso(), 'writable': os.access(DATA, os.W_OK),
            'test': os.path.isfile(os.path.join(DATA, 'TEST_MODE')), 'adminReady': admin_hash() != ''}


def act_login(b, ctx):
    auth = read_auth()
    sec = auth['secret']
    if b.get('role') == 'admin':
        h = admin_hash()
        if not h:
            fail(403, '관리자 비밀번호가 설정되지 않았습니다 (set_admin_password.py)')
        rem = parse_token(b.get('remember'), sec)
        by_rem = rem is not None and rem.get('r') == 'adminrem' and rem.get('f') == admin_fp(auth)
        if not by_rem and not verify_pw(str(b.get('password', '') or ''), h):
            time.sleep(0.4)
            fail(401, '관리자 비밀번호가 올바르지 않습니다')
        u = {'admin': True, 'teamId': '', 'name': '관리자'}
        return {'ok': True, 'token': make_token('admin', '', '관리자', sec),
                'remember': make_token('adminrem', '', '관리자', sec, ADMIN_REMEMBER_TTL, admin_fp(auth)),
                '_audit': audit(u, 'login', 'admin', '', '관리자 로그인', '관리자 PC 자동 인증' if by_rem else '비밀번호 입력')}
    cfg = get_config()
    tid = str(b.get('teamId', '') or '')
    if tid not in team_ids(cfg):
        fail(404, '팀을 찾을 수 없습니다')
    name = sv(b.get('name', ''), 20)
    rem = parse_token(b.get('remember'), sec)
    by_rem = rem is not None and rem.get('r') == 'teamrem' and rem.get('t') == tid and rem.get('f') == pw_fp(auth, tid)
    if by_rem and not name:
        name = str(rem.get('n', ''))
    if not name and g(schema().get('app', {}), 'requireName', True):
        fail(400, '이름을 입력하세요')
    if tid in auth['teams'] and not by_rem and not is_admin_tok(b, auth):
        if not verify_pw(str(b.get('password', '') or ''), auth['teams'][tid]):
            time.sleep(0.4)
            fail(401, '팀 비밀번호가 올바르지 않습니다')
    add_access({'at': now_iso(), 'teamId': tid, 'name': name, 'ip': ctx['ip'], 'ua': ctx['ua'][:200]})
    return {'ok': True, 'token': make_token('team', tid, name, sec),
            'remember': make_token('teamrem', tid, name, sec, REMEMBER_TTL, pw_fp(auth, tid)),
            'me': {'teamId': tid, 'name': name}}


def act_save_record(b, ctx):
    u = who(b, read_auth())
    col = str(b.get('col', '') or '')
    d_ = col_def(col)
    cfg = get_config()
    src = b.get('record')
    if not isinstance(src, dict):
        fail(400, '잘못된 요청 형식')
    clean = clean_record(d_, src, cfg)
    of = d_.get('ownerField')
    base = str(b.get('baseUpdatedAt', '') or '')
    rid = str(src.get('id', '') or '')

    def fn(d):
        if not isinstance(d.get('items'), list):
            d['items'] = []
        idx = find_idx(d['items'], rid) if rid else -1
        now = now_iso()
        if idx < 0:
            if of and not u['admin']:
                clean[of] = u['teamId']
            if of and clean[of] == '':
                fail(400, '등록팀을 선택하세요')
            rec = dict({'id': clean_id('', 'r')}, **clean)
            rec.update({'notes': [], 'createdAt': now, 'updatedAt': now,
                        'createdBy': {'teamId': u['teamId'], 'name': u['name']}, 'updatedBy': {'teamId': u['teamId'], 'name': u['name']}})
            d['items'].append(rec)
            return {'ok': True, 'record': rec, '_audit': audit(u, 'create', col, rec['id'], rec_title(d_, rec), '')}
        old = d['items'][idx]
        if not can_edit(u, d_, old):
            fail(403, '등록한 팀(또는 관리자)만 수정할 수 있습니다')
        if base and base != str(old.get('updatedAt', '')):
            fail(409, '다른 사람이 먼저 수정했습니다. 새로고침 후 다시 시도하세요')
        if of and not u['admin']:
            clean[of] = str(old.get(of, ''))
        rec = dict(old)
        rec.update(clean)
        rec.update({'updatedAt': now, 'updatedBy': {'teamId': u['teamId'], 'name': u['name']}})
        d['items'][idx] = rec
        diff = rec_diff(d_, old, rec, cfg)
        return {'ok': True, 'record': rec, '_audit': audit(u, 'update', col, rid, rec_title(d_, rec), diff) if diff else None}
    return with_file(col, {'items': []}, fn)


def act_delete_record(b, ctx):
    u = who(b, read_auth())
    col = str(b.get('col', '') or '')
    d_ = col_def(col)
    rid = str(b.get('id', '') or '')

    def fn(d):
        if not isinstance(d.get('items'), list):
            d['items'] = []
        i = find_idx(d['items'], rid)
        if i < 0:
            fail(404, '항목을 찾을 수 없습니다')
        x = d['items'][i]
        if not can_edit(u, d_, x):
            fail(403, '등록한 팀(또는 관리자)만 삭제할 수 있습니다')
        del d['items'][i]
        return {'ok': True, '_audit': audit(u, 'delete', col, rid, rec_title(d_, x), '', x)}
    return with_file(col, {'items': []}, fn)


def act_add_note(b, ctx):
    u = who(b, read_auth())
    col = str(b.get('col', '') or '')
    col_def(col)
    rid = str(b.get('id', '') or '')
    text = sv(b.get('text', ''), 3000)
    if not text:
        fail(400, '내용을 입력하세요')

    def fn(d):
        if not isinstance(d.get('items'), list):
            d['items'] = []
        i = find_idx(d['items'], rid)
        if i < 0:
            fail(404, '항목을 찾을 수 없습니다')
        n = {'id': clean_id('', 'n'), 'at': now_iso(), 'teamId': u['teamId'], 'by': u['name'], 'admin': u['admin'], 'text': text}
        if not isinstance(d['items'][i].get('notes'), list):
            d['items'][i]['notes'] = []
        d['items'][i]['notes'].append(n)
        d['items'][i]['lastNoteAt'] = n['at']
        return {'ok': True, 'note': n, '_audit': audit(u, 'note', col, rid, '', text[:100])}
    return with_file(col, {'items': []}, fn)


def act_delete_note(b, ctx):
    u = who(b, read_auth())
    col = str(b.get('col', '') or '')
    col_def(col)
    rid = str(b.get('id', '') or '')
    nid = str(b.get('noteId', '') or '')

    def fn(d):
        if not isinstance(d.get('items'), list):
            d['items'] = []
        i = find_idx(d['items'], rid)
        if i < 0:
            fail(404, '항목을 찾을 수 없습니다')
        notes = d['items'][i].get('notes') if isinstance(d['items'][i].get('notes'), list) else []
        j = find_idx(notes, nid)
        if j < 0:
            fail(404, '메모를 찾을 수 없습니다')
        n = notes[j]
        if not u['admin'] and not (n.get('teamId') == u['teamId'] and n.get('by') == u['name']):
            fail(403, '작성자(또는 관리자)만 삭제할 수 있습니다')
        del notes[j]
        d['items'][i]['notes'] = notes
        return {'ok': True, '_audit': audit(u, 'deleteNote', col, rid, '', str(n.get('text', ''))[:100], n)}
    return with_file(col, {'items': []}, fn)


def act_import_records(b, ctx):
    auth = read_auth()
    require_admin(b, auth)
    u = who(b, auth)
    col = str(b.get('col', '') or '')
    d_ = col_def(col)
    cfg = get_config()
    rows = b.get('records')
    if not isinstance(rows, list) or not rows:
        fail(400, '등록할 행이 없습니다')
    if len(rows) > 5000:
        fail(400, '한 번에 5,000행까지 등록할 수 있습니다')
    clean = []
    for n, r in enumerate(rows):
        if not isinstance(r, dict):
            continue
        for fd in d_['fields']:
            if fd.get('required') and fd.get('type') != 'bool' and is_empty(clean_field(fd, r.get(fd['key']), cfg)):
                fail(400, '%d번째 행: %s 항목은 필수입니다' % (n + 1, fd['label']))
        clean.append(clean_record(d_, r, cfg))

    def fn(d):
        if not isinstance(d.get('items'), list):
            d['items'] = []
        now = now_iso()
        for c in clean:
            rec = dict({'id': clean_id('', 'r')}, **c)
            rec.update({'notes': [], 'createdAt': now, 'updatedAt': now,
                        'createdBy': {'teamId': '', 'name': '관리자(일괄 등록)'}, 'updatedBy': {'teamId': '', 'name': '관리자(일괄 등록)'}})
            d['items'].append(rec)
        return len(clean)
    cnt = with_file(col, {'items': []}, fn)
    return {'ok': True, 'count': cnt, '_audit': audit(u, 'import', col, '', '엑셀 일괄 등록', '%d건' % cnt)}


def act_save_config(b, ctx):
    auth = read_auth()
    require_admin(b, auth)
    u = who(b, auth)
    old = get_config()
    title = sv(b.get('title', ''), 80)
    teams, seen = [], set()
    for t in b.get('teams') if isinstance(b.get('teams'), list) else []:
        if not isinstance(t, dict):
            continue
        name = sv(t.get('name', ''), 40)
        if not name:
            continue
        tid = clean_id(t.get('id'), 't')
        if tid in seen:
            fail(400, '팀 ID 중복: ' + tid)
        seen.add(tid)
        teams.append({'id': tid, 'name': name, 'div': sv(t.get('div', ''), 40)})
    if not teams:
        fail(400, '팀을 1개 이상 등록하세요')

    def fn(d):
        d['title'] = title
        d['teams'] = teams
    with_file('config', {}, fn)
    on = [t['name'] for t in old['teams']]
    nn = [t['name'] for t in teams]
    det = []
    if old['title'] != title and title:
        det.append('제목: %s → %s' % (old['title'], title))
    add = [x for x in nn if x not in on]
    rm = [x for x in on if x not in nn]
    if add:
        det.append('팀 추가: ' + ', '.join(add))
    if rm:
        det.append('팀 삭제: ' + ', '.join(rm))
    return {'ok': True, '_audit': audit(u, 'config', 'config', '', '설정 저장', ' / '.join(det))}


def act_set_team_password(b, ctx):
    auth = read_auth()
    require_admin(b, auth)
    u = who(b, auth)
    cfg = get_config()
    tid = str(b.get('teamId', '') or '')
    if tid not in team_ids(cfg):
        fail(404, '팀을 찾을 수 없습니다')
    pw = str(b.get('password', '') or '')
    if not pw:
        auth['teams'].pop(tid, None)
    else:
        if len(pw) < 4:
            fail(400, '비밀번호는 4자 이상')
        auth['teams'][tid] = hash_pw(pw)
    write_auth(auth)
    return {'ok': True, '_audit': audit(u, 'password', 'config', tid, team_name(cfg, tid), '비밀번호 해제' if not pw else '비밀번호 설정')}


def act_access_log(b, ctx):
    auth = read_auth()
    who(b, auth)
    admin = is_admin_tok(b, auth)
    since = since_iso(b.get('days', 14))
    d = read_json('access', {'entries': []})
    rows = []
    for e in d.get('entries') if isinstance(d.get('entries'), list) else []:
        if str(e.get('at', '')) < since:
            continue
        if not admin:
            e = {k: v for k, v in e.items() if k not in ('ip', 'ua')}
        rows.append(e)
    return {'ok': True, 'entries': rows}


def act_audit_log(b, ctx):
    require_admin(b, read_auth())
    since = since_iso(b.get('days', 30))
    d = read_json('audit', {'entries': []})
    return {'ok': True, 'entries': [e for e in (d.get('entries') if isinstance(d.get('entries'), list) else []) if str(e.get('at', '')) >= since]}


def act_delete_file(b, ctx):
    who(b, read_auth())
    name = os.path.basename(str(b.get('name', '') or ''))
    if not name or name.startswith('.'):
        fail(400, '잘못된 파일')
    for col in schema()['collections']:
        d = read_json(col, {'items': []})
        for x in d.get('items') if isinstance(d.get('items'), list) else []:
            for v in x.values():
                if isinstance(v, list) and any(isinstance(a, dict) and a.get('name') == name for a in v):
                    return {'ok': True, 'kept': True}
    p = os.path.join(ATT, name)
    if os.path.isfile(p):
        os.remove(p)
    return {'ok': True}


ACTIONS = {
    'login': act_login,
    'saveRecord': act_save_record,
    'deleteRecord': act_delete_record,
    'addNote': act_add_note,
    'deleteNote': act_delete_note,
    'importRecords': act_import_records,
    'saveConfig': act_save_config,
    'setTeamPassword': act_set_team_password,
    'accessLog': act_access_log,
    'auditLog': act_audit_log,
    'deleteFile': act_delete_file,
}

# NAS 의 .htaccess 와 같은 차단 규칙
BLOCK_RE = re.compile(r'(^/data/|^/demo_data/|^/dist/|^/_|/\.|\.(txt|md|py|bat|zip|bak|log)$|secrets)', re.I)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        if self.path.split('?')[0].endswith(('.html', '.js', '.css', '/')):
            self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def _json(self, obj):
        b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _ctx(self):
        return {'ip': self.client_address[0], 'ua': self.headers.get('User-Agent', '') or ''}

    def _blocked(self):
        p = unquote(urlparse(self.path).path)
        if BLOCK_RE.search(p) or p.startswith('/api/') and not p.startswith('/api/app.php') and p != '/api/schema.json':
            self.send_response(403)
            self.end_headers()
            self.wfile.write(b'Forbidden')
            return True
        return False

    def do_GET(self):
        u = urlparse(self.path)
        if u.path.endswith('/api/app.php'):
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if q.get('action') == 'download':
                return self._download(q)
            if q.get('action') == 'load':
                try:
                    return self._json(act_load())
                except ApiError as e:
                    return self._json(dict({'ok': False, 'code': e.code, 'error': e.msg}, **e.extra))
            return self._json({'ok': False, 'code': 405, 'error': '허용되지 않은 요청'})
        if self._blocked():
            return
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        if not u.path.endswith('/api/app.php'):
            self.send_response(404)
            self.end_headers()
            return
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        action = q.get('action', '')
        try:
            if action == 'upload':
                return self._json(self._upload())
            n = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(n).decode('utf-8', 'replace')
            try:
                body = json.loads(raw)
            except Exception:
                body = None
            if not isinstance(body, dict) or not raw.lstrip().startswith('{'):
                fail(400, '잘못된 요청 형식')
            if action not in ACTIONS:
                fail(400, '알 수 없는 action')
            ret = ACTIONS[action](body, self._ctx())
            au = ret.pop('_audit', None) if isinstance(ret, dict) else None
            if au:
                add_audit(au, self._ctx())
            self._json(ret)
        except ApiError as e:
            self._json(dict({'ok': False, 'code': e.code, 'error': e.msg}, **e.extra))
        except Exception as e:  # noqa
            self._json({'ok': False, 'code': 500, 'error': '서버 오류: %s' % e})

    def _upload(self):
        n = int(self.headers.get('Content-Length') or 0)
        raw = self.rfile.read(n)
        if n > 25 * 1024 * 1024:
            fail(400, '업로드 오류 (파일 크기 초과)')
        msg = BytesParser(policy=HTTP).parsebytes(b'Content-Type: ' + (self.headers.get('Content-Type') or '').encode() + b'\r\n\r\n' + raw)
        fields, fobj = {}, None
        if msg.is_multipart():
            for part in msg.iter_parts():
                nm = part.get_param('name', header='content-disposition')
                if part.get_filename() is not None:
                    fobj = (part.get_filename(), part.get_payload(decode=True) or b'')
                elif nm:
                    fields[nm] = (part.get_payload(decode=True) or b'').decode('utf-8', 'replace')
        who({'token': fields.get('token', ''), 'adminToken': fields.get('adminToken', '')}, read_auth())
        if not fobj or not fobj[0]:
            fail(400, '업로드 오류 (파일 없음)')
        filename, data = fobj
        orig = os.path.basename(filename.replace('\\', '/'))
        dot = orig.rfind('.')
        stem, ext = (orig, '') if dot <= 0 else (orig[:dot], orig[dot + 1:].lower())
        if ext in BLOCKED_EXT:
            fail(400, '허용되지 않는 파일 형식')
        safe = re.sub(r'[^\w\s.\-()]', '_', stem)
        name = '%s_%s_%s%s' % (datetime.now().strftime('%Y%m%d_%H%M%S'), rhex(3), safe[:80], '.' + ext if ext else '')
        with open(os.path.join(ATT, name), 'wb') as out:
            out.write(data)
        return {'ok': True, 'name': name, 'orig': orig, 'size': len(data)}

    def _download(self, q):
        name = os.path.basename(q.get('f', ''))
        p = os.path.join(ATT, name)
        if not name or name.startswith('.') or not os.path.isfile(p):
            self.send_response(404)
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(b'File not found')
            return
        orig = os.path.basename(q.get('n') or name)
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Disposition', "attachment; filename=\"%s\"; filename*=UTF-8''%s" % (quote(orig), quote(orig)))
        self.send_header('Content-Length', str(os.path.getsize(p)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        with open(p, 'rb') as fh:
            shutil.copyfileobj(fh, self.wfile)


if __name__ == '__main__':
    args, skip = [], False
    for a in sys.argv[1:]:
        if skip:
            skip = False
            continue
        if a == '--data':
            skip = True
            continue
        if not a.startswith('--'):
            args.append(a)
    port = int(args[0]) if args else int(g(schema().get('app', {}), 'devPort', 8765))
    host = '0.0.0.0' if '--lan' in sys.argv else '127.0.0.1'
    if not admin_hash():
        print('[주의] 관리자 비밀번호 미설정 — python set_admin_password.py 실행')
    print('개발 서버: http://localhost:%d/  (%s)  data=%s' % (port, '사내망 공개' if host == '0.0.0.0' else '이 PC 전용', DATA))
    ThreadingHTTPServer((host, port), Handler).serve_forever()
