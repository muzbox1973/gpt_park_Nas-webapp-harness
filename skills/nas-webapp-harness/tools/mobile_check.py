# -*- coding: utf-8 -*-
"""
휴대폰 화면 자동 점검 (iPhone · Android 에뮬레이션) + PC 화면 회귀 확인
  python mobile_check.py <앱 폴더>                 점검 + 스크린샷 (<앱 폴더>/spec/mobile_shots/)
  python mobile_check.py <앱 폴더> --keep          임시 폴더 유지

· 앱 폴더를 임시 폴더에 복사하고 가상 데이터(make_demo_data.py)로 dev_server 를 띄운다 — 원본 data 는 건드리지 않음
· 데이터를 바꾸지 않는다 (등록 창은 열었다 닫기만)
· 점검: 휴대폰 화면 전환 · 하단 탭 · 가로 스크롤 없음 · 입력 글자 16px 이상(iPhone 확대 방지) · 누르는 영역 44px 이상
        · 창 전체 화면 · 뒤로가기로 창 닫힘 · 더보기 → PC 화면 → 복귀 · 관리자 화면 카드 · 화면 오류(pageerror) 없음
        · PC(1280px)는 휴대폰 화면이 아니고 상단 메뉴가 보이는지 · 창 폭 600px 에서 자동 전환
· 외부 CDN 은 막고 실행한다 (사내 PC 에서 CDN 이 막혀도 기본 화면이 동작하는지)
필요: pip install playwright && playwright install chromium   (사내 PC 에서 설치가 어렵다면 수동 점검 목록 사용)
종료 코드: 0 통과 · 1 실패 · 2 실행 불가
"""
import asyncio, hashlib, json, os, secrets, shutil, socket, subprocess, sys, tempfile, time

APP = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith('--') else '.')
KEEP = '--keep' in sys.argv
ADMIN_PW = 'mcheck-' + secrets.token_hex(4)
SHOTS = os.path.join(APP, 'spec', 'mobile_shots')
SKIP = {'data', 'demo_data', 'dist', '.git', '__pycache__', 'tests', 'spec'}
try:
    from playwright.async_api import async_playwright
except ImportError:
    print('[실행 불가] playwright 없음 → pip install playwright && playwright install chromium')
    sys.exit(2)

SMALL = """() => { const out=[]; const modal=document.querySelector('#modal.on');
  for (const el of (modal||document).querySelectorAll('button, a, input:not([type=hidden]):not([type=file]), select, textarea')) {
    const r=el.getBoundingClientRect(); if (!r.width||!r.height||el.closest('[hidden]')) continue;
    if (!modal && el.closest('#modal')) continue;
    if (r.bottom < 0 || r.top > innerHeight) continue;
    if (el.classList.contains('lnk') || el.closest('.note .who') && false) continue;
    if (el.type==='checkbox') { if (r.height<22) out.push('checkbox:'+Math.round(r.height)); continue; }
    if (r.height < 44) out.push((el.id||el.className||el.tagName).toString().slice(0,30)+':'+Math.round(r.height)); }
  return out; }"""
FONT = """() => { const m=document.querySelector('#modal.on')||document;
  return [...m.querySelectorAll('input:not([type=checkbox]):not([type=radio]):not([type=file]), select, textarea')]
    .filter(e=>e.getBoundingClientRect().width && !e.closest('[hidden]')).map(e=>(e.id||e.name||e.tagName)+':'+parseFloat(getComputedStyle(e).fontSize)).filter(x=>parseFloat(x.split(':')[1])<16); }"""
HS = 'document.documentElement.scrollWidth - innerWidth'


def free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


class Report:
    def __init__(self):
        self.fails, self.notes = [], []

    def ok(self, cond, msg):
        if not cond:
            self.fails.append(msg)
        return cond


async def mobile(p, devname, base, R):
    tag = devname.split()[0]
    b = await p.chromium.launch()
    ctx = await b.new_context(**p.devices[devname])
    await ctx.route('**/*', lambda r: r.abort() if not r.request.url.startswith(base.split('/', 3)[0] + '//' + base.split('/')[2]) else r.continue_())
    pg = await ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('dialog', lambda d: asyncio.ensure_future(d.dismiss()))

    async def page_checks(name):
        hs = await pg.evaluate(HS)
        R.ok(hs <= 0, '[%s] %s: 가로 스크롤 %dpx' % (tag, name, hs))
        sm = await pg.evaluate(SMALL)
        R.ok(not sm, '[%s] %s: 44px 미만 누르는 영역 %s' % (tag, name, sm[:6]))
        fs = await pg.evaluate(FONT)
        R.ok(not fs, '[%s] %s: 16px 미만 입력 글자(iPhone 확대) %s' % (tag, name, fs[:6]))
        await pg.screenshot(path=os.path.join(SHOTS, '%s_%s.png' % (tag, name)))

    await pg.goto(base)
    await pg.wait_for_selector('#gTeam', timeout=15000)
    R.ok('mobile' in (await pg.get_attribute('body', 'class') or ''), '[%s] 휴대폰 화면(body.mobile)으로 전환되지 않음' % tag)
    w = await pg.evaluate("(()=>{const r=document.querySelector('#modal .box').getBoundingClientRect(); return r.width - innerWidth})()")
    R.ok(abs(w) < 2, '[%s] 접속자 확인 창이 전체 화면이 아님' % tag)
    await page_checks('0_gate')
    await pg.fill('#gName', '점검')
    await pg.click('#gOk')
    await pg.wait_for_selector('#mTabs button', timeout=10000)
    await pg.wait_for_timeout(300)
    tabs = await pg.locator('#mTabs button').count()
    R.ok(3 <= tabs <= 5, '[%s] 하단 탭 수 %d (3~5)' % (tag, tabs))
    await page_checks('1_home')
    # 각 하단 탭
    for i in range(1, tabs - 1):
        await pg.click('#mTabs button >> nth=%d' % i)
        await pg.wait_for_timeout(400)
        await page_checks('2_tab%d' % i)
        if await pg.locator('.m-card').count():
            await pg.click('.m-card >> nth=0')
            await pg.wait_for_selector('#modal.on', timeout=5000)
            await page_checks('3_detail%d' % i)
            await pg.go_back()
            await pg.wait_for_timeout(400)
            R.ok(not await pg.is_visible('#modal.on'), '[%s] 뒤로가기로 상세 창이 닫히지 않음' % tag)
            R.ok(pg.url.startswith(base), '[%s] 뒤로가기로 앱을 벗어남' % tag)
        if await pg.is_visible('#mFab'):
            await pg.click('#mFab')
            await pg.wait_for_selector('#modal.on', timeout=5000)
            R.ok(not await pg.is_visible('#mFab'), '[%s] 등록 창 위에 ＋ 버튼이 보임' % tag)
            await page_checks('4_form%d' % i)
            await pg.click('#modal [data-x]')
            await pg.wait_for_timeout(300)
    # 더보기 → 관리자
    await pg.click('#mTabs button >> nth=%d' % (tabs - 1))
    await pg.wait_for_selector('#mWho', timeout=5000)
    await page_checks('5_more')
    if await pg.is_visible('#mAdm'):
        await pg.click('#mAdm')
        await pg.fill('#aPw', ADMIN_PW)
        await pg.click('#aOk')
        await pg.wait_for_timeout(800)
        for v in ('audit', 'admin', 'access'):
            await pg.click('#mTabs button >> nth=%d' % (tabs - 1))
            await pg.wait_for_selector('.m-row[data-v="%s"]' % v, timeout=5000)
            await pg.click('.m-row[data-v="%s"]' % v)
            await pg.wait_for_timeout(700)
            hs = await pg.evaluate(HS)
            R.ok(hs <= 0, '[%s] %s 화면 가로 스크롤 %dpx' % (tag, v, hs))
            await pg.screenshot(path=os.path.join(SHOTS, '%s_6_%s.png' % (tag, v)))
    else:
        R.notes.append('[%s] 관리자 접속 버튼 없음 — 관리자 화면 점검 생략' % tag)
    # PC 화면 전환 → 복귀
    await pg.click('#mTabs button >> nth=%d' % (tabs - 1))
    await pg.click('#mPc')
    await pg.wait_for_timeout(400)
    R.ok('mobile' not in (await pg.get_attribute('body', 'class') or '') and await pg.is_visible('#mBack'), '[%s] PC 화면 전환 · 복귀 버튼 이상' % tag)
    await pg.click('#mBack')
    await pg.wait_for_timeout(400)
    R.ok('mobile' in (await pg.get_attribute('body', 'class') or ''), '[%s] 모바일 화면으로 복귀하지 않음' % tag)
    R.ok(not errs, '[%s] 화면 오류: %s' % (tag, errs[:3]))
    await b.close()


async def desktop(p, base, R):
    b = await p.chromium.launch()
    ctx = await b.new_context(viewport={'width': 1280, 'height': 900})
    await ctx.route('**/*', lambda r: r.abort() if not r.request.url.startswith(base.split('/', 3)[0] + '//' + base.split('/')[2]) else r.continue_())
    pg = await ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.goto(base)
    await pg.wait_for_selector('#gTeam', timeout=15000)
    await pg.fill('#gName', '점검PC')
    await pg.click('#gOk')
    await pg.wait_for_timeout(600)
    R.ok('mobile' not in (await pg.get_attribute('body', 'class') or ''), '[PC] 1280px 에서 휴대폰 화면으로 표시됨')
    R.ok(await pg.is_visible('#nav') and not await pg.is_visible('#mTabs'), '[PC] 상단 메뉴 · 하단 탭 표시 이상')
    await pg.screenshot(path=os.path.join(SHOTS, 'PC_1280.png'))
    await pg.set_viewport_size({'width': 600, 'height': 900})
    await pg.wait_for_timeout(500)
    R.ok('mobile' in (await pg.get_attribute('body', 'class') or ''), '[PC] 창 폭 600px 에서 휴대폰 화면으로 자동 전환되지 않음')
    await pg.set_viewport_size({'width': 1280, 'height': 900})
    await pg.wait_for_timeout(500)
    R.ok('mobile' not in (await pg.get_attribute('body', 'class') or ''), '[PC] 창 폭을 되돌려도 PC 화면으로 돌아오지 않음')
    R.ok(not errs, '[PC] 화면 오류: %s' % errs[:3])
    await b.close()


def main():
    if not os.path.isfile(os.path.join(APP, 'app', 'mobile.js')):
        print('[실패] app/mobile.js 없음 — 휴대폰 화면이 없는 앱')
        return 1
    os.makedirs(SHOTS, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='mcheck_')
    root = os.path.join(tmp, 'app')
    shutil.copytree(APP, root, ignore=lambda d, n: [x for x in n if x in SKIP or x == '_admin.php' or x.startswith('secrets')])
    salt = secrets.token_hex(16)
    with open(os.path.join(root, 'api', '_admin.php'), 'w', encoding='utf-8') as f:
        f.write("<?php\nreturn 'pbkdf2$100000$%s$%s';\n" % (salt, hashlib.pbkdf2_hmac('sha256', ADMIN_PW.encode(), salt.encode(), 100000, 32).hex()))
    demo = os.path.join(tmp, 'demo')
    subprocess.run([sys.executable, 'make_demo_data.py', '--out', demo], cwd=root, check=True, stdout=subprocess.DEVNULL)
    port = free_port()
    proc = subprocess.Popen([sys.executable, 'dev_server.py', str(port), '--data', demo], cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    R = Report()
    try:
        for _ in range(50):
            try:
                socket.create_connection(('127.0.0.1', port), 0.3).close()
                break
            except OSError:
                time.sleep(0.2)
        base = 'http://127.0.0.1:%d/' % port

        async def run():
            async with async_playwright() as p:
                for d in ('iPhone 13', 'Pixel 7'):
                    await mobile(p, d, base, R)
                await desktop(p, base, R)
        asyncio.run(run())
    finally:
        proc.terminate()
        if not KEEP:
            shutil.rmtree(tmp, ignore_errors=True)
    for f in R.fails:
        print('✗', f)
    for n in R.notes:
        print('·', n)
    print('\n휴대폰 점검: %s — 스크린샷 %s' % ('통과' if not R.fails else '실패 %d건' % len(R.fails), SHOTS))
    return 1 if R.fails else 0


if __name__ == '__main__':
    sys.exit(main())
