<?php
// ══════════════════════════════════════════════════════════════
//  사내 NAS 웹앱 — 단일 API (시놀로지 Web Station + PHP, DB 없음 · JSON 파일 저장)
//
//  GET  ?action=load                         설정 · 스키마 · 모든 컬렉션 데이터
//  GET  ?action=download&f=<저장명>&n=<원본명> 첨부 다운로드
//  POST ?action=upload  (multipart: file, token, adminToken)
//  POST ?action=<이름>   (JSON 본문)  login | saveRecord | deleteRecord | addNote | deleteNote |
//                        importRecords | saveConfig | setTeamPassword | accessLog | auditLog | deleteFile
//
//  ※ dev_server.py 가 같은 규약을 Python 으로 구현한다 (로컬 테스트용).
//    둘은 api/schema.json 과 data/ 형식을 공유하므로 항상 함께 수정한다.
//  ※ 응답은 오류도 HTTP 200 + {ok:false, code, error}
//    (시놀로지 nginx 가 4xx/5xx 본문을 자체 오류 페이지로 바꿔치기하기 때문)
// ══════════════════════════════════════════════════════════════
ini_set('display_errors', 0);
error_reporting(E_ALL);

define('ROOT_DIR', dirname(__DIR__));
define('DATA_DIR', ROOT_DIR . '/data');
define('ATT_DIR', DATA_DIR . '/attachments');
define('BAK_DIR', DATA_DIR . '/backup');
define('AUTH_FILE', DATA_DIR . '/_auth.php');
define('SCHEMA_FILE', __DIR__ . '/schema.json');
define('ADMIN_FILE', __DIR__ . '/_admin.php');   // set_admin_password.py 가 만드는 관리자 비밀번호 해시 (평문 없음)
define('TOKEN_TTL', 12 * 3600);
define('REMEMBER_TTL', 180 * 86400);
define('ADMIN_REMEMBER_TTL', 90 * 86400);
define('BACKUP_KEEP', 30);
define('ACCESS_KEEP', 20000);
define('AUDIT_KEEP', 50000);
define('BLOCKED_EXT', ['php', 'phtml', 'php3', 'php4', 'php5', 'phar', 'cgi', 'pl', 'sh', 'exe', 'bat', 'cmd', 'js', 'html', 'htm', 'svg']);
define('FIELD_TYPES', ['text', 'longtext', 'date', 'number', 'select', 'multi', 'team', 'bool', 'files']);
define('JF', JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | (defined('JSON_INVALID_UTF8_SUBSTITUTE') ? JSON_INVALID_UTF8_SUBSTITUTE : 0));

// mbstring 이 꺼진 PHP 프로파일 대비
if (!function_exists('mb_substr')) {
    function mb_substr($s, $start, $len = null) {
        preg_match_all('/./us', (string)$s, $m);
        return implode('', $len === null ? array_slice($m[0], $start) : array_slice($m[0], $start, $len));
    }
}
// 치명적 오류도 JSON 으로
register_shutdown_function(function () {
    $e = error_get_last();
    if ($e && in_array($e['type'], [E_ERROR, E_PARSE, E_CORE_ERROR, E_COMPILE_ERROR], true) && !headers_sent()) {
        http_response_code(200);
        header('Content-Type: application/json; charset=utf-8');
        echo json_encode(['ok' => false, 'code' => 500, 'error' => 'PHP 오류: ' . $e['message'] . ' (' . basename($e['file']) . ':' . $e['line'] . ')'], JSON_UNESCAPED_UNICODE);
    }
});
@date_default_timezone_set('Asia/Seoul');

// ───────────────────────── 공통 ─────────────────────────
function out($arr) {
    $j = json_encode($arr, JF);
    if ($j === false) fail(500, '서버 오류: JSON 변환 실패');
    echo $j;
    exit;
}
function fail($code, $msg, $extra = []) {
    http_response_code(200);
    echo json_encode(array_merge(['ok' => false, 'code' => $code, 'error' => $msg], $extra), JF);
    exit;
}
function nowIso() { return date('c'); }
function rhex($n) { return bin2hex(random_bytes($n)); }
function g($a, $k, $def = null) { return (is_array($a) && array_key_exists($k, $a)) ? $a[$k] : $def; }
function isList($a) { return is_array($a) && ($a === [] || array_keys($a) === range(0, count($a) - 1)); }
function isDict($a) { return is_array($a) && ($a === [] || !isList($a)); }
function strip($s) { return preg_replace('/^\s+|\s+$/u', '', (string)$s); }
// 문자열·정수만 받는다 (실수·불리언·배열은 '' — dev_server.py 와 결과를 맞추기 위함)
function sv($v, $n) { return (is_string($v) || is_int($v)) ? mb_substr(strip((string)$v), 0, $n) : ''; }
function cleanDate($v) { return (is_string($v) && preg_match('/^\d{4}-\d{2}-\d{2}$/', $v)) ? $v : ''; }
function cleanId($v, $prefix) {
    $v = is_string($v) ? preg_replace('/[^A-Za-z0-9_\-]/', '', $v) : '';
    return $v === '' ? $prefix . rhex(5) : mb_substr($v, 0, 40);
}

// ───────────────────────── 파일 저장 ─────────────────────────
function fpath($name) { return DATA_DIR . '/' . $name . '.json'; }
function readJson($name, $default) {
    $p = fpath($name);
    if (!is_file($p)) return $default;
    $d = json_decode((string)@file_get_contents($p), true);
    return isDict($d) ? $d : $default;
}
// 잠금 → 읽기 → (백업) → 수정 → 쓰기. $fn(&$data) 의 반환값을 그대로 돌려준다
function withFile($name, $default, callable $fn, $backup = true) {
    $path = fpath($name);
    if (!is_dir(DATA_DIR) || (!is_writable(DATA_DIR) && !(is_file($path) && is_writable($path))))
        fail(500, 'data 폴더 쓰기 권한 없음 (설치 가이드 3단계 참고)');
    $fp = @fopen($path, 'c+');
    if (!$fp) fail(500, '데이터 파일 열기 실패 (' . $name . '.json)');
    flock($fp, LOCK_EX);
    $raw = stream_get_contents($fp);
    $data = null;
    if ($raw !== false && $raw !== '') {
        $data = json_decode($raw, true);
        if ($backup) {
            @file_put_contents(BAK_DIR . '/' . $name . '_' . date('Ymd_His') . '.json', $raw);
            $baks = glob(BAK_DIR . '/' . $name . '_*.json') ?: [];
            if (count($baks) > BACKUP_KEEP) {
                sort($baks);
                foreach (array_slice($baks, 0, count($baks) - BACKUP_KEEP) as $o) @unlink($o);
            }
        }
    }
    if (!isDict($data)) $data = $default;
    $ret = $fn($data);
    $data['updatedAt'] = nowIso();
    $json = json_encode($data, JF | JSON_PRETTY_PRINT);
    if ($json === false) { flock($fp, LOCK_UN); fclose($fp); fail(500, '서버 오류: JSON 변환 실패'); }
    ftruncate($fp, 0);
    rewind($fp);
    fwrite($fp, $json);
    fflush($fp);
    flock($fp, LOCK_UN);
    fclose($fp);
    return $ret;
}

// ───────────────────────── 스키마 · 설정 ─────────────────────────
function schema() {
    static $s = null;
    if ($s === null) {
        $s = json_decode((string)@file_get_contents(SCHEMA_FILE), true);
        if (!isDict($s) || !isDict(g($s, 'collections'))) fail(500, 'api/schema.json 을 읽을 수 없습니다');
    }
    return $s;
}
function colDef($col) {
    $cols = schema()['collections'];
    if (!is_string($col) || !isset($cols[$col])) fail(400, '알 수 없는 컬렉션');
    return $cols[$col];
}
function getConfig() {
    $s = schema();
    $c = readJson('config', []);
    $title = sv(g($c, 'title', ''), 80);
    $teams = [];
    $src = isList(g($c, 'teams')) && count($c['teams']) ? $c['teams'] : g(g($s, 'defaults', []), 'teams', []);
    foreach ($src as $t) {
        if (!is_array($t)) continue;
        $id = cleanId(g($t, 'id'), 't');
        $teams[] = ['id' => $id, 'name' => sv(g($t, 'name', ''), 40) ?: $id, 'div' => sv(g($t, 'div', ''), 40)];
    }
    return ['title' => $title !== '' ? $title : (string)g(g($s, 'app', []), 'title', '사내 웹앱'), 'teams' => $teams];
}
function teamIds($cfg) { return array_map(function ($t) { return $t['id']; }, $cfg['teams']); }
function teamName($cfg, $id) {
    foreach ($cfg['teams'] as $t) if ($t['id'] === $id) return $t['name'];
    return (string)$id;
}

// ───────────────────────── 인증 ─────────────────────────
// _auth.php : 첫 줄 PHP exit 태그로 웹 열람 차단, 둘째 줄부터 JSON
function authJson($a) {
    if (isset($a['teams']) && is_array($a['teams'])) $a['teams'] = (object)$a['teams'];
    return "<?php exit; ?>\n" . json_encode($a, JF | JSON_PRETTY_PRINT);
}
function readAuth() {
    $a = null;
    if (is_file(AUTH_FILE)) {
        $raw = (string)@file_get_contents(AUTH_FILE);
        $pos = strpos($raw, "\n");
        $a = $pos === false ? null : json_decode(substr($raw, $pos + 1), true);
    }
    if (!isDict($a)) $a = [];
    if (!is_string(g($a, 'secret')) || $a['secret'] === '') {
        $a['secret'] = rhex(32);
        if (@file_put_contents(AUTH_FILE, authJson($a), LOCK_EX) === false)
            $a['secret'] = hash('sha256', __DIR__ . php_uname());   // 권한 설정 전 임시값
    }
    if (!isset($a['teams']) || !is_array($a['teams'])) $a['teams'] = [];
    return $a;
}
function writeAuth($a) {
    if (@file_put_contents(AUTH_FILE, authJson($a), LOCK_EX) === false) fail(500, '인증 파일 쓰기 실패 (data 폴더 권한 확인)');
}
// Python hashlib.pbkdf2_hmac('sha256', pw, salt, iter, 32).hex() 와 동일
function hashPw($pw) {
    $salt = rhex(16);
    return 'pbkdf2$100000$' . $salt . '$' . hash_pbkdf2('sha256', (string)$pw, $salt, 100000, 64);
}
function verifyPw($pw, $stored) {
    $p = explode('$', (string)$stored);
    if (count($p) !== 4 || $p[0] !== 'pbkdf2' || intval($p[1]) < 1) return false;
    return hash_equals($p[3], hash_pbkdf2('sha256', (string)$pw, $p[2], intval($p[1]), 64));
}
function adminHash() {
    if (!is_file(ADMIN_FILE)) return '';
    $h = @include ADMIN_FILE;
    return is_string($h) ? $h : '';
}
function b64u($s) { return rtrim(strtr(base64_encode($s), '+/', '-_'), '='); }
function b64ud($s) { return base64_decode(strtr($s, '-_', '+/')); }
function makeToken($role, $teamId, $name, $secret, $ttl = TOKEN_TTL, $fp = null) {
    $d = ['r' => $role, 't' => $teamId, 'n' => $name, 'e' => time() + $ttl];
    if ($fp !== null) $d['f'] = $fp;
    $payload = b64u(json_encode($d, JF));
    return $payload . '.' . hash_hmac('sha256', $payload, $secret);
}
function parseToken($tok, $secret) {
    if (!is_string($tok) || strpos($tok, '.') === false) return null;
    list($payload, $sig) = explode('.', $tok, 2);
    if (!hash_equals(hash_hmac('sha256', $payload, $secret), $sig)) return null;
    $d = json_decode((string)b64ud($payload), true);
    if (!isDict($d) || intval(g($d, 'e', 0)) < time()) return null;
    return $d;
}
// 비밀번호 지문 — 비밀번호가 바뀌면 저장된 자동 접속(remember)이 무효화된다
function pwFp($auth, $tid) { return substr(hash('sha256', (string)g($auth['teams'], $tid, '')), 0, 12); }
function adminFp($auth) { return substr(hash_hmac('sha256', adminHash(), $auth['secret']), 0, 12); }
function isAdminTok($b, $auth) {
    $a = parseToken(g($b, 'adminToken'), $auth['secret']);
    return $a !== null && g($a, 'r') === 'admin';
}
// 요청자 — 팀 토큰 또는 관리자 토큰 필수
function who($b, $auth) {
    $t = parseToken(g($b, 'token'), $auth['secret']);
    $isTeam = $t !== null && g($t, 'r') === 'team';
    $isAdmin = isAdminTok($b, $auth);
    if (!$isTeam && !$isAdmin) fail(401, '접속자 확인이 필요합니다', ['authRequired' => 'team']);
    return ['admin' => $isAdmin, 'teamId' => $isTeam ? (string)g($t, 't', '') : '', 'name' => $isTeam ? (string)g($t, 'n', '') : '관리자'];
}
function requireAdmin($b, $auth) {
    if (!isAdminTok($b, $auth)) fail(401, '관리자 로그인이 필요합니다', ['authRequired' => 'admin']);
}

// ───────────────────────── 레코드 정규화 ─────────────────────────
function cleanNumber($v) {
    if (is_bool($v) || $v === null || $v === '') return null;
    // dev_server.py 와 같은 숫자 형식만 허용 (is_numeric 은 쓰지 않음)
    if (is_string($v)) { $v = strip($v); if (!preg_match('/^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/', $v)) return null; }
    elseif (!is_int($v) && !is_float($v)) return null;
    $f = (float)$v;
    if (is_nan($f) || is_infinite($f)) return null;
    return (floor($f) == $f && abs($f) < 1e15) ? (int)$f : $f;
}
function cleanFiles($arr) {
    $outv = [];
    if (!isList($arr)) return $outv;
    foreach ($arr as $a) {
        if (!is_array($a)) continue;
        $name = basename((string)g($a, 'name', ''));
        if ($name === '' || $name[0] === '.') continue;
        $outv[] = ['name' => $name, 'orig' => sv(g($a, 'orig', $name), 200), 'size' => intval(g($a, 'size', 0))];
    }
    return $outv;
}
function cleanField($f, $v, $cfg) {
    $t = g($f, 'type', 'text');
    $opts = isList(g($f, 'options')) ? $f['options'] : [];
    if (g($f, 'source') === 'teams') $opts = teamIds($cfg);
    switch ($t) {
        case 'longtext': return sv($v, intval(g($f, 'max', 5000)));
        case 'date':     return cleanDate($v);
        case 'number':   return cleanNumber($v);
        case 'bool':     return $v === true || $v === 1 || $v === '1' || $v === 'true';
        case 'select':   return (is_string($v) && in_array($v, $opts, true)) ? $v : (count($opts) ? $opts[0] : '');
        case 'team':     return (is_string($v) && in_array($v, teamIds($cfg), true)) ? $v : '';
        case 'multi':
            $r = [];
            if (isList($v)) foreach ($v as $x) if (is_string($x) && in_array($x, $opts, true) && !in_array($x, $r, true)) $r[] = $x;
            return $r;
        case 'files':    return cleanFiles($v);
        default:         return sv($v, intval(g($f, 'max', 200)));
    }
}
function isEmptyVal($v) { return $v === null || $v === '' || $v === [] || $v === false; }
function cleanRecord($def, $src, $cfg) {
    $r = [];
    foreach ($def['fields'] as $f) {
        $v = cleanField($f, g($src, $f['key']), $cfg);
        if (g($f, 'required') && g($f, 'type') !== 'bool' && isEmptyVal($v)) fail(400, $f['label'] . ' 항목은 필수입니다');
        $r[$f['key']] = $v;
    }
    return $r;
}
function canEdit($u, $def, $rec) {
    if ($u['admin']) return true;
    $of = g($def, 'ownerField');
    if ($of) return (string)g($rec, $of, '') === $u['teamId'];
    return (string)g(g($rec, 'createdBy', []), 'teamId', '') === $u['teamId'];
}
function recTitle($def, $rec) {
    $tf = g($def, 'titleField', '');
    return $tf ? sv(g($rec, $tf, ''), 120) : '';
}
function showVal($f, $v, $cfg) {
    $t = g($f, 'type', 'text');
    if ($t === 'team') return $v === '' ? '-' : teamName($cfg, $v);
    if ($t === 'multi') return $v ? implode(', ', array_map(function ($x) use ($f, $cfg) { return g($f, 'source') === 'teams' ? teamName($cfg, $x) : $x; }, $v)) : '-';
    if ($t === 'files') return count($v) . '개';
    if ($t === 'bool') return $v ? '예' : '아니오';
    if ($v === null || $v === '') return '-';
    return mb_substr(is_string($v) ? $v : json_encode($v, JF), 0, 60);
}
function recDiff($def, $old, $new, $cfg) {
    $ch = [];
    foreach ($def['fields'] as $f) {
        $k = $f['key'];
        if (json_encode(g($old, $k), JF) !== json_encode(g($new, $k), JF))
            $ch[] = $f['label'] . ': ' . showVal($f, g($old, $k, ''), $cfg) . ' → ' . showVal($f, g($new, $k, ''), $cfg);
    }
    return implode(' / ', $ch);
}

// ───────────────────────── 이력 ─────────────────────────
function audit($u, $act, $col, $targetId = '', $title = '', $detail = '', $snap = null) {
    $a = ['act' => $act, 'col' => $col, 'targetId' => $targetId, 'title' => $title, 'detail' => $detail,
          'teamId' => $u['teamId'], 'name' => $u['name'], 'admin' => $u['admin']];
    if ($snap !== null) $a['snap'] = $snap;
    return $a;
}
function addAudit($a, $ctx) {
    $a['at'] = nowIso();
    $a['ip'] = $ctx['ip'];
    withFile('audit', ['entries' => []], function (&$d) use ($a) {
        if (!isList(g($d, 'entries'))) $d['entries'] = [];
        $d['entries'][] = $a;
        if (count($d['entries']) > AUDIT_KEEP) $d['entries'] = array_slice($d['entries'], -AUDIT_KEEP);
    }, false);
}
function addAccess($e) {
    withFile('access', ['entries' => []], function (&$d) use ($e) {
        if (!isList(g($d, 'entries'))) $d['entries'] = [];
        $d['entries'][] = $e;
        if (count($d['entries']) > ACCESS_KEEP) $d['entries'] = array_slice($d['entries'], -ACCESS_KEEP);
    }, false);
}
function sinceIso($days) { return date('c', time() - max(1, min(3650, intval($days))) * 86400); }

// ───────────────────────── 액션 ─────────────────────────
function actLoad() {
    $cfg = getConfig();
    $auth = readAuth();
    $s = schema();
    $teams = array_map(function ($t) use ($auth) { return $t + ['locked' => isset($auth['teams'][$t['id']])]; }, $cfg['teams']);
    $data = [];
    foreach (array_keys($s['collections']) as $col) {
        $d = readJson($col, ['items' => []]);
        $data[$col] = isList(g($d, 'items')) ? $d['items'] : [];
    }
    return ['ok' => true, 'app' => g($s, 'app', []), 'schema' => ['collections' => $s['collections']],
            'config' => ['title' => $cfg['title'], 'teams' => $teams], 'data' => $data,
            'serverTime' => nowIso(), 'writable' => is_dir(DATA_DIR) && is_writable(DATA_DIR),
            'test' => is_file(DATA_DIR . '/TEST_MODE'), 'adminReady' => adminHash() !== ''];
}

function actLogin($b, $ctx) {
    $auth = readAuth();
    $sec = $auth['secret'];
    if (g($b, 'role') === 'admin') {
        $h = adminHash();
        if ($h === '') fail(403, '관리자 비밀번호가 설정되지 않았습니다 (set_admin_password.py)');
        $rem = parseToken(g($b, 'remember'), $sec);
        $byRem = $rem !== null && g($rem, 'r') === 'adminrem' && g($rem, 'f') === adminFp($auth);
        if (!$byRem && !verifyPw((string)g($b, 'password', ''), $h)) { usleep(400000); fail(401, '관리자 비밀번호가 올바르지 않습니다'); }
        $u = ['admin' => true, 'teamId' => '', 'name' => '관리자'];
        return ['ok' => true, 'token' => makeToken('admin', '', '관리자', $sec),
                'remember' => makeToken('adminrem', '', '관리자', $sec, ADMIN_REMEMBER_TTL, adminFp($auth)),
                '_audit' => audit($u, 'login', 'admin', '', '관리자 로그인', $byRem ? '관리자 PC 자동 인증' : '비밀번호 입력')];
    }
    $cfg = getConfig();
    $tid = (string)g($b, 'teamId', '');
    if (!in_array($tid, teamIds($cfg), true)) fail(404, '팀을 찾을 수 없습니다');
    $name = sv(g($b, 'name', ''), 20);
    $rem = parseToken(g($b, 'remember'), $sec);
    $byRem = $rem !== null && g($rem, 'r') === 'teamrem' && g($rem, 't') === $tid && g($rem, 'f') === pwFp($auth, $tid);
    if ($byRem && $name === '') $name = (string)g($rem, 'n', '');
    if ($name === '' && g(g(schema(), 'app', []), 'requireName', true)) fail(400, '이름을 입력하세요');
    if (isset($auth['teams'][$tid]) && !$byRem && !isAdminTok($b, $auth)) {
        if (!verifyPw((string)g($b, 'password', ''), $auth['teams'][$tid])) { usleep(400000); fail(401, '팀 비밀번호가 올바르지 않습니다'); }
    }
    addAccess(['at' => nowIso(), 'teamId' => $tid, 'name' => $name, 'ip' => $ctx['ip'], 'ua' => mb_substr($ctx['ua'], 0, 200)]);
    return ['ok' => true, 'token' => makeToken('team', $tid, $name, $sec),
            'remember' => makeToken('teamrem', $tid, $name, $sec, REMEMBER_TTL, pwFp($auth, $tid)),
            'me' => ['teamId' => $tid, 'name' => $name]];
}

function actSaveRecord($b, $ctx) {
    $u = who($b, readAuth());
    $col = (string)g($b, 'col', '');
    $def = colDef($col);
    $cfg = getConfig();
    $src = g($b, 'record');
    if (!is_array($src)) fail(400, '잘못된 요청 형식');
    $clean = cleanRecord($def, $src, $cfg);
    $of = g($def, 'ownerField');
    $base = (string)g($b, 'baseUpdatedAt', '');
    $id = (string)g($src, 'id', '');
    return withFile($col, ['items' => []], function (&$d) use ($u, $col, $def, $cfg, $clean, $of, $base, $id) {
        if (!isList(g($d, 'items'))) $d['items'] = [];
        $idx = -1;
        if ($id !== '') foreach ($d['items'] as $i => $x) if (g($x, 'id') === $id) { $idx = $i; break; }
        $now = nowIso();
        if ($idx < 0) {   // 신규
            if ($of && !$u['admin']) $clean[$of] = $u['teamId'];   // 팀 사용자는 자기 팀으로만 등록
            if ($of && $clean[$of] === '') fail(400, '등록팀을 선택하세요');
            $rec = ['id' => cleanId('', 'r')] + $clean + ['notes' => [], 'createdAt' => $now, 'updatedAt' => $now,
                    'createdBy' => ['teamId' => $u['teamId'], 'name' => $u['name']], 'updatedBy' => ['teamId' => $u['teamId'], 'name' => $u['name']]];
            $d['items'][] = $rec;
            return ['ok' => true, 'record' => $rec, '_audit' => audit($u, 'create', $col, $rec['id'], recTitle($def, $rec), '')];
        }
        $old = $d['items'][$idx];
        if (!canEdit($u, $def, $old)) fail(403, '등록한 팀(또는 관리자)만 수정할 수 있습니다');
        if ($base !== '' && $base !== (string)g($old, 'updatedAt', '')) fail(409, '다른 사람이 먼저 수정했습니다. 새로고침 후 다시 시도하세요');
        if ($of && !$u['admin']) $clean[$of] = (string)g($old, $of, '');   // 등록팀 변경은 관리자만
        $rec = array_merge($old, $clean, ['updatedAt' => $now, 'updatedBy' => ['teamId' => $u['teamId'], 'name' => $u['name']]]);
        $d['items'][$idx] = $rec;
        $diff = recDiff($def, $old, $rec, $cfg);
        return ['ok' => true, 'record' => $rec, '_audit' => $diff === '' ? null : audit($u, 'update', $col, $id, recTitle($def, $rec), $diff)];
    });
}

function actDeleteRecord($b, $ctx) {
    $u = who($b, readAuth());
    $col = (string)g($b, 'col', '');
    $def = colDef($col);
    $id = (string)g($b, 'id', '');
    return withFile($col, ['items' => []], function (&$d) use ($u, $col, $def, $id) {
        if (!isList(g($d, 'items'))) $d['items'] = [];
        foreach ($d['items'] as $i => $x) {
            if (g($x, 'id') !== $id) continue;
            if (!canEdit($u, $def, $x)) fail(403, '등록한 팀(또는 관리자)만 삭제할 수 있습니다');
            array_splice($d['items'], $i, 1);
            return ['ok' => true, '_audit' => audit($u, 'delete', $col, $id, recTitle($def, $x), '', $x)];
        }
        fail(404, '항목을 찾을 수 없습니다');
    });
}

// 메모(진행사항 · 코멘트) — 추가 방식이라 동시 입력해도 충돌 없음, 레코드 updatedAt 은 바꾸지 않는다
function actAddNote($b, $ctx) {
    $u = who($b, readAuth());
    $col = (string)g($b, 'col', '');
    colDef($col);
    $id = (string)g($b, 'id', '');
    $text = sv(g($b, 'text', ''), 3000);
    if ($text === '') fail(400, '내용을 입력하세요');
    return withFile($col, ['items' => []], function (&$d) use ($u, $col, $id, $text) {
        if (!isList(g($d, 'items'))) $d['items'] = [];
        foreach ($d['items'] as $i => $x) {
            if (g($x, 'id') !== $id) continue;
            $n = ['id' => cleanId('', 'n'), 'at' => nowIso(), 'teamId' => $u['teamId'], 'by' => $u['name'], 'admin' => $u['admin'], 'text' => $text];
            if (!isList(g($x, 'notes'))) $d['items'][$i]['notes'] = [];
            $d['items'][$i]['notes'][] = $n;
            $d['items'][$i]['lastNoteAt'] = $n['at'];
            return ['ok' => true, 'note' => $n, '_audit' => audit($u, 'note', $col, $id, '', mb_substr($text, 0, 100))];
        }
        fail(404, '항목을 찾을 수 없습니다');
    });
}

function actDeleteNote($b, $ctx) {
    $u = who($b, readAuth());
    $col = (string)g($b, 'col', '');
    colDef($col);
    $id = (string)g($b, 'id', '');
    $nid = (string)g($b, 'noteId', '');
    return withFile($col, ['items' => []], function (&$d) use ($u, $col, $id, $nid) {
        if (!isList(g($d, 'items'))) $d['items'] = [];
        foreach ($d['items'] as $i => $x) {
            if (g($x, 'id') !== $id) continue;
            $notes = isList(g($x, 'notes')) ? $x['notes'] : [];
            foreach ($notes as $j => $n) {
                if (g($n, 'id') !== $nid) continue;
                if (!$u['admin'] && !(g($n, 'teamId') === $u['teamId'] && g($n, 'by') === $u['name'])) fail(403, '작성자(또는 관리자)만 삭제할 수 있습니다');
                array_splice($notes, $j, 1);
                $d['items'][$i]['notes'] = $notes;
                return ['ok' => true, '_audit' => audit($u, 'deleteNote', $col, $id, '', mb_substr((string)g($n, 'text', ''), 0, 100), $n)];
            }
            fail(404, '메모를 찾을 수 없습니다');
        }
        fail(404, '항목을 찾을 수 없습니다');
    });
}

// 엑셀 일괄 등록 (관리자) — 화면이 엑셀을 읽어 레코드 배열로 보낸다. 기존 데이터는 그대로 두고 추가만
function actImportRecords($b, $ctx) {
    $auth = readAuth();
    requireAdmin($b, $auth);
    $u = who($b, $auth);
    $col = (string)g($b, 'col', '');
    $def = colDef($col);
    $cfg = getConfig();
    $rows = g($b, 'records');
    if (!isList($rows) || !count($rows)) fail(400, '등록할 행이 없습니다');
    if (count($rows) > 5000) fail(400, '한 번에 5,000행까지 등록할 수 있습니다');
    $clean = [];
    foreach ($rows as $n => $r) {
        if (!is_array($r)) continue;
        $f = null;
        foreach ($def['fields'] as $fd) if (g($fd, 'required') && g($fd, 'type') !== 'bool' && isEmptyVal(cleanField($fd, g($r, $fd['key']), $cfg))) { $f = $fd; break; }
        if ($f) fail(400, ($n + 1) . '번째 행: ' . $f['label'] . ' 항목은 필수입니다');
        $clean[] = cleanRecord($def, $r, $cfg);
    }
    $cnt = withFile($col, ['items' => []], function (&$d) use ($u, $clean) {
        if (!isList(g($d, 'items'))) $d['items'] = [];
        $now = nowIso();
        foreach ($clean as $c)
            $d['items'][] = ['id' => cleanId('', 'r')] + $c + ['notes' => [], 'createdAt' => $now, 'updatedAt' => $now,
                'createdBy' => ['teamId' => '', 'name' => '관리자(일괄 등록)'], 'updatedBy' => ['teamId' => '', 'name' => '관리자(일괄 등록)']];
        return count($clean);
    });
    return ['ok' => true, 'count' => $cnt, '_audit' => audit($u, 'import', $col, '', '엑셀 일괄 등록', $cnt . '건')];
}

function actSaveConfig($b, $ctx) {
    $auth = readAuth();
    requireAdmin($b, $auth);
    $u = who($b, $auth);
    $old = getConfig();
    $title = sv(g($b, 'title', ''), 80);
    $teams = [];
    $seen = [];
    foreach ((isList(g($b, 'teams')) ? $b['teams'] : []) as $t) {
        if (!is_array($t)) continue;
        $name = sv(g($t, 'name', ''), 40);
        if ($name === '') continue;
        $id = cleanId(g($t, 'id'), 't');
        if (isset($seen[$id])) fail(400, '팀 ID 중복: ' . $id);
        $seen[$id] = 1;
        $teams[] = ['id' => $id, 'name' => $name, 'div' => sv(g($t, 'div', ''), 40)];
    }
    if (!count($teams)) fail(400, '팀을 1개 이상 등록하세요');
    withFile('config', [], function (&$d) use ($title, $teams) { $d['title'] = $title; $d['teams'] = $teams; });
    $on = array_map(function ($t) { return $t['name']; }, $old['teams']);
    $nn = array_map(function ($t) { return $t['name']; }, $teams);
    $det = [];
    if ($old['title'] !== $title && $title !== '') $det[] = '제목: ' . $old['title'] . ' → ' . $title;
    $add = array_values(array_diff($nn, $on));
    $del = array_values(array_diff($on, $nn));
    if ($add) $det[] = '팀 추가: ' . implode(', ', $add);
    if ($del) $det[] = '팀 삭제: ' . implode(', ', $del);
    return ['ok' => true, '_audit' => audit($u, 'config', 'config', '', '설정 저장', implode(' / ', $det))];
}

function actSetTeamPassword($b, $ctx) {
    $auth = readAuth();
    requireAdmin($b, $auth);
    $u = who($b, $auth);
    $cfg = getConfig();
    $tid = (string)g($b, 'teamId', '');
    if (!in_array($tid, teamIds($cfg), true)) fail(404, '팀을 찾을 수 없습니다');
    $pw = (string)g($b, 'password', '');
    if ($pw === '') unset($auth['teams'][$tid]);
    else {
        if (mb_strlen($pw) < 4) fail(400, '비밀번호는 4자 이상');
        $auth['teams'][$tid] = hashPw($pw);
    }
    writeAuth($auth);
    return ['ok' => true, '_audit' => audit($u, 'password', 'config', $tid, teamName($cfg, $tid), $pw === '' ? '비밀번호 해제' : '비밀번호 설정')];
}

function actAccessLog($b, $ctx) {
    $auth = readAuth();
    who($b, $auth);
    $admin = isAdminTok($b, $auth);
    $since = sinceIso(g($b, 'days', 14));
    $d = readJson('access', ['entries' => []]);
    $rows = [];
    foreach ((isList(g($d, 'entries')) ? $d['entries'] : []) as $e) {
        if ((string)g($e, 'at', '') < $since) continue;
        if (!$admin) { unset($e['ip']); unset($e['ua']); }
        $rows[] = $e;
    }
    return ['ok' => true, 'entries' => $rows];
}

function actAuditLog($b, $ctx) {
    requireAdmin($b, readAuth());
    $since = sinceIso(g($b, 'days', 30));
    $d = readJson('audit', ['entries' => []]);
    $rows = [];
    foreach ((isList(g($d, 'entries')) ? $d['entries'] : []) as $e) if ((string)g($e, 'at', '') >= $since) $rows[] = $e;
    return ['ok' => true, 'entries' => $rows];
}

function actDeleteFile($b, $ctx) {
    who($b, readAuth());
    $name = basename((string)g($b, 'name', ''));
    if ($name === '' || $name[0] === '.') fail(400, '잘못된 파일');
    foreach (array_keys(schema()['collections']) as $col) {   // 다른 레코드가 참조 중이면 보존
        $d = readJson($col, ['items' => []]);
        foreach ((isList(g($d, 'items')) ? $d['items'] : []) as $x)
            foreach ($x as $v) if (is_array($v)) foreach ($v as $a) if (is_array($a) && g($a, 'name') === $name) return ['ok' => true, 'kept' => true];
    }
    $p = ATT_DIR . '/' . $name;
    if (is_file($p)) @unlink($p);
    return ['ok' => true];
}

function actUpload($ctx) {
    if (empty($_POST) && empty($_FILES) && intval($_SERVER['CONTENT_LENGTH'] ?? 0) > 0) fail(400, '업로드 오류 (파일 크기 초과)');
    who(['token' => $_POST['token'] ?? '', 'adminToken' => $_POST['adminToken'] ?? ''], readAuth());
    $f = $_FILES['file'] ?? null;
    if (!is_array($f) || !isset($f['error']) || is_array($f['error']) || $f['error'] === UPLOAD_ERR_NO_FILE || (string)$f['name'] === '')
        fail(400, '업로드 오류 (파일 없음)');
    if ($f['error'] === UPLOAD_ERR_INI_SIZE || $f['error'] === UPLOAD_ERR_FORM_SIZE) fail(400, '업로드 오류 (파일 크기 초과)');
    if ($f['error'] !== UPLOAD_ERR_OK) fail(400, '업로드 오류 (' . $f['error'] . ')');
    $orig = basename(str_replace('\\', '/', (string)$f['name']));
    $dot = strrpos($orig, '.');
    $stem = ($dot === false || $dot === 0) ? $orig : substr($orig, 0, $dot);
    $ext = ($dot === false || $dot === 0) ? '' : strtolower(substr($orig, $dot + 1));
    if (in_array($ext, BLOCKED_EXT, true)) fail(400, '허용되지 않는 파일 형식');
    $safe = preg_replace('/[^\p{L}\p{N}_\s.\-()]/u', '_', $stem);
    if ($safe === null) $safe = preg_replace('/[^A-Za-z0-9_\s.\-()]/', '_', $stem);
    $name = date('Ymd_His') . '_' . rhex(3) . '_' . mb_substr((string)$safe, 0, 80) . ($ext !== '' ? '.' . $ext : '');
    if (!is_dir(ATT_DIR)) @mkdir(ATT_DIR, 0775, true);
    if (!@move_uploaded_file($f['tmp_name'], ATT_DIR . '/' . $name)) fail(500, '파일 저장 실패 (attachments 폴더 권한 확인)');
    return ['ok' => true, 'name' => $name, 'orig' => $orig, 'size' => intval($f['size'])];
}

function doDownload() {
    $name = basename(isset($_GET['f']) && is_string($_GET['f']) ? $_GET['f'] : '');
    $path = ATT_DIR . '/' . $name;
    if ($name === '' || $name[0] === '.' || !is_file($path)) {
        http_response_code(404);
        header('Cache-Control: no-store');
        echo 'File not found';
        return;
    }
    $orig = isset($_GET['n']) && is_string($_GET['n']) && $_GET['n'] !== '' ? basename($_GET['n']) : $name;
    header('Content-Type: application/octet-stream');
    header("Content-Disposition: attachment; filename=\"" . rawurlencode($orig) . "\"; filename*=UTF-8''" . rawurlencode($orig));
    header('Content-Length: ' . filesize($path));
    header('Cache-Control: no-store');
    while (ob_get_level()) ob_end_clean();
    readfile($path);
}

// ───────────────────────── 요청 처리 (반드시 파일 맨 끝) ─────────────────────────
// 일부 PHP/opcache 환경에서 뒤에 정의된 함수를 찾지 못하는 문제 방지
function respond($r, $ctx) {
    if (is_array($r) && array_key_exists('_audit', $r)) {
        $au = $r['_audit'];
        unset($r['_audit']);
        if ($au) addAudit($au, $ctx);
    }
    out($r);
}

$action = isset($_GET['action']) && is_string($_GET['action']) ? $_GET['action'] : '';
$method = isset($_SERVER['REQUEST_METHOD']) ? $_SERVER['REQUEST_METHOD'] : 'GET';
if ($method === 'GET' && $action === 'download') { doDownload(); exit; }

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
foreach ([DATA_DIR, ATT_DIR, BAK_DIR] as $dir) if (!is_dir($dir)) @mkdir($dir, 0775, true);
// 업데이트용 ZIP 에는 data 폴더가 없으므로 직접 접근 차단 파일이 없으면 만든다
if (is_dir(DATA_DIR) && !is_file(DATA_DIR . '/.htaccess'))
    @file_put_contents(DATA_DIR . '/.htaccess', "<IfModule mod_authz_core.c>\n  Require all denied\n</IfModule>\n<IfModule !mod_authz_core.c>\n  Deny from all\n</IfModule>\n");

try {
    if ($method === 'GET') {
        if ($action === 'load') out(actLoad());
        fail(405, '허용되지 않은 요청');
    }
    if ($method !== 'POST') fail(405, '허용되지 않은 요청');
    $ctx = ['ip' => (string)($_SERVER['REMOTE_ADDR'] ?? ''), 'ua' => (string)($_SERVER['HTTP_USER_AGENT'] ?? '')];
    if ($action === 'upload') out(actUpload($ctx));
    $raw = (string)file_get_contents('php://input');
    $body = json_decode($raw, true);
    if (!isDict($body) || ltrim($raw) === '' || ltrim($raw)[0] !== '{') fail(400, '잘못된 요청 형식');
    switch ($action) {
        case 'login':           respond(actLogin($body, $ctx), $ctx);
        case 'saveRecord':      respond(actSaveRecord($body, $ctx), $ctx);
        case 'deleteRecord':    respond(actDeleteRecord($body, $ctx), $ctx);
        case 'addNote':         respond(actAddNote($body, $ctx), $ctx);
        case 'deleteNote':      respond(actDeleteNote($body, $ctx), $ctx);
        case 'importRecords':   respond(actImportRecords($body, $ctx), $ctx);
        case 'saveConfig':      respond(actSaveConfig($body, $ctx), $ctx);
        case 'setTeamPassword': respond(actSetTeamPassword($body, $ctx), $ctx);
        case 'accessLog':       respond(actAccessLog($body, $ctx), $ctx);
        case 'auditLog':        respond(actAuditLog($body, $ctx), $ctx);
        case 'deleteFile':      respond(actDeleteFile($body, $ctx), $ctx);
    }
    fail(400, '알 수 없는 action');
} catch (Throwable $e) {
    fail(500, '서버 오류: ' . $e->getMessage());
}
