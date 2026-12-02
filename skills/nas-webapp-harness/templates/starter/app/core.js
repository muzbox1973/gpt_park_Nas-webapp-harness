'use strict';
// ══════════════════════════════════════════════════════════════
//  사내 NAS 웹앱 — 화면 (빌드 과정 없는 순수 JavaScript)
//  api/schema.json 의 collections 정의로 목록 · 등록 · 상세 · 엑셀 저장/일괄 등록 화면을 만든다.
//  앱 고유 화면(대시보드 · 현황판 · 리포트 등)은 app/ 아래 별도 파일로 추가하고 VIEWS 에 등록한다.
// ══════════════════════════════════════════════════════════════
const API = 'api/app.php';
const S = {
  app: {}, schema: { collections: {} }, config: { title: '', teams: [] }, data: {},
  me: null, adminToken: '', mode: 'team', test: false, writable: true, adminReady: false,
  view: '', q: {}, sort: {}, modal: false,
};
let NS = '';   // 브라우저 저장 키 접두어 — 앱 주소(폴더)별로 분리 → 운영 /app/ 과 테스트 /app-test/ 가 섞이지 않음

// ─────────── 유틸 ───────────
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const today = () => { const d = new Date(); d.setMinutes(d.getMinutes() - d.getTimezoneOffset()); return d.toISOString().slice(0, 10); };
const fmtAt = s => s ? String(s).slice(0, 16).replace('T', ' ') : '';
function lsGet(k) { try { return JSON.parse(localStorage.getItem(NS + k)); } catch (e) { return null; } }
function lsSet(k, v) { try { v == null ? localStorage.removeItem(NS + k) : localStorage.setItem(NS + k, JSON.stringify(v)); } catch (e) {} }
function ssGet(k) { try { return JSON.parse(sessionStorage.getItem(NS + k)); } catch (e) { return null; } }
function ssSet(k, v) { try { v == null ? sessionStorage.removeItem(NS + k) : sessionStorage.setItem(NS + k, JSON.stringify(v)); } catch (e) {} }
function toast(msg, err) {
  const d = document.createElement('div');
  d.textContent = msg;
  if (err) d.className = 'err';
  $('#toast').appendChild(d);
  setTimeout(() => d.remove(), err ? 5000 : 2600);
}
function setNet(ok) { $('#net').classList.toggle('off', !ok); }

// ─────────── API ───────────
async function api(action, body, opt = {}) {
  const b = Object.assign({}, body || {});
  if (S.me && S.me.token && !b.token) b.token = S.me.token;
  if (isAdmin() && !b.adminToken) b.adminToken = S.adminToken;
  let res;
  try {
    res = await fetch(`${API}?action=${encodeURIComponent(action)}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b) });
  } catch (e) { setNet(false); throw new Error('서버에 연결할 수 없습니다'); }
  let j;
  try { j = await res.json(); } catch (e) { throw new Error('서버 응답 오류 (' + res.status + ')'); }
  setNet(true);
  if (!j.ok) {
    const err = new Error(j.error || '오류'); err.code = j.code; err.data = j;
    if (j.authRequired === 'team' && !opt.noGate) { S.me = null; ssSet('me', null); renderShell(); gate(); }
    if (j.authRequired === 'admin') { S.adminToken = ''; ssSet('admin', null); applyMode(); }
    throw err;
  }
  return j;
}
async function load(silent) {
  try {
    const r = await fetch(`${API}?action=load&_=${Date.now()}`);
    const j = await r.json();
    if (!j.ok) throw new Error(j.error);
    S.app = j.app || {}; S.schema = j.schema; S.config = j.config; S.data = j.data || {};
    S.test = !!j.test; S.writable = j.writable !== false; S.adminReady = !!j.adminReady;
    document.body.classList.toggle('test', S.test);
    document.body.classList.toggle('readonly', !S.writable);
    setNet(true);
    return true;
  } catch (e) {
    setNet(false);
    if (!silent) toast('데이터를 불러오지 못했습니다: ' + e.message, true);
    return false;
  }
}

// ─────────── 권한 ───────────
function isAdmin() { return !!S.adminToken && S.mode === 'admin'; }
function teamName(id) { const t = S.config.teams.find(x => x.id === id); return t ? t.name : (id || ''); }
function colDef(col) { return S.schema.collections[col]; }
function canEdit(def, rec) {
  if (isAdmin()) return true;
  if (!S.me) return false;
  if (def.ownerField) return rec[def.ownerField] === S.me.teamId;
  return (rec.createdBy || {}).teamId === S.me.teamId;
}
function canWrite() { return S.writable && (isAdmin() || !!S.me); }

// ─────────── 값 표시 ───────────
function optsOf(f) { return f.source === 'teams' ? S.config.teams.map(t => t.id) : (f.options || []); }
function showVal(f, v) {
  if (v == null || v === '' || (Array.isArray(v) && !v.length)) return '';
  switch (f.type) {
    case 'team': return teamName(v);
    case 'multi': return v.map(x => f.source === 'teams' ? teamName(x) : x).join(', ');
    case 'bool': return v ? '예' : '';
    case 'files': return v.length + '개';
    case 'number': return Number(v).toLocaleString('ko-KR');
    default: return String(v);
  }
}
function filesHtml(v) {
  return (v || []).map(a => `<a href="${API}?action=download&f=${encodeURIComponent(a.name)}&n=${encodeURIComponent(a.orig)}">📎 ${esc(a.orig)}</a> <span class="muted">(${Math.ceil((a.size || 0) / 1024)}KB)</span>`).join('<br>');
}

// ─────────── 셸 (상단 · 메뉴) ───────────
const VIEWS = {};   // 앱 고유 화면: VIEWS.dashboard = { label: '📊 대시보드', render(main){…}, admin:false }
function navItems() {
  const items = [];
  for (const k of Object.keys(VIEWS)) if (!VIEWS[k].admin || isAdmin()) items.push([k, VIEWS[k].label]);
  for (const [col, d] of Object.entries(S.schema.collections)) items.push(['col:' + col, d.label || col]);
  items.push(['access', '👥 접속 현황']);
  if (isAdmin()) items.push(['audit', '📜 사용 이력'], ['admin', '⚙️ 관리자']);
  return items;
}
function renderShell() {
  document.title = (S.test ? '[TEST] ' : '') + S.config.title;
  $('#title').textContent = S.config.title;
  $('#meChip').textContent = S.me ? `${teamName(S.me.teamId)} · ${S.me.name}` : (isAdmin() ? '관리자' : '접속자 확인');   // safe-text (textContent)
  applyMode();
  if (typeof MOB !== 'undefined' && MOB.on) return mShell();   // 휴대폰 화면 (app/mobile.js)
  const items = navItems();
  if (!items.some(i => i[0] === S.view)) S.view = items.length ? items[0][0] : '';
  $('#nav').innerHTML = items.map(([k, l]) => `<button data-v="${esc(k)}" class="${k === S.view ? 'on' : ''}">${esc(l)}</button>`).join('');
  $$('#nav button').forEach(b => b.onclick = () => { S.view = b.dataset.v; renderShell(); renderView(); });
}
function applyMode() {
  document.body.classList.toggle('admin-mode', isAdmin());
  $('#modeBox').innerHTML = S.adminToken
    ? `<span class="seg"><button data-m="admin" class="${S.mode === 'admin' ? 'on' : ''}">🔑 관리자</button><button data-m="team" class="${S.mode === 'team' ? 'on' : ''}">👥 팀</button></span>`
    : `<button class="chip" id="adminBtn">🔑</button>`;
  $$('#modeBox [data-m]').forEach(b => b.onclick = () => { S.mode = b.dataset.m; ssSet('mode', S.mode); renderShell(); renderView(); });
  const ab = $('#adminBtn'); if (ab) ab.onclick = adminLogin;
}
function renderView() {
  const main = $('#main');
  if (S.modal) return;   // 입력 중에는 다시 그리지 않음
  if (typeof MOB !== 'undefined' && MOB.on && mView(main)) return;   // 휴대폰 전용 화면이 처리한 경우
  const v = S.view;
  if (v.startsWith('col:')) return viewList(main, v.slice(4));
  if (VIEWS[v]) return VIEWS[v].render(main);
  if (v === 'access') return viewAccess(main);
  if (v === 'audit' && isAdmin()) return viewAudit(main);
  if (v === 'admin' && isAdmin()) return viewAdmin(main);
  main.innerHTML = '<div class="empty">메뉴를 선택하세요</div>';
}

// ─────────── 모달 ───────────
function openModal(title, body, foot) {
  S.modal = true;
  document.body.classList.add('modal-open');
  // 휴대폰: 뒤로가기 버튼이 앱을 떠나지 않고 창을 닫도록 기록 하나를 쌓아 둔다 (열려 있는 동안 하나만)
  if (document.body.classList.contains('mobile') && !S.modalHist) { try { history.pushState({ modal: 1 }, ''); S.modalHist = true; } catch (e) {} }
  $('#modalBox').innerHTML = `<div class="hd"><h2>${esc(title)}</h2><button class="btn sm" data-x>✕</button></div><div class="bd">${body}</div>${foot ? `<div class="ft">${foot}</div>` : ''}`;
  $('#modal').classList.add('on');
  $('#modalBox [data-x]').onclick = closeModal;
  return $('#modalBox');
}
function hideModal() { $('#modal').classList.remove('on'); S.modal = false; document.body.classList.remove('modal-open'); }
function closeModal() { hideModal(); renderView(); }
window.addEventListener('popstate', () => { S.modalHist = false; if (S.modal) closeModal(); });
$('#modal').addEventListener('mousedown', e => { if (e.target.id === 'modal') closeModal(); });
document.addEventListener('keydown', e => { if (e.key === 'Escape' && S.modal) closeModal(); });

// ─────────── 목록 ───────────
// 검색 · 필터 · '내 팀만' · 정렬을 적용한 목록 (PC · 휴대폰 공용)
function listRows(col) {
  const d = colDef(col);
  const fields = d.fields;
  const q = S.q[col] || (S.q[col] = { text: '', f: {}, mine: false });
  let rows = (S.data[col] || []).slice();
  for (const [k, val] of Object.entries(q.f)) if (val) rows = rows.filter(r => r[k] === val);
  if (q.mine && S.me) rows = rows.filter(r => d.ownerField ? r[d.ownerField] === S.me.teamId : (r.createdBy || {}).teamId === S.me.teamId);
  if (q.text) {
    const t = q.text.toLowerCase();
    rows = rows.filter(r => fields.some(f => showVal(f, r[f.key]).toLowerCase().includes(t)) || (r.notes || []).some(n => (n.text || '').toLowerCase().includes(t)));
  }
  const srt = S.sort[col] || d.sort || '-createdAt';
  const sk = srt.replace(/^-/, ''), dir = srt[0] === '-' ? -1 : 1;
  rows.sort((a, b) => { const x = a[sk] == null ? '' : a[sk], y = b[sk] == null ? '' : b[sk]; return (x > y ? 1 : x < y ? -1 : 0) * dir; });
  return { rows, q, sk, dir };
}
function filterFields(col) { return colDef(col).fields.filter(f => ['select', 'team'].includes(f.type)); }
function filterOpts(f) { return f.type === 'team' ? S.config.teams.map(t => [t.id, t.name]) : optsOf(f).map(o => [o, o]); }
function viewList(main, col) {
  const d = colDef(col);
  const fields = d.fields;
  const cols = (d.listColumns || fields.slice(0, 6).map(f => f.key)).map(k => fields.find(f => f.key === k)).filter(Boolean);
  const { rows, q, sk, dir } = listRows(col);
  const filt = filterFields(col);

  main.innerHTML = `
    <div class="bar">
      <input type="search" id="qText" placeholder="검색" value="${esc(q.text)}" style="width:220px">
      ${filt.map(f => `<select data-f="${esc(f.key)}"><option value="">${esc(f.label)} 전체</option>${filterOpts(f).map(([v, l]) => `<option value="${esc(v)}" ${q.f[f.key] === v ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>`).join('')}
      ${S.me ? `<label class="muted"><input type="checkbox" id="qMine" ${q.mine ? 'checked' : ''}> 내 팀만</label>` : ''}
      <span class="count">${rows.length}건</span>
      <span class="grow"></span>
      <button class="btn" id="xlsOut">⬇ 엑셀 저장</button>
      ${isAdmin() ? `<button class="btn" id="xlsIn">📥 엑셀 일괄 등록</button>` : ''}
      ${canWrite() ? `<button class="btn pri" id="addBtn">＋ 등록</button>` : ''}
    </div>
    <div class="card" style="overflow:auto">
      ${rows.length ? `<table class="list"><thead><tr>${cols.map(f => `<th data-k="${esc(f.key)}" class="${['longtext', 'files', 'multi'].includes(f.type) ? 'hide-m' : ''}">${esc(f.label)}${sk === f.key ? (dir < 0 ? ' ▼' : ' ▲') : ''}</th>`).join('')}<th class="hide-m">메모</th></tr></thead>
      <tbody>${rows.map(r => `<tr data-id="${esc(r.id)}" class="${S.me && d.ownerField && r[d.ownerField] === S.me.teamId ? 'mine' : ''}">${cols.map(f => `<td data-l="${esc(f.label)}" class="${['longtext', 'files', 'multi'].includes(f.type) ? 'hide-m' : ''}">${esc(showVal(f, r[f.key]))}</td>`).join('')}<td class="hide-m muted">${(r.notes || []).length || ''}</td></tr>`).join('')}</tbody></table>`
      : `<div class="empty">등록된 ${esc(d.label || '')} 항목이 없습니다</div>`}
    </div>`;
  const qt = $('#qText');
  qt.oninput = () => { q.text = qt.value; viewList(main, col); const n = $('#qText'); n.focus(); n.setSelectionRange(n.value.length, n.value.length); };
  $$('[data-f]', main).forEach(s => s.onchange = () => { q.f[s.dataset.f] = s.value; viewList(main, col); });
  if ($('#qMine')) $('#qMine').onchange = e => { q.mine = e.target.checked; viewList(main, col); };
  $$('th[data-k]', main).forEach(th => th.onclick = () => { const k = th.dataset.k; S.sort[col] = (sk === k && dir < 0) ? k : '-' + k; viewList(main, col); });
  $$('tbody tr', main).forEach(tr => tr.onclick = () => openDetail(col, tr.dataset.id));
  $('#xlsOut').onclick = () => exportXlsx(col, rows);
  if ($('#xlsIn')) $('#xlsIn').onclick = () => importXlsx(col);
  if ($('#addBtn')) $('#addBtn').onclick = () => openForm(col, null);
}

// ─────────── 등록 · 수정 ───────────
function inputHtml(f, v, rec, def) {
  const id = 'f_' + f.key;
  const lockOwner = def.ownerField === f.key && !isAdmin();
  switch (f.type) {
    case 'longtext': return `<textarea id="${id}" maxlength="${f.max || 5000}">${esc(v || '')}</textarea>`;
    case 'date': return `<input type="date" id="${id}" value="${esc(v || (f.required && !rec ? today() : ''))}">`;
    case 'number': return `<input type="number" id="${id}" value="${v == null ? '' : esc(v)}" step="any">`;
    case 'bool': return `<label class="checks"><input type="checkbox" id="${id}" ${v ? 'checked' : ''}> 예</label>`;
    case 'select': return `<select id="${id}">${optsOf(f).map(o => `<option ${o === v ? 'selected' : ''}>${esc(o)}</option>`).join('')}</select>`;
    case 'team': {
      const cur = v || (S.me ? S.me.teamId : '');
      return `<select id="${id}" ${lockOwner ? 'disabled' : ''}><option value="">선택</option>${S.config.teams.map(t => `<option value="${esc(t.id)}" ${t.id === cur ? 'selected' : ''}>${esc(t.name)}</option>`).join('')}</select>`;
    }
    case 'multi': return `<div class="checks" id="${id}">${optsOf(f).map(o => `<label><input type="checkbox" value="${esc(o)}" ${(v || []).includes(o) ? 'checked' : ''}> ${esc(f.source === 'teams' ? teamName(o) : o)}</label>`).join('')}</div>`;
    case 'files': return `<div id="${id}" data-files="${esc(JSON.stringify(v || []))}"></div><input type="file" id="${id}_up" multiple>`;
    default: return `<input type="text" id="${id}" value="${esc(v || '')}" maxlength="${f.max || 200}" style="width:100%">`;
  }
}
function readInput(f) {
  const el = $('#f_' + f.key);
  switch (f.type) {
    case 'bool': return el.checked;
    case 'multi': return $$('input:checked', el).map(x => x.value);
    case 'number': return el.value === '' ? null : el.value;
    case 'files': return JSON.parse(el.dataset.files || '[]');
    default: return el.value;
  }
}
function drawFiles(f) {
  const box = $('#f_' + f.key);
  const list = JSON.parse(box.dataset.files || '[]');
  box.innerHTML = list.map((a, i) => `<div>📎 ${esc(a.orig)} <button class="btn sm bad" data-rm="${i}">삭제</button></div>`).join('');
  $$('[data-rm]', box).forEach(b => b.onclick = () => { list.splice(+b.dataset.rm, 1); box.dataset.files = JSON.stringify(list); drawFiles(f); });
}
async function uploadFile(file) {
  const fd = new FormData();
  fd.append('file', file);
  if (S.me) fd.append('token', S.me.token);
  if (isAdmin()) fd.append('adminToken', S.adminToken);
  const r = await fetch(`${API}?action=upload`, { method: 'POST', body: fd });
  const j = await r.json();
  if (!j.ok) throw new Error(j.error);
  return { name: j.name, orig: j.orig, size: j.size };
}
function openForm(col, rec) {
  const def = colDef(col);
  const box = openModal(`${def.label} ${rec ? '수정' : '등록'}`,   // safe-text (openModal 이 제목을 esc 처리)
    `<div class="form">${def.fields.map(f => `<label for="f_${esc(f.key)}">${esc(f.label)}${f.required ? ' <span class="req">*</span>' : ''}</label><div>${inputHtml(f, rec ? rec[f.key] : null, rec, def)}</div>`).join('')}</div>`,
    `<button class="btn" data-x2>취소</button><button class="btn pri" id="saveBtn">저장</button>`);
  $('[data-x2]', box).onclick = closeModal;
  def.fields.filter(f => f.type === 'files').forEach(f => {
    drawFiles(f);
    $('#f_' + f.key + '_up').onchange = async e => {
      const box2 = $('#f_' + f.key);
      const list = JSON.parse(box2.dataset.files || '[]');
      for (const file of e.target.files) {
        try { list.push(await uploadFile(file)); } catch (err) { toast(file.name + ': ' + err.message, true); }
      }
      box2.dataset.files = JSON.stringify(list); drawFiles(f); e.target.value = '';
    };
  });
  $('#saveBtn').onclick = async () => {
    const record = { id: rec ? rec.id : '' };
    for (const f of def.fields) record[f.key] = readInput(f);
    try {
      $('#saveBtn').disabled = true;
      await api('saveRecord', { col, record, baseUpdatedAt: rec ? rec.updatedAt : '' });
      toast('저장했습니다');
      hideModal();
      await load(true); renderView();
    } catch (e) {
      $('#saveBtn').disabled = false;
      toast(e.message, true);
      if (e.code === 409) { hideModal(); await load(true); renderView(); }
    }
  };
}

// ─────────── 상세 · 메모 ───────────
function openDetail(col, id) {
  const def = colDef(col);
  const rec = (S.data[col] || []).find(r => r.id === id);
  if (!rec) return toast('항목을 찾을 수 없습니다 (삭제되었을 수 있음)', true);
  const ed = canEdit(def, rec) && S.writable;
  const title = def.titleField ? rec[def.titleField] : def.label;
  const box = openModal(title || def.label, `
    <dl class="kv">${def.fields.map(f => `<dt>${esc(f.label)}</dt><dd>${f.type === 'files' ? (filesHtml(rec[f.key]) || '-') : esc(showVal(f, rec[f.key]) || '-')}</dd>`).join('')}
      <dt>등록</dt><dd class="muted">${esc(fmtAt(rec.createdAt))} · ${esc(teamName((rec.createdBy || {}).teamId))} ${esc((rec.createdBy || {}).name || '')}</dd>
      <dt>수정</dt><dd class="muted">${esc(fmtAt(rec.updatedAt))} · ${esc(teamName((rec.updatedBy || {}).teamId))} ${esc((rec.updatedBy || {}).name || '')}</dd></dl>
    <div class="notes"><b>메모 · 진행사항</b>
      ${(rec.notes || []).slice().reverse().map(n => `<div class="note"><div class="who">${esc(fmtAt(n.at))} · ${esc(n.admin && !n.teamId ? '관리자' : teamName(n.teamId))} ${esc(n.by || '')}
        ${(isAdmin() || (S.me && n.teamId === S.me.teamId && n.by === S.me.name)) ? `<button class="btn sm bad" data-dn="${esc(n.id)}">삭제</button>` : ''}</div>${esc(n.text)}</div>`).join('') || '<div class="muted" style="padding:8px 0">아직 메모가 없습니다</div>'}
      ${canWrite() ? `<div style="margin-top:10px"><textarea id="noteText" placeholder="메모 · 진행사항 입력"></textarea><div style="text-align:right;margin-top:6px"><button class="btn pri" id="noteBtn">메모 등록</button></div></div>` : ''}
    </div>`,
    `${ed ? `<button class="btn bad" id="delBtn">삭제</button><span style="flex:1"></span><button class="btn pri" id="editBtn">수정</button>` : ''}<button class="btn" data-x2>닫기</button>`);
  $('[data-x2]', box).onclick = closeModal;
  if ($('#editBtn')) $('#editBtn').onclick = () => openForm(col, rec);
  if ($('#delBtn')) $('#delBtn').onclick = async () => {
    if (!confirm('삭제하시겠습니까? (사용 이력에 삭제 내용이 남습니다)')) return;
    try { await api('deleteRecord', { col, id }); toast('삭제했습니다'); hideModal(); await load(true); renderView(); }
    catch (e) { toast(e.message, true); }
  };
  if ($('#noteBtn')) $('#noteBtn').onclick = async () => {
    const text = $('#noteText').value.trim();
    if (!text) return;
    try { await api('addNote', { col, id, text }); await load(true); hideModal(); openDetail(col, id); }
    catch (e) { toast(e.message, true); }
  };
  $$('[data-dn]', box).forEach(b => b.onclick = async () => {
    if (!confirm('메모를 삭제하시겠습니까?')) return;
    try { await api('deleteNote', { col, id, noteId: b.dataset.dn }); await load(true); hideModal(); openDetail(col, id); }
    catch (e) { toast(e.message, true); }
  });
}

// ─────────── 엑셀 ───────────
function exportXlsx(col, rows) {
  if (!window.XLSX) return toast('엑셀 라이브러리를 불러오지 못했습니다 (인터넷 · CDN 확인)', true);
  const def = colDef(col);
  const fields = def.fields.filter(f => f.type !== 'files');
  const aoa = [fields.map(f => f.label).concat(['메모'])].concat(rows.map(r => fields.map(f => f.type === 'number' ? r[f.key] : showVal(f, r[f.key])).concat([(r.notes || []).map(n => `[${fmtAt(n.at)} ${teamName(n.teamId)} ${n.by}] ${n.text}`).join('\n')])));   // safe-text (엑셀 셀 — HTML 아님)
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, XLSX.utils.aoa_to_sheet(aoa), (def.label || col).slice(0, 30));
  XLSX.writeFile(wb, `${S.config.title}_${def.label || col}_${today()}.xlsx`);   // safe-text (파일 이름)
}
const norm = s => String(s == null ? '' : s).replace(/\s+/g, '').toLowerCase();
function cellToVal(f, v) {
  if (v == null || v === '') return f.type === 'multi' ? [] : f.type === 'bool' ? false : '';
  switch (f.type) {
    case 'date': {
      if (v instanceof Date) { const d = new Date(v.getTime() - v.getTimezoneOffset() * 60000); return d.toISOString().slice(0, 10); }
      const m = String(v).match(/(\d{4})[.\-/년\s]+(\d{1,2})[.\-/월\s]+(\d{1,2})/);
      return m ? `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}` : '';
    }
    case 'team': { const t = S.config.teams.find(t => norm(t.name) === norm(v) || t.id === String(v)); return t ? t.id : ''; }
    case 'multi': return String(v).split(/[,/·\n]/).map(s => s.trim()).filter(Boolean).map(s => f.source === 'teams' ? (S.config.teams.find(t => norm(t.name) === norm(s)) || {}).id : s).filter(Boolean);
    case 'bool': return ['y', 'yes', '예', 'o', 'true', '1', '✓', 'v'].includes(norm(v));
    case 'number': return typeof v === 'number' ? v : String(v).replace(/,/g, '');
    default: return String(v);
  }
}
function importXlsx(col) {
  if (!window.XLSX) return toast('엑셀 라이브러리를 불러오지 못했습니다 (인터넷 · CDN 확인)', true);
  const inp = $('#xlsxFile');
  inp.onchange = async () => {
    const file = inp.files[0]; inp.value = '';
    if (!file) return;
    const def = colDef(col);
    const wb = XLSX.read(await file.arrayBuffer(), { cellDates: true });
    const aoa = XLSX.utils.sheet_to_json(wb.Sheets[wb.SheetNames[0]], { header: 1, defval: '' });
    // 머리글 행 찾기: 필드 이름(label 또는 key)이 가장 많이 들어 있는 행
    let hi = -1, best = 0;
    aoa.slice(0, 20).forEach((row, i) => { const c = row.filter(h => def.fields.some(f => norm(f.label) === norm(h) || norm(f.key) === norm(h))).length; if (c > best) { best = c; hi = i; } });
    if (hi < 0) return toast('머리글(필드 이름)이 있는 행을 찾지 못했습니다', true);
    const head = aoa[hi];
    const map = head.map(h => def.fields.find(f => f.type !== 'files' && (norm(f.label) === norm(h) || norm(f.key) === norm(h))));
    const unknown = head.filter((h, i) => h !== '' && !map[i]);
    const records = aoa.slice(hi + 1).filter(r => r.some(c => c !== '')).map(r => { const o = {}; map.forEach((f, i) => { if (f) o[f.key] = cellToVal(f, r[i]); }); return o; });
    const missing = def.fields.filter(f => f.required && !map.includes(f)).map(f => f.label);
    const box = openModal('엑셀 일괄 등록 — 미리보기', `
      <p>시트 <b>${esc(wb.SheetNames[0])}</b> · 머리글 ${hi + 1}행 · 등록할 행 <b>${records.length}</b>건 (기존 데이터는 그대로 두고 추가)</p>
      <p>연결된 열: ${map.filter(Boolean).map(f => `<span class="tag">${esc(f.label)}</span>`).join(' ')}</p>
      ${unknown.length ? `<p style="color:var(--warn)">건너뛰는 열: ${unknown.map(esc).join(', ')}</p>` : ''}
      ${missing.length ? `<p style="color:var(--bad)">필수 열 없음: ${missing.map(esc).join(', ')} — 등록할 수 없습니다</p>` : ''}`,
      `<button class="btn" data-x2>취소</button><button class="btn pri" id="impBtn" ${missing.length || !records.length ? 'disabled' : ''}>${records.length}건 등록</button>`);
    $('[data-x2]', box).onclick = closeModal;
    $('#impBtn').onclick = async () => {
      try { const r = await api('importRecords', { col, records }); toast(r.count + '건 등록했습니다'); hideModal(); await load(true); renderView(); }
      catch (e) { toast(e.message, true); }
    };
  };
  inp.click();
}

// ─────────── 접속 현황 · 사용 이력 ───────────
async function viewAccess(main) {
  main.innerHTML = '<div class="empty">불러오는 중…</div>';
  try {
    const r = await api('accessLog', { days: 14 });
    const rows = r.entries.slice().reverse();
    const byTeam = {};
    rows.forEach(e => byTeam[e.teamId] = (byTeam[e.teamId] || 0) + 1);
    main.innerHTML = `<div class="bar"><b>최근 14일 접속</b><span class="count">${rows.length}건</span></div>
      <div class="bar">${S.config.teams.map(t => `<span class="tag">${esc(t.name)} ${byTeam[t.id] || 0}</span>`).join(' ')}</div>
      <div class="card" style="overflow:auto"><table class="list"><thead><tr><th>시각</th><th>팀</th><th>이름</th>${isAdmin() ? '<th>IP</th><th class="hide-m">브라우저</th>' : ''}</tr></thead>
      <tbody>${rows.slice(0, 500).map(e => `<tr><td data-l="시각">${esc(fmtAt(e.at))}</td><td data-l="팀">${esc(teamName(e.teamId))}</td><td data-l="이름">${esc(e.name)}</td>${isAdmin() ? `<td data-l="IP">${esc(e.ip || '')}</td><td class="hide-m muted">${esc((e.ua || '').slice(0, 60))}</td>` : ''}</tr>`).join('')}</tbody></table></div>`;
  } catch (e) { main.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
}
const ACT_LABEL = { create: '등록', update: '수정', delete: '삭제', note: '메모', deleteNote: '메모 삭제', import: '일괄 등록', config: '설정', password: '비밀번호', login: '관리자 로그인' };
async function viewAudit(main) {
  main.innerHTML = '<div class="empty">불러오는 중…</div>';
  try {
    const r = await api('auditLog', { days: 90 });
    const rows = r.entries.slice().reverse();
    main.innerHTML = `<div class="bar"><b>데이터 사용 이력 (최근 90일)</b><span class="count">${rows.length}건</span></div>
      <div class="card" style="overflow:auto"><table class="list"><thead><tr><th>시각</th><th>사용자</th><th>구분</th><th>대상</th><th>내용</th><th class="hide-m">IP</th></tr></thead>
      <tbody>${rows.slice(0, 1000).map((e, i) => `<tr data-i="${i}"><td data-l="시각">${esc(fmtAt(e.at))}</td><td data-l="사용자">${esc(e.admin && !e.teamId ? '관리자' : teamName(e.teamId) + ' ' + e.name)}${e.admin ? ' 🔑' : ''}</td><td data-l="구분">${esc(ACT_LABEL[e.act] || e.act)}</td><td data-l="대상">${esc(((colDef(e.col) || {}).label || e.col) + (e.title ? ' · ' + e.title : ''))}</td><td data-l="내용">${esc(e.detail || '')}${e.snap ? ' <span class="tag">🔍 삭제된 내용</span>' : ''}</td><td class="hide-m muted">${esc(e.ip || '')}</td></tr>`).join('')}</tbody></table></div>`;
    $$('tbody tr', main).forEach(tr => tr.onclick = () => { const e = rows[+tr.dataset.i]; if (e.snap) openModal('삭제된 내용', `<pre style="white-space:pre-wrap">${esc(JSON.stringify(e.snap, null, 2))}</pre>`); });
  } catch (e) { main.innerHTML = `<div class="empty">${esc(e.message)}</div>`; }
}

// ─────────── 관리자 ───────────
function viewAdmin(main) {
  const teams = S.config.teams.map(t => Object.assign({}, t));
  const draw = () => {
    main.innerHTML = `
      <div class="card" style="padding:16px;margin-bottom:14px"><div class="form">
        <label>앱 제목</label><div><input type="text" id="cfgTitle" value="${esc(S.config.title)}" style="width:100%"></div></div></div>
      <div class="card" style="padding:16px;margin-bottom:14px">
        <div class="bar"><b>팀 (접속 단위)</b><span class="grow"></span><button class="btn sm" id="tAdd">＋ 팀 추가</button></div>
        <table class="list"><thead><tr><th>ID</th><th>팀 이름</th><th>본부</th><th>비밀번호</th><th></th></tr></thead><tbody>
        ${teams.map((t, i) => `<tr><td data-l="ID"><input type="text" data-i="${i}" data-k="id" value="${esc(t.id)}" ${t.locked !== undefined ? 'readonly' : ''} style="width:90px"></td>
          <td data-l="팀 이름"><input type="text" data-i="${i}" data-k="name" value="${esc(t.name)}"></td><td data-l="본부"><input type="text" data-i="${i}" data-k="div" value="${esc(t.div)}"></td>
          <td data-l="비밀번호">${t.locked !== undefined ? `${t.locked ? '🔒 설정됨' : '<span class="muted">없음</span>'} <button class="btn sm" data-pw="${esc(t.id)}">변경</button>` : '<span class="muted">저장 후 설정</span>'}</td>
          <td data-l=""><button class="btn sm bad" data-del="${i}">삭제</button></td></tr>`).join('')}
        </tbody></table>
        <p class="muted">팀 ID 는 저장 후 바꾸지 마세요 (기존 데이터가 ID 로 연결됨). 비밀번호를 바꾸면 그 팀 PC 들의 자동 접속이 풀립니다.</p>
      </div>
      <div class="bar"><button class="btn pri" id="cfgSave">💾 설정 저장</button><span class="grow"></span>
        <button class="btn" id="bkBtn">⬇ 전체 데이터 백업(JSON)</button><button class="btn bad" id="admOut">관리자 PC 저장 해제</button></div>`;
    $$('input[data-i]', main).forEach(inp => inp.oninput = () => { teams[+inp.dataset.i][inp.dataset.k] = inp.value; });
    $('#tAdd').onclick = () => { teams.push({ id: '', name: '', div: '' }); draw(); };
    $$('[data-del]', main).forEach(b => b.onclick = () => { if (confirm('팀을 삭제하면 그 팀으로 등록된 항목의 등록팀이 비게 됩니다. 계속할까요?')) { teams.splice(+b.dataset.del, 1); draw(); } });
    $$('[data-pw]', main).forEach(b => b.onclick = async () => {
      const pw = prompt('새 비밀번호 (4자 이상, 비우면 비밀번호 해제)');
      if (pw === null) return;
      try { await api('setTeamPassword', { teamId: b.dataset.pw, password: pw }); toast('저장했습니다'); await load(true); viewAdmin(main); }
      catch (e) { toast(e.message, true); }
    });
    $('#cfgSave').onclick = async () => {
      try { await api('saveConfig', { title: $('#cfgTitle').value, teams }); toast('설정을 저장했습니다'); await load(true); renderShell(); viewAdmin(main); }
      catch (e) { toast(e.message, true); }
    };
    $('#bkBtn').onclick = () => {
      const blob = new Blob([JSON.stringify({ exportedAt: new Date().toISOString(), config: S.config, data: S.data }, null, 2)], { type: 'application/json' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `${S.app.slug || 'app'}_backup_${today()}.json`; a.click();
    };
    $('#admOut').onclick = () => { lsSet('adminRem', null); ssSet('admin', null); S.adminToken = ''; S.mode = 'team'; toast('관리자 PC 저장을 해제했습니다'); renderShell(); renderView(); };
  };
  draw();
}

// ─────────── 접속자 확인 ───────────
function gate() {
  const saved = lsGet('saved') || {};
  const box = openModal('접속자 확인', `
    <div class="form">
      <label>팀</label><div><select id="gTeam">${S.config.teams.map(t => `<option value="${esc(t.id)}" ${t.id === saved.teamId ? 'selected' : ''}>${esc(t.div ? t.div + ' · ' : '')}${esc(t.name)}${t.locked ? ' 🔒' : ''}</option>`).join('')}</select></div>
      <label>이름</label><div><input type="text" id="gName" value="${esc(saved.name || '')}" maxlength="20"></div>
      <label>비밀번호</label><div><input type="password" id="gPw" placeholder="팀 비밀번호가 설정된 경우"></div>
    </div>
    <p class="muted">입력한 정보는 이 PC 브라우저에 저장되어 다음부터 자동으로 접속합니다.</p>`,
    `<button class="btn" id="gAdmin">🔑 관리자 접속</button><button class="btn" id="gView">둘러보기</button><span style="flex:1"></span><button class="btn pri" id="gOk">접속</button>`);
  $('[data-x]', box).onclick = () => { closeModal(); };
  $('#gOk').onclick = async () => {
    try {
      const r = await api('login', { teamId: $('#gTeam').value, name: $('#gName').value, password: $('#gPw').value }, { noGate: true });
      setMe(r);
      hideModal(); renderShell(); renderView();
    } catch (e) { toast(e.message, true); }
  };
  $('#gView').onclick = closeModal;
  $('#gAdmin').onclick = () => { hideModal(); adminLogin(); };
}
function setMe(r) {
  S.me = { teamId: r.me.teamId, name: r.me.name, token: r.token };
  ssSet('me', S.me);
  lsSet('saved', { teamId: r.me.teamId, name: r.me.name, remember: r.remember });
}
function adminLogin() {
  if (!S.adminReady) return toast('관리자 비밀번호가 설정되지 않았습니다 (set_admin_password.py)', true);
  const box = openModal('관리자 접속', `<div class="form"><label>비밀번호</label><div><input type="password" id="aPw"></div>
    <label></label><div><label><input type="checkbox" id="aRem" checked> 이 PC를 관리자 PC로 저장 (90일)</label></div></div>`,
    `<button class="btn" data-x2>취소</button><button class="btn pri" id="aOk">접속</button>`);
  $('[data-x2]', box).onclick = closeModal;
  $('#aPw').focus();
  $('#aPw').onkeydown = e => { if (e.key === 'Enter') $('#aOk').click(); };
  $('#aOk').onclick = async () => {
    try {
      const r = await api('login', { role: 'admin', password: $('#aPw').value }, { noGate: true });
      S.adminToken = r.token; S.mode = 'admin';
      ssSet('admin', r.token); ssSet('mode', 'admin');
      lsSet('adminRem', $('#aRem').checked ? r.remember : null);
      hideModal(); renderShell(); renderView();
    } catch (e) { toast(e.message, true); }
  };
}
async function autoLogin() {
  S.me = ssGet('me');
  S.adminToken = ssGet('admin') || '';
  S.mode = ssGet('mode') || (S.adminToken ? 'admin' : 'team');
  const ar = lsGet('adminRem');
  if (!S.adminToken && ar) {
    try { const r = await api('login', { role: 'admin', remember: ar }, { noGate: true }); S.adminToken = r.token; S.mode = 'admin'; ssSet('admin', r.token); }
    catch (e) { lsSet('adminRem', null); }
  }
  if (!S.me) {
    const saved = lsGet('saved');
    if (saved && saved.remember) {   // 이 PC 저장 정보로 자동 접속 (브라우저 세션마다 접속 기록)
      try { setMe(await api('login', { teamId: saved.teamId, remember: saved.remember }, { noGate: true })); }
      catch (e) { saved.remember = null; lsSet('saved', saved); }
    }
  }
}

// ─────────── 시작 ───────────
async function init() {
  NS = location.pathname.replace(/[^/]*$/, '') + ':';
  $('#meChip').onclick = () => gate();
  if (!(await load())) { $('#main').innerHTML = '<div class="empty">서버에 연결할 수 없습니다. 잠시 후 새로고침하세요.</div>'; return; }
  NS = (S.app.slug || 'app') + '@' + location.pathname.replace(/[^/]*$/, '') + ':';
  if (window.mInit) mInit();   // 휴대폰 화면 판단 (app/mobile.js)
  await autoLogin();
  renderShell(); renderView();
  if (!S.me && !isAdmin()) gate();
  setInterval(async () => { if (await load(true) && !S.modal) { renderShell(); renderView(); } }, 60000);   // 1분마다 동기화
}
// 모든 app/*.js 가 VIEWS 를 등록한 뒤 시작하도록 DOMContentLoaded 에서 실행
document.addEventListener('DOMContentLoaded', init);
