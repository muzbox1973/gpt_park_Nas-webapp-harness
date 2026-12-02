# -*- coding: utf-8 -*-
"""
PHP(api/app.php) ↔ Python(dev_server.py) 동등성 테스트
  python parity_test.py <앱 폴더>            (php CLI 가 있어야 PHP 쪽도 실행 · 없으면 Python 만 시나리오 검증)
  python parity_test.py <앱 폴더> --keep     임시 폴더를 지우지 않음 (실패 원인 조사용)

· 앱 폴더를 임시 폴더 두 곳에 복사해서 실행한다 — 원본 data/ · api/_admin.php 는 건드리지 않는다.
· 같은 시나리오(로그인 · 권한 · 등록 · 충돌 · 메모 · 첨부 · 일괄 등록 · 이력)를 양쪽에 보내고
  ① 단계별 기대 결과(ok / code)  ② 두 서버 응답의 동일성(시각 · ID · 토큰은 정규화)  을 확인한다.
종료 코드: 0 = 통과, 1 = 실패
"""
import hashlib, json, os, secrets, shutil, socket, subprocess, sys, tempfile, time, urllib.request, uuid

APP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else '.')
KEEP = '--keep' in sys.argv
ADMIN_PW = 'parity-' + secrets.token_hex(4)
VOLATILE = {'token', 'remember', 'id', 'at', 'createdAt', 'updatedAt', 'serverTime', 'lastNoteAt', 'targetId', 'ip', 'ua',
            'adminToken', 'baseUpdatedAt', 'noteId'}
SKIP_COPY = {'data', 'demo_data', 'dist', '.git', '__pycache__', 'tests', '_removed_data'}


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def copy_app(dst):
    shutil.copytree(APP, dst, ignore=lambda d, names: [n for n in names if n in SKIP_COPY or n.startswith('secrets') or n == '_admin.php'])
    os.makedirs(os.path.join(dst, 'data', 'attachments'), exist_ok=True)
    os.makedirs(os.path.join(dst, 'data', 'backup'), exist_ok=True)
    salt = secrets.token_hex(16)
    h = 'pbkdf2$100000$%s$%s' % (salt, hashlib.pbkdf2_hmac('sha256', ADMIN_PW.encode(), salt.encode(), 100000, 32).hex())
    with open(os.path.join(dst, 'api', '_admin.php'), 'w', encoding='utf-8') as f:
        f.write("<?php\nreturn '%s';\n" % h)


def wait(port):
    for _ in range(60):
        try:
            socket.create_connection(('127.0.0.1', port), 0.3).close()
            return True
        except OSError:
            time.sleep(0.2)
    return False


class Srv:
    def __init__(self, name, base):
        self.name, self.base, self.vars = name, base, {}

    def req(self, method, action, body=None, raw=None, multipart=None):
        url = '%s/api/app.php?action=%s' % (self.base, action)
        headers = {}
        data = None
        if multipart:
            bnd = uuid.uuid4().hex
            parts = []
            for k, v in multipart['fields'].items():
                parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (bnd, k, v)).encode())
            fn, content = multipart['file']
            parts.append(('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\nContent-Type: application/octet-stream\r\n\r\n' % (bnd, fn)).encode() + content + b'\r\n')
            parts.append(('--%s--\r\n' % bnd).encode())
            data = b''.join(parts)
            headers['Content-Type'] = 'multipart/form-data; boundary=' + bnd
        elif raw is not None:
            data = raw.encode()
            headers['Content-Type'] = 'application/json'
        elif body is not None:
            data = json.dumps(body, ensure_ascii=False).encode()
            headers['Content-Type'] = 'application/json'
        r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=30)
        b = r.read()
        try:
            return r.status, json.loads(b.decode('utf-8'))
        except Exception:
            return r.status, b

    def get(self, path):
        try:
            r = urllib.request.urlopen(self.base + path, timeout=10)
            return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b''


def norm(v):
    if isinstance(v, dict):
        return {k: ('<v>' if k in VOLATILE and v[k] not in ('', None) else norm(x)) for k, x in sorted(v.items())}
    if isinstance(v, list):
        return [norm(x) for x in v]
    if isinstance(v, str) and len(v) > 16 and v[:8].isdigit() and v[8] == '_':   # 첨부 저장명 20261022_120000_abcdef_원본
        return '<file>' + v.split('_', 3)[-1]
    return v


def sample_record(d, teams, bad=False):
    r = {}
    for f in d['fields']:
        t = f.get('type', 'text')
        if bad and f.get('required') and t != 'bool':
            continue
        r[f['key']] = {'text': '시험 ' + f['label'], 'longtext': '여러 줄\n내용', 'date': '2026-10-01', 'number': '12.5',
                       'bool': True, 'select': (f.get('options') or [''])[-1], 'team': teams[0],
                       'multi': (teams[:2] if f.get('source') == 'teams' else (f.get('options') or [])[:2]), 'files': []}.get(t, '')
    return r


def scenario(sc):
    teams = [t['id'] for t in sc.get('defaults', {}).get('teams', [])]
    if len(teams) < 2:
        sys.exit('[중지] schema.json defaults.teams 에 팀이 2개 이상 있어야 시나리오를 돌릴 수 있습니다')
    col = list(sc['collections'])[0]
    d = sc['collections'][col]
    has_req = any(f.get('required') and f.get('type') != 'bool' for f in d['fields'])
    of = d.get('ownerField')
    req_name = sc.get('app', {}).get('requireName', True)
    S = []   # (이름, 함수(srv) → (status, json), 기대 code(0 = ok))

    def post(action, body_fn, **kw):
        return lambda s: s.req('POST', action, body_fn(s), **kw)
    S.append(('load', lambda s: s.req('GET', 'load'), 0))
    S.append(('관리자 로그인 실패', post('login', lambda s: {'role': 'admin', 'password': 'wrong'}), 401))
    S.append(('관리자 로그인', post('login', lambda s: {'role': 'admin', 'password': ADMIN_PW}), 0, 'admin'))
    S.append(('설정 저장', post('saveConfig', lambda s: {'adminToken': s.vars['admin'], 'title': '동등성 시험', 'teams': sc['defaults']['teams']}), 0))
    S.append(('팀 비밀번호 설정', post('setTeamPassword', lambda s: {'adminToken': s.vars['admin'], 'teamId': teams[0], 'password': 'pass1234'}), 0))
    S.append(('팀A 비밀번호 없이', post('login', lambda s: {'teamId': teams[0], 'name': '가나다'}), 401))
    S.append(('팀A 로그인', post('login', lambda s: {'teamId': teams[0], 'name': '가나다', 'password': 'pass1234'}), 0, 'A'))
    if req_name:
        S.append(('팀B 이름 없이', post('login', lambda s: {'teamId': teams[1], 'name': ''}), 400))
    S.append(('팀B 로그인', post('login', lambda s: {'teamId': teams[1], 'name': '라마바'}), 0, 'B'))
    S.append(('없는 팀', post('login', lambda s: {'teamId': 'zz_none', 'name': 'x'}), 404))
    S.append(('토큰 없이 저장', post('saveRecord', lambda s: {'col': col, 'record': sample_record(d, teams)}), 401))
    if has_req:
        S.append(('필수 누락', post('saveRecord', lambda s: {'token': s.vars['A'], 'col': col, 'record': sample_record(d, teams, bad=True)}), 400))
    S.append(('없는 컬렉션', post('saveRecord', lambda s: {'token': s.vars['A'], 'col': 'zz_none', 'record': {}}), 400))
    S.append(('A 등록', post('saveRecord', lambda s: {'token': s.vars['A'], 'col': col, 'record': sample_record(d, teams)}), 0, 'rec'))
    S.append(('B 가 A 항목 수정', post('saveRecord', lambda s: {'token': s.vars['B'], 'col': col, 'record': dict(s.vars['rec'], id=s.vars['rec']['id']), 'baseUpdatedAt': s.vars['rec']['updatedAt']}), 403 if of else 403))
    S.append(('A 수정', post('saveRecord', lambda s: {'token': s.vars['A'], 'col': col, 'record': dict(s.vars['rec'], **{d['fields'][0]['key']: '수정됨'}), 'baseUpdatedAt': s.vars['rec']['updatedAt']}), 0, 'rec2'))
    S.append(('A 옛 기준으로 수정(충돌)', post('saveRecord', lambda s: {'token': s.vars['A'], 'col': col, 'record': s.vars['rec'], 'baseUpdatedAt': s.vars['rec']['updatedAt'] + 'x'}), 409))
    S.append(('B 메모', post('addNote', lambda s: {'token': s.vars['B'], 'col': col, 'id': s.vars['rec']['id'], 'text': ' B 의 메모 '}), 0, 'note'))
    S.append(('빈 메모', post('addNote', lambda s: {'token': s.vars['B'], 'col': col, 'id': s.vars['rec']['id'], 'text': '   '}), 400))
    S.append(('A 가 B 메모 삭제', post('deleteNote', lambda s: {'token': s.vars['A'], 'col': col, 'id': s.vars['rec']['id'], 'noteId': s.vars['note']['id']}), 403))
    S.append(('B 메모 삭제', post('deleteNote', lambda s: {'token': s.vars['B'], 'col': col, 'id': s.vars['rec']['id'], 'noteId': s.vars['note']['id']}), 0))
    S.append(('첨부 업로드', lambda s: s.req('POST', 'upload', multipart={'fields': {'token': s.vars['A']}, 'file': ('보고서 1.txt', '첨부 내용 abc'.encode())}), 0, 'file'))
    S.append(('차단 확장자', lambda s: s.req('POST', 'upload', multipart={'fields': {'token': s.vars['A']}, 'file': ('x.php', b'<?php echo 1;')}), 400))
    S.append(('토큰 없는 업로드', lambda s: s.req('POST', 'upload', multipart={'fields': {}, 'file': ('a.txt', b'a')}), 401))
    S.append(('팀 토큰으로 일괄 등록', post('importRecords', lambda s: {'token': s.vars['A'], 'col': col, 'records': [sample_record(d, teams)]}), 401))
    S.append(('일괄 등록', post('importRecords', lambda s: {'adminToken': s.vars['admin'], 'col': col, 'records': [sample_record(d, teams), sample_record(d, teams)]}), 0))
    if has_req:
        S.append(('일괄 등록 필수 누락', post('importRecords', lambda s: {'adminToken': s.vars['admin'], 'col': col, 'records': [sample_record(d, teams, bad=True)]}), 400))
    S.append(('접속 기록(팀)', post('accessLog', lambda s: {'token': s.vars['A'], 'days': 7}), 0))
    S.append(('사용 이력(팀) 거부', post('auditLog', lambda s: {'token': s.vars['A']}), 401))
    S.append(('사용 이력(관리자)', post('auditLog', lambda s: {'adminToken': s.vars['admin'], 'days': 7}), 0))
    S.append(('B 가 A 항목 삭제', post('deleteRecord', lambda s: {'token': s.vars['B'], 'col': col, 'id': s.vars['rec']['id']}), 403))
    S.append(('A 삭제', post('deleteRecord', lambda s: {'token': s.vars['A'], 'col': col, 'id': s.vars['rec']['id']}), 0))
    S.append(('없는 항목 삭제', post('deleteRecord', lambda s: {'token': s.vars['A'], 'col': col, 'id': 'r_none'}), 404))
    S.append(('알 수 없는 action', post('nope', lambda s: {}), 400))
    S.append(('깨진 JSON', lambda s: s.req('POST', 'login', raw='{bad'), 400))
    S.append(('배열 본문', lambda s: s.req('POST', 'login', raw='[1,2]'), 400))
    S.append(('마지막 load', lambda s: s.req('GET', 'load'), 0))
    return S


def main():
    with open(os.path.join(APP, 'api', 'schema.json'), encoding='utf-8') as f:
        sc = json.load(f)
    tmp = tempfile.mkdtemp(prefix='parity_')
    procs, srvs = [], []
    try:
        py_root = os.path.join(tmp, 'py')
        copy_app(py_root)
        pp = free_port()
        procs.append(subprocess.Popen([sys.executable, 'dev_server.py', str(pp)], cwd=py_root, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE))
        srvs.append(Srv('python', 'http://127.0.0.1:%d' % pp))
        php = shutil.which('php')
        if php:
            php_root = os.path.join(tmp, 'php')
            copy_app(php_root)
            hp = free_port()
            procs.append(subprocess.Popen([php, '-S', '127.0.0.1:%d' % hp, '-t', php_root], cwd=php_root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            srvs.append(Srv('php', 'http://127.0.0.1:%d' % hp))
        else:
            print('[알림] php CLI 없음 — Python 서버 시나리오만 검증 (동등성 비교 생략)')
        for s in srvs:
            if not wait(int(s.base.rsplit(':', 1)[1])):
                sys.exit('[중지] %s 서버가 시작되지 않음' % s.name)
        fails = 0
        steps = scenario(sc)
        for st in steps:
            name, fn, expect = st[0], st[1], st[2]
            save = st[3] if len(st) > 3 else None
            res = []
            for s in srvs:
                try:
                    status, j = fn(s)
                except Exception as e:  # noqa
                    status, j = 0, {'ok': False, 'code': -1, 'error': 'EXC %s' % e}
                res.append((s, status, j))
                got = 0 if isinstance(j, dict) and j.get('ok') else (j.get('code') if isinstance(j, dict) else -2)
                if status != 200 or got != expect:
                    fails += 1
                    print('✗ [%s] %s — 기대 %s, 결과 HTTP %s / %s' % (s.name, name, expect or 'ok', status, json.dumps(j, ensure_ascii=False)[:300] if isinstance(j, dict) else j[:200]))
                if save and isinstance(j, dict) and j.get('ok'):
                    s.vars[save] = {'admin': j.get('token'), 'A': j.get('token'), 'B': j.get('token')}.get(save) if save in ('admin', 'A', 'B') else (j.get('record') or j.get('note') or j)
                    if save == 'rec2':
                        s.vars['rec'] = j['record']
            if len(res) == 2 and isinstance(res[0][2], dict) and isinstance(res[1][2], dict):
                a, b = norm(res[0][2]), norm(res[1][2])
                if a != b:
                    fails += 1
                    print('≠ %s — 두 서버 응답이 다름\n   python: %s\n   php   : %s' % (name, json.dumps(a, ensure_ascii=False)[:600], json.dumps(b, ensure_ascii=False)[:600]))
        # 첨부 다운로드 · 차단 경로
        for s in srvs:
            fv = s.vars.get('file') or {}
            st, body = s.get('/api/app.php?action=download&f=%s&n=x.txt' % urllib.request.quote(fv.get('name', 'none')))
            if st != 200 or body != '첨부 내용 abc'.encode():
                fails += 1
                print('✗ [%s] 첨부 다운로드 실패 (HTTP %s)' % (s.name, st))
            st, _ = s.get('/api/app.php?action=download&f=../data/_auth.php')
            if st != 404:
                fails += 1
                print('✗ [%s] 경로 조작 다운로드가 차단되지 않음 (HTTP %s)' % (s.name, st))
            if s.name == 'python':   # PHP 내장 서버는 .htaccess 를 읽지 않으므로 Python 쪽만
                for p in ('/data/config.json', '/data/_auth.php', '/dev_server.py', '/시놀로지_설치방법.txt', '/api/_admin.php'):
                    st, _ = s.get(urllib.request.quote(p))
                    if st != 403:
                        fails += 1
                        print('✗ [python] %s 이 차단되지 않음 (HTTP %s)' % (p, st))
        print('\n%s — 시나리오 %d단계 × 서버 %d개 (%s)' % ('통과' if not fails else '실패 %d건' % fails, len(steps), len(srvs), ', '.join(s.name for s in srvs)))
        return 1 if fails else 0
    finally:
        for p in procs:
            p.terminate()
        if KEEP:
            print('임시 폴더 유지:', tmp)
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
