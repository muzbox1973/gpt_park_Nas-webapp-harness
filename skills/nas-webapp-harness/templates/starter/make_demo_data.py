# -*- coding: utf-8 -*-
"""
테스트용 가상 데이터 만들기 (로컬 · 테스트 NAS 전용) — api/schema.json 을 읽어 필드 형식대로 생성
  python make_demo_data.py                 → demo_data/   (앱실행_테스트데이터.bat 이 사용)
  python make_demo_data.py --out <폴더>    → build_nas_zip.py --test 가 사용
  python make_demo_data.py --n 40          컬렉션별 건수 (기본 24)

· 날짜는 실행일 기준. 필드에 "demo": ["예시1", "예시2"] 가 있으면 그 값에서 고른다.
· 운영 data/ 폴더에는 절대 쓰지 않는다 (TEST_MODE 파일 포함).
"""
import datetime, json, os, random, secrets, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'demo_data')
if '--out' in sys.argv:
    OUT = os.path.abspath(sys.argv[sys.argv.index('--out') + 1])
N = int(sys.argv[sys.argv.index('--n') + 1]) if '--n' in sys.argv else 24
if os.path.abspath(OUT) == os.path.join(ROOT, 'data'):
    sys.exit('[중지] 운영 data/ 폴더에는 가상 데이터를 만들지 않습니다')

with open(os.path.join(ROOT, 'api', 'schema.json'), encoding='utf-8') as f:
    SC = json.load(f)
random.seed(42)
TODAY = datetime.date.today()
NOW = datetime.datetime.now().astimezone().replace(microsecond=0)
TEAMS = SC.get('defaults', {}).get('teams', [])
NAMES = ['김민수', '이서연', '박지훈', '최유진', '정현우', '강하늘', '윤소희', '임재원']
WORDS = ['일정 확인', '현장 점검', '자료 요청', '개선 검토', '회의 결과 공유', '협조 요청', '사양 변경 검토', '납기 조율']


def iso(dt):
    return dt.replace(microsecond=0).isoformat()


def rid(p):
    return p + secrets.token_hex(5)


def val(f, i):
    t = f.get('type', 'text')
    if f.get('demo'):
        v = random.choice(f['demo'])
        return v if t != 'multi' else [v]
    if t == 'text':
        return '%s %s %d' % (f['label'], random.choice(WORDS), i + 1) if f.get('key') in ('title', 'name', 'subject') or f.get('required') else random.choice(NAMES + [''])
    if t == 'longtext':
        return '%s 관련 가상 내용입니다. (테스트 데이터 %d)' % (random.choice(WORDS), i + 1)
    if t == 'date':
        return (TODAY + datetime.timedelta(days=random.randint(-30, 20))).isoformat() if f.get('required') or random.random() < .7 else ''
    if t == 'number':
        return random.randint(1, 500)
    if t == 'bool':
        return random.random() < .3
    if t == 'select':
        return random.choice(f.get('options') or [''])
    if t == 'team':
        return random.choice(TEAMS)['id'] if TEAMS else ''
    if t == 'multi':
        pool = [x['id'] for x in TEAMS] if f.get('source') == 'teams' else (f.get('options') or [])
        return random.sample(pool, k=min(len(pool), random.randint(0, 2)))
    return []   # files


os.makedirs(os.path.join(OUT, 'attachments'), exist_ok=True)
os.makedirs(os.path.join(OUT, 'backup'), exist_ok=True)


def dump(name, obj):
    with open(os.path.join(OUT, name + '.json'), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=4)


dump('config', {'title': SC.get('app', {}).get('title', ''), 'teams': TEAMS, 'updatedAt': iso(NOW)})
audit = []
for col, d in SC['collections'].items():
    items = []
    for i in range(N):
        at = NOW - datetime.timedelta(days=random.randint(0, 30), hours=random.randint(0, 9))
        rec = {'id': rid('r')}
        for f in d['fields']:
            rec[f['key']] = val(f, i)
        team = rec.get(d.get('ownerField', ''), '') or (random.choice(TEAMS)['id'] if TEAMS else '')
        who = {'teamId': team, 'name': random.choice(NAMES)}
        notes = []
        for k in range(random.randint(0, 3)):
            nt = TEAMS[random.randrange(len(TEAMS))]['id'] if TEAMS else ''
            notes.append({'id': rid('n'), 'at': iso(at + datetime.timedelta(hours=k + 1)), 'teamId': nt, 'by': random.choice(NAMES), 'admin': False,
                          'text': '%s — 진행 내용 %d' % (random.choice(WORDS), k + 1)})
        rec.update({'notes': notes, 'createdAt': iso(at), 'updatedAt': iso(at), 'createdBy': who, 'updatedBy': who})
        if notes:
            rec['lastNoteAt'] = notes[-1]['at']
        items.append(rec)
        audit.append({'act': 'create', 'col': col, 'targetId': rec['id'], 'title': str(rec.get(d.get('titleField', ''), '')), 'detail': '',
                      'teamId': who['teamId'], 'name': who['name'], 'admin': False, 'at': iso(at), 'ip': '10.0.0.%d' % random.randint(2, 200)})
    dump(col, {'items': items, 'updatedAt': iso(NOW)})
access = []
for day in range(14, -1, -1):
    for _ in range(random.randint(3, 9)):
        t = random.choice(TEAMS) if TEAMS else {'id': ''}
        at = datetime.datetime.combine(TODAY - datetime.timedelta(days=day), datetime.time(random.randint(8, 18), random.randint(0, 59))).astimezone()
        access.append({'at': iso(at), 'teamId': t['id'], 'name': random.choice(NAMES), 'ip': '10.0.0.%d' % random.randint(2, 200), 'ua': 'Mozilla/5.0 (demo)'})
access.sort(key=lambda e: e['at'])
audit.sort(key=lambda e: e['at'])
dump('access', {'entries': access, 'updatedAt': iso(NOW)})
dump('audit', {'entries': audit, 'updatedAt': iso(NOW)})
with open(os.path.join(OUT, 'TEST_MODE'), 'w', encoding='utf-8') as f:
    f.write('이 파일이 있으면 화면에 TEST 중 표시 — 운영 data 폴더에 두지 말 것\n')
with open(os.path.join(OUT, '.htaccess'), 'w', encoding='utf-8') as f:
    f.write('<IfModule mod_authz_core.c>\n  Require all denied\n</IfModule>\n<IfModule !mod_authz_core.c>\n  Deny from all\n</IfModule>\n')
print('가상 데이터 생성: %s (컬렉션 %d개 × %d건)' % (OUT, len(SC['collections']), N))
