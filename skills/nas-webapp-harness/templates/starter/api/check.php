<?php
// ══════════════════════════════════════════════════════════════
//  설치 진단 페이지 — http://<NAS>/<앱폴더>/api/check.php
//  어떤 PHP 버전에서도 열리도록 구버전 문법만 사용. 확인이 끝나면 이 파일은 삭제하세요.
// ══════════════════════════════════════════════════════════════
header('Content-Type: text/html; charset=utf-8');
header('Cache-Control: no-store');
error_reporting(E_ALL);
ini_set('display_errors', '1');

$rows = array();
function row(&$rows, $name, $ok, $detail, $fix) { $rows[] = array($name, $ok, $detail, $fix); }
function toBytes($v) { $v = trim($v); $n = (float)$v; $u = strtolower(substr($v, -1)); if ($u == 'g') $n *= 1073741824; elseif ($u == 'm') $n *= 1048576; elseif ($u == 'k') $n *= 1024; return $n; }

$base = realpath(dirname(__FILE__) . '/..');
$data = $base . '/data';
$ver = PHP_VERSION;

row($rows, 'PHP 버전', version_compare($ver, '7.1.0', '>='), $ver, 'Web Station → 웹 서비스 포털 → 포털 편집 → PHP 8.x 프로파일 선택');
row($rows, 'mbstring 확장', extension_loaded('mbstring'), extension_loaded('mbstring') ? '활성' : '비활성 (대체 함수로 동작)', '권장: PHP 프로파일 편집 → 확장 기능 mbstring 체크');
row($rows, 'json', function_exists('json_encode'), function_exists('json_encode') ? '활성' : '없음', 'PHP 프로파일 확장 기능에서 json 활성');
row($rows, 'hash_pbkdf2', function_exists('hash_pbkdf2'), function_exists('hash_pbkdf2') ? '사용 가능' : '없음', 'PHP 7.1 이상 사용');
row($rows, 'random_bytes', function_exists('random_bytes'), function_exists('random_bytes') ? '사용 가능' : '없음', 'PHP 7.1 이상 사용');
$pcreU = @preg_match('/^\p{L}+$/u', "\xEA\xB0\x80\xED\x9E\xA3") === 1;
row($rows, 'PCRE 유니코드', $pcreU, $pcreU ? '사용 가능' : '없음 (한글 파일명 처리 불가)', 'PHP 8.x 프로파일 사용');

$ob = ini_get('open_basedir');
$obOk = true;
if ($ob) { $obOk = false; foreach (explode(PATH_SEPARATOR, $ob) as $p) { $rp = realpath($p); if (($rp && strpos($base, $rp) === 0) || strpos($base, rtrim($p, '/')) === 0) $obOk = true; } }
row($rows, 'open_basedir', $obOk, $ob ? $ob : '(제한 없음)', 'PHP 프로파일 → core → open_basedir 에 앱 폴더(' . $base . ') 추가 또는 비우기');

$schema = @json_decode(@file_get_contents($base . '/api/schema.json'), true);
row($rows, 'api/schema.json', is_array($schema) && isset($schema['collections']), is_array($schema) ? '컬렉션 ' . count($schema['collections']) . '개' : '읽기 실패', 'ZIP 압축 풀기 결과에 api/schema.json 이 있는지 확인');
$adm = is_file($base . '/api/_admin.php');
row($rows, '관리자 비밀번호', $adm, $adm ? '설정됨 (해시)' : '없음', '개발 PC 에서 python set_admin_password.py 후 ZIP 을 다시 만들어 업로드');

row($rows, 'data 폴더', is_dir($data), $data, '앱 폴더 아래 data 폴더가 있는지 확인 (최초설치 ZIP)');
row($rows, 'data 쓰기', is_dir($data) && is_writable($data), is_dir($data) ? (is_writable($data) ? '쓰기 가능' : '쓰기 불가') : '-',
    'SSH: sudo chown -R http:http <앱폴더> && sudo chmod -R 775 <앱폴더>/data');
foreach (array('attachments', 'backup') as $sub) {
    $d = $data . '/' . $sub;
    if (is_dir($data) && !is_dir($d)) @mkdir($d, 0775, true);
    row($rows, 'data/' . $sub, is_dir($d) && is_writable($d), is_dir($d) ? (is_writable($d) ? '쓰기 가능' : '쓰기 불가') : '없음', 'data 폴더 권한을 하위 폴더까지 적용');
}
row($rows, 'data/.htaccess', is_file($data . '/.htaccess'), is_file($data . '/.htaccess') ? '있음' : '없음 (API 첫 호출 때 자동 생성)', 'Apache 백엔드 사용 권장');
row($rows, 'TEST_MODE', true, is_file($data . '/TEST_MODE') ? '★ 테스트 모드 (운영이면 이 파일 삭제!)' : '운영 모드', '');

$up = ini_get('upload_max_filesize');
$post = ini_get('post_max_size');
row($rows, '업로드 한도', toBytes($up) >= 25 * 1048576, 'upload_max_filesize=' . $up . ' / post_max_size=' . $post, '.user.ini 가 앱 루트에 있는지 확인 (적용까지 최대 5분)');

if (is_dir($data)) foreach (glob($data . '/*.json') as $jf) {
    $j = @json_decode(@file_get_contents($jf), true);
    row($rows, basename($jf), is_array($j), is_array($j) ? (isset($j['items']) ? count($j['items']) . '건' : (isset($j['entries']) ? count($j['entries']) . '건' : 'OK')) : 'JSON 파싱 실패', 'data/backup 의 최근 백업으로 복구');
}

$allOk = true;
foreach ($rows as $r) if (!$r[1]) $allOk = false;
?><!doctype html><html lang="ko"><head><meta charset="utf-8"><title>설치 진단</title>
<style>body{font:14px "Malgun Gothic",sans-serif;margin:24px;color:#1d2330}table{border-collapse:collapse;width:100%;max-width:1000px}td,th{border:1px solid #ddd;padding:6px 10px;text-align:left}.ok{color:#15803d;font-weight:700}.no{color:#b91c1c;font-weight:700}.fix{color:#6b7280;font-size:12px}</style></head>
<body><h2>설치 진단 — <?php echo $allOk ? '<span class="ok">모두 정상</span>' : '<span class="no">조치 필요</span>'; ?></h2>
<table><tr><th>항목</th><th>결과</th><th>내용</th><th>조치</th></tr>
<?php foreach ($rows as $r) { echo '<tr><td>' . htmlspecialchars($r[0]) . '</td><td class="' . ($r[1] ? 'ok">OK' : 'no">확인') . '</td><td>' . htmlspecialchars($r[2]) . '</td><td class="fix">' . ($r[1] ? '' : htmlspecialchars($r[3])) . '</td></tr>'; } ?>
</table><p>확인이 끝나면 <b>api/check.php 를 삭제</b>하세요.</p></body></html>
