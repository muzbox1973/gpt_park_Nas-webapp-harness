'use strict';
// ══════════════════════════════════════════════════════════════
//  휴대폰 전용 화면 — body.mobile 일 때만 동작 (PC 화면 코드는 그대로)
//  · 휴대폰 또는 폭 820px 이하 창이면 자동 전환, 창 폭이 바뀌면 다시 판단
//  · ?ui=m 모바일 강제 · ?ui=pc PC 화면 강제 (이 브라우저에 기억) · 더보기 → PC 화면 / PC 의 📱 버튼 → 복귀
//  · 하단 탭: 🏠 홈 + 메뉴 최대 3개 + ☰ 더보기 / 등록은 오른쪽 아래 ＋ 버튼
//  · 앱 고유 화면(VIEWS)은 그대로 쓰이며, 휴대폰 전용 화면이 필요하면 VIEWS.x.mobile(main) 을 함께 정의
// ══════════════════════════════════════════════════════════════
const MOB = { on: false, page: {}, mq: null };
const M_PAGE = 40;   // 카드 목록 한 번에 보여 줄 건수 (더 보기로 추가)

function mWant() {
  const p = lsGet('ui');
  if (p === 'm') return true;
  if (p === 'pc') return false;
  return MOB.mq.matches;
}
function mApply() {
  const on = mWant();
  const changed = on !== MOB.on;
  MOB.on = on;
  document.body.classList.toggle('mobile', on);
  // PC 화면을 고른 좁은 창(휴대폰)에서는 모바일 화면으로 돌아가는 버튼을 보여 준다
  $('#mBack').hidden = on || !(lsGet('ui') === 'pc' && MOB.mq.matches);
  return changed;
}
function mInit() {
  MOB.mq = window.matchMedia('(max-width: 820px)');
  const q = new URLSearchParams(location.search).get('ui');
  if (q === 'm' || q === 'pc') lsSet('ui', q);
  mApply();
  if (MOB.on) S.view = 'm:home';
  const onChange = () => { if (mApply() && S.config.title) { if (MOB.on && !S.view.startsWith('col:')) S.view = 'm:home'; renderShell(); renderView(); } };
  if (MOB.mq.addEventListener) MOB.mq.addEventListener('change', onChange); else MOB.mq.addListener(onChange);
  $('#mBack').onclick = () => { lsSet('ui', null); onChange(); };
  $('#mFab').onclick = () => { const c = mCurCol(); if (c) openForm(c, null); };
}
function mSetUi(v) { lsSet('ui', v); if (mApply()) { if (MOB.on) S.view = 'm:home'; window.scrollTo(0, 0); renderShell(); renderView(); } }

// ─────────── 탭 ───────────
const M_EMOJI = /^(\p{Extended_Pictographic}️?|☰)\s*/u;   // ☰ 는 이모지 속성이 아니라 따로 지정
function mSplit(label) {
  const m = String(label).match(M_EMOJI);
  return m ? [m[1], label.slice(m[0].length)] : ['📋', String(label)];
}
function mTabs() {
  const main = navItems().filter(([k]) => !['access', 'audit', 'admin'].includes(k));
  return { tabs: main.slice(0, 3), rest: main.slice(3) };
}
function mCurCol() { return S.view.startsWith('col:') ? S.view.slice(4) : (S.view === 'm:home' ? Object.keys(S.schema.collections)[0] : ''); }
function mShell() {
  const { tabs } = mTabs();
  const valid = ['m:home', 'm:more'].concat(navItems().map(i => i[0]));
  if (!valid.includes(S.view)) S.view = 'm:home';
  const badge = mNewCount();
  const all = [['m:home', '🏠 홈']].concat(tabs).concat([['m:more', '☰ 더보기']]);
  $('#mTabs').innerHTML = all.map(([k, l]) => {
    const [ic, tx] = mSplit(l);
    const on = k === S.view || (k === 'm:more' && !all.some(a => a[0] === S.view));
    return `<button data-v="${esc(k)}" class="${on ? 'on' : ''}" aria-label="${esc(tx)}"><span class="ic">${esc(ic)}${k === 'm:home' && badge ? `<i class="bd">${badge > 99 ? '99+' : badge}</i>` : ''}</span><span class="tx">${esc(tx)}</span></button>`;
  }).join('');
  $$('#mTabs button').forEach(b => b.onclick = () => { if (S.view === b.dataset.v) { window.scrollTo({ top: 0, behavior: 'smooth' }); return; } S.view = b.dataset.v; window.scrollTo(0, 0); renderShell(); renderView(); });
  const col = mCurCol();
  $('#mFab').hidden = !(col && canWrite() && (S.view === 'm:home' || S.view.startsWith('col:')));
  $('#mFab').setAttribute('aria-label', col ? colDef(col).label + ' 등록' : '등록');
}

// ─────────── 화면 분기 ───────────
function mView(main) {
  const v = S.view;
  if (v === 'm:home') { mHome(main); return true; }
  if (v === 'm:more') { mMore(main); return true; }
  if (v.startsWith('col:')) { mList(main, v.slice(4)); return true; }
  if (VIEWS[v] && VIEWS[v].mobile) { VIEWS[v].mobile(main); return true; }
  return false;   // 접속 현황 · 사용 이력 · 관리자 · 앱 고유 화면은 PC 화면을 카드형 CSS 로 표시
}

// ─────────── 홈: 요약 · 최근 소식 ───────────
function mMine(col, r) {
  const d = colDef(col);
  if (!S.me) return false;
  return d.ownerField ? r[d.ownerField] === S.me.teamId : (r.createdBy || {}).teamId === S.me.teamId;
}
function mTitle(col, r) {
  const d = colDef(col);
  const tf = d.titleField || (d.fields.find(f => f.type === 'text') || {}).key;
  return (tf && r[tf]) || d.label;
}
// 최근 소식: 내 팀 항목에 다른 팀이 남긴 메모 · 최근 등록 (접속 전이면 전체)
function mActivity(days = 7) {
  const since = new Date(Date.now() - days * 86400000).toISOString().slice(0, 10);
  const out = [];
  for (const col of Object.keys(S.schema.collections)) {
    for (const r of S.data[col] || []) {
      const mine = mMine(col, r);
      for (const n of r.notes || []) {
        if (String(n.at) < since) continue;
        if (S.me && (!mine || n.teamId === S.me.teamId)) continue;
        out.push({ at: n.at, col, id: r.id, kind: 'note', who: (n.admin && !n.teamId ? '관리자' : teamName(n.teamId)) + ' ' + (n.by || ''), text: n.text, title: mTitle(col, r) });
      }
      if (String(r.createdAt) >= since && (!S.me || (r.createdBy || {}).teamId !== S.me.teamId))
        out.push({ at: r.createdAt, col, id: r.id, kind: 'new', who: teamName((r.createdBy || {}).teamId) + ' ' + ((r.createdBy || {}).name || ''), text: '', title: mTitle(col, r) });
    }
  }
  return out.sort((a, b) => (a.at < b.at ? 1 : -1));
}
function mNewCount() {
  if (!S.me) return 0;
  const seen = lsGet('homeSeen') || '';
  return mActivity(7).filter(a => a.kind === 'note' && String(a.at) > seen).length;
}
function mHome(main) {
  const cols = Object.entries(S.schema.collections);
  const wk = new Date(Date.now() - 7 * 86400000).toISOString().slice(0, 10);
  const seen = lsGet('homeSeen') || '';
  const act = mActivity(7).slice(0, 15);
  main.innerHTML = `
    <section class="m-hello">${S.me ? `<b>${esc(teamName(S.me.teamId))}</b> ${esc(S.me.name)}님` : (isAdmin() ? '<b>관리자</b> 모드' : '둘러보기 중 — <button class="lnk" id="mLogin">접속하기</button>')}</section>
    <section class="m-kpis">${cols.map(([c, d]) => {
      const rows = S.data[c] || [];
      const mine = rows.filter(r => mMine(c, r)).length;
      const nw = rows.filter(r => String(r.createdAt) >= wk).length;
      return `<button class="m-kpi" data-col="${esc(c)}" data-mine="${S.me ? 1 : 0}"><span class="k">${esc(d.label)}</span>
        <span class="v">${S.me ? mine : rows.length}<small>건</small></span><span class="s">${S.me ? `내 팀 · 전체 ${rows.length}` : '전체'} · 7일 신규 ${nw}</span></button>`;
    }).join('')}</section>
    <h3 class="m-h">최근 소식 <small>${S.me ? '내 팀 항목의 다른 팀 메모 · 새 등록' : '최근 7일'}</small></h3>
    <section class="m-cards">${act.length ? act.map(a => `<button class="m-card${String(a.at) > seen && a.kind === 'note' ? ' new' : ''}" data-col="${esc(a.col)}" data-id="${esc(a.id)}">
      <span class="m-ttl">${a.kind === 'note' ? '💬' : '🆕'} ${esc(a.title)}</span>
      ${a.text ? `<span class="m-txt">${esc(a.text)}</span>` : ''}
      <span class="m-meta">${esc(colDef(a.col).label)} · ${esc(a.who)} · ${esc(fmtAt(a.at))}</span></button>`).join('') : '<div class="empty">최근 7일 소식이 없습니다</div>'}</section>`;
  if ($('#mLogin')) $('#mLogin').onclick = () => gate();
  $$('.m-kpi', main).forEach(b => b.onclick = () => { const q = S.q[b.dataset.col] || (S.q[b.dataset.col] = { text: '', f: {}, mine: false }); q.mine = b.dataset.mine === '1'; S.view = 'col:' + b.dataset.col; window.scrollTo(0, 0); renderShell(); renderView(); });
  $$('.m-card', main).forEach(b => b.onclick = () => openDetail(b.dataset.col, b.dataset.id));
  if (S.me) { lsSet('homeSeen', new Date().toISOString()); const bd = $('#mTabs .bd'); if (bd) bd.remove(); }
}

// ─────────── 목록: 카드 ───────────
function mList(main, col) {
  const d = colDef(col);
  const { rows, q } = listRows(col);
  const filt = filterFields(col);
  const nf = Object.values(q.f).filter(Boolean).length;
  const lim = MOB.page[col] || M_PAGE;
  const chipF = d.fields.filter(f => f.type === 'select').slice(0, 3);
  const dateF = (d.listColumns || []).map(k => d.fields.find(f => f.key === k)).filter(f => f && f.type === 'date');
  main.innerHTML = `
    <div class="m-search">
      <input type="search" id="mQ" placeholder="${esc(d.label)} 검색" value="${esc(q.text)}" enterkeyhint="search">
      <button class="btn${nf ? ' pri' : ''}" id="mFilt" aria-expanded="${q.open ? 'true' : 'false'}">필터${nf ? ' ' + nf : ''}</button>
    </div>
    <div class="m-filters" ${q.open ? '' : 'hidden'}>
      ${filt.map(f => `<label>${esc(f.label)}<select data-f="${esc(f.key)}"><option value="">전체</option>${filterOpts(f).map(([v, l]) => `<option value="${esc(v)}" ${q.f[f.key] === v ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></label>`).join('')}
      ${nf ? '<button class="btn" id="mClr">필터 지우기</button>' : ''}
    </div>
    <div class="m-sub">
      ${S.me ? `<button class="chipbtn${q.mine ? ' on' : ''}" id="mMine">내 팀만</button>` : ''}
      <span class="count">${rows.length}건</span>
    </div>
    <section class="m-cards">${rows.length ? rows.slice(0, lim).map(r => `<button class="m-card${mMine(col, r) ? ' mine' : ''}" data-id="${esc(r.id)}">
      <span class="m-ttl">${esc(mTitle(col, r))}</span>
      ${chipF.length ? `<span class="m-chips">${chipF.map(f => r[f.key] ? `<i data-v="${esc(r[f.key])}">${esc(r[f.key])}</i>` : '').join('')}</span>` : ''}
      <span class="m-meta">${esc([d.ownerField ? teamName(r[d.ownerField]) : teamName((r.createdBy || {}).teamId)].concat(dateF.map(f => r[f.key] ? f.label + ' ' + r[f.key] : '')).filter(Boolean).join(' · '))}${(r.notes || []).length ? ` · 💬 ${(r.notes || []).length}` : ''}</span>
    </button>`).join('') : `<div class="empty">${q.text || nf || q.mine ? '조건에 맞는 항목이 없습니다' : '등록된 항목이 없습니다'}</div>`}</section>
    ${rows.length > lim ? `<button class="btn m-more-btn" id="mMore">더 보기 (${rows.length - lim}건 남음)</button>` : ''}`;
  const qi = $('#mQ');
  let tmr;
  qi.oninput = () => { clearTimeout(tmr); tmr = setTimeout(() => { q.text = qi.value; MOB.page[col] = M_PAGE; mList(main, col); const n = $('#mQ'); n.focus(); n.setSelectionRange(n.value.length, n.value.length); }, 250); };
  $('#mFilt').onclick = () => { q.open = !q.open; mList(main, col); };
  $$('[data-f]', main).forEach(s => s.onchange = () => { q.f[s.dataset.f] = s.value; MOB.page[col] = M_PAGE; mList(main, col); });
  if ($('#mClr')) $('#mClr').onclick = () => { q.f = {}; mList(main, col); };
  if ($('#mMine')) $('#mMine').onclick = () => { q.mine = !q.mine; mList(main, col); };
  if ($('#mMore')) $('#mMore').onclick = () => { MOB.page[col] = lim + M_PAGE; mList(main, col); };
  $$('.m-card', main).forEach(b => b.onclick = () => openDetail(col, b.dataset.id));
}

// ─────────── 더보기 ───────────
function mMore(main) {
  const { rest } = mTabs();
  const sys = [['access', '👥 접속 현황']].concat(isAdmin() ? [['audit', '📜 사용 이력'], ['admin', '⚙️ 관리자']] : []);
  const item = (k, l) => { const [ic, tx] = mSplit(l); return `<button class="m-row" data-v="${esc(k)}"><span>${esc(ic)}</span>${esc(tx)}<b>›</b></button>`; };
  main.innerHTML = `
    <section class="m-group">
      <button class="m-row" id="mWho"><span>👤</span>${S.me ? esc(teamName(S.me.teamId) + ' · ' + S.me.name) : '접속자 확인'}<b>${S.me ? '변경' : '›'}</b></button>
      ${S.adminToken ? `<div class="m-row m-seg"><span>🔑</span>모드<span class="seg2"><button data-m="admin" class="${S.mode === 'admin' ? 'on' : ''}">관리자</button><button data-m="team" class="${S.mode === 'team' ? 'on' : ''}">팀</button></span></div>`
        : `<button class="m-row" id="mAdm"><span>🔑</span>관리자 접속<b>›</b></button>`}
    </section>
    ${rest.length ? `<section class="m-group">${rest.map(([k, l]) => item(k, l)).join('')}</section>` : ''}
    <section class="m-group">${sys.map(([k, l]) => item(k, l)).join('')}</section>
    <section class="m-group">
      <a class="m-row" href="manual.html"><span>❓</span>사용자 매뉴얼<b>›</b></a>
      <button class="m-row" id="mPc"><span>💻</span>PC 화면으로 보기<b>›</b></button>
    </section>
    <p class="muted m-foot">${esc(S.config.title)}${S.test ? ' · TEST' : ''}</p>`;
  $$('.m-row[data-v]', main).forEach(b => b.onclick = () => { S.view = b.dataset.v; window.scrollTo(0, 0); renderShell(); renderView(); });
  $('#mWho').onclick = () => gate();
  if ($('#mAdm')) $('#mAdm').onclick = adminLogin;
  $$('.seg2 [data-m]', main).forEach(b => b.onclick = () => { S.mode = b.dataset.m; ssSet('mode', S.mode); renderShell(); renderView(); });
  $('#mPc').onclick = () => mSetUi('pc');
}
