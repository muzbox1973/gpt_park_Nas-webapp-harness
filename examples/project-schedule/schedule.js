'use strict';
// ══════════════════════════════════════════════════════════════
//  앱 고유 화면 예시 — 📅 일정·WBS(간트 차트 + 마일스톤) · 🗂 칸반 보드
//  · 데이터: schema.json 의 tasks 컬렉션 (project · wbs · name · kind · status · start · end · progress …)
//  · 저장은 골격의 saveRecord 액션을 그대로 사용 — 서버(app.php · dev_server.py) 수정 없음
//  · 설치: app/schedule.js 로 복사 → index.html 의 core.js · mobile.js 다음 줄에
//          <script src="app/schedule.js?v=dev"></script>
// ══════════════════════════════════════════════════════════════
(function () {
  const COL = 'tasks';
  const STATUS = ['대기', '진행', '검토', '완료'];
  const DAY = 86400000;
  let PX = 14;     // 간트 1일 폭(px) — 화면 폭에 맞춰 6~18 사이로 조정
  const ST = { proj: '', mine: false, mStatus: '진행' };

  // ─────────── 스타일 (PC 는 .sch 범위, 휴대폰은 body.mobile 범위) ───────────
  const css = `
.sch-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:12px}
.sch-ms{display:flex;gap:8px;overflow-x:auto;padding:12px;margin-bottom:12px}
.sch-ms .m{flex:none;border:1px solid var(--line);border-radius:8px;padding:8px 12px;background:#fff;min-width:170px;cursor:pointer}
.sch-ms .m b{display:block;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:220px}
.sch-ms .m span{font-size:12px;color:var(--mute)}
.sch-ms .m.done{opacity:.55}
.sch-ms .m.late{border-color:#fca5a5;background:#fef2f2}
.dday{display:inline-block;margin-left:6px;padding:0 7px;border-radius:999px;background:#eef2f7;font-size:11px;color:#374151}
.dday.soon{background:#fde68a}.dday.late{background:#fecaca;color:#991b1b}.dday.ok{background:#dcfce7;color:#166534}
.gantt{overflow:auto;max-height:calc(100vh - 260px)}
.g-row{display:flex;min-width:max-content;border-bottom:1px solid var(--line)}
.g-row.head{position:sticky;top:0;z-index:3;background:#f8f9fb}
.g-row.proj{background:#f1f5fb;font-weight:700}
.g-l{position:sticky;left:0;z-index:2;flex:none;width:470px;display:grid;grid-template-columns:44px 1fr 96px 46px;gap:6px;align-items:center;padding:6px 10px;background:inherit;border-right:1px solid var(--line);background-color:#fff;cursor:pointer}
.g-row.head .g-l,.g-row.proj .g-l{background-color:inherit}
.g-row.head .g-l{background:#f8f9fb;font-weight:600;color:#374151;cursor:default}
.g-row.proj .g-l{background:#f1f5fb}
.g-l .nm{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.g-l .c{font-size:12px;color:var(--mute);white-space:nowrap}
.g-row.phase .g-l .nm{font-weight:700}
.g-t{position:relative;flex:none;height:34px}
.g-row.head .g-t{height:46px}
.g-mon{position:absolute;top:2px;font-size:12px;font-weight:700;color:#374151;white-space:nowrap;padding-left:4px;border-left:1px solid #cbd5e1}
.g-wk{position:absolute;bottom:3px;font-size:11px;color:var(--mute);padding-left:3px}
.g-bar{position:absolute;top:9px;height:16px;border-radius:4px;background:#bfdbfe;overflow:hidden;cursor:pointer}
.g-bar i{position:absolute;left:0;top:0;bottom:0;background:#3b82f6}
.g-bar.s-완료{background:#bbf7d0}.g-bar.s-완료 i{background:#16a34a}
.g-bar.s-검토{background:#fde68a}.g-bar.s-검토 i{background:#d97706}
.g-bar.s-대기{background:#e5e7eb}.g-bar.s-대기 i{background:#9ca3af}
.g-bar.late{outline:2px solid #ef4444}
.g-sum{position:absolute;top:13px;height:8px;background:#334155;border-radius:2px}
.g-sum:before,.g-sum:after{content:'';position:absolute;bottom:-5px;border:5px solid transparent;border-top-color:#334155}
.g-sum:before{left:-1px}.g-sum:after{right:-1px}
.g-ms{position:absolute;top:10px;width:14px;height:14px;transform:rotate(45deg);background:#7c3aed;cursor:pointer}
.g-ms.done{background:#16a34a}
.g-msl{position:absolute;top:8px;font-size:12px;color:#5b21b6;white-space:nowrap;font-weight:600}
.g-today{position:absolute;top:0;bottom:0;width:2px;background:#ef4444;z-index:1;pointer-events:none}
.g-legend{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--mute)}
.g-legend span:before{content:'';display:inline-block;width:12px;height:10px;border-radius:2px;margin-right:4px;vertical-align:-1px;background:var(--c)}
.kb{display:grid;grid-template-columns:repeat(4,minmax(240px,1fr));gap:12px;align-items:start}
.kb-col{background:#eef1f5;border-radius:10px;padding:10px;min-height:300px}
.kb-col.over{outline:2px dashed var(--brand-2);background:#e6eef8}
.kb-col h3{margin:0 0 8px;font-size:14px;display:flex;align-items:center;gap:6px}
.kb-col h3 em{font-style:normal;font-size:12px;color:var(--mute);font-weight:400}
.kb-col h3:before{content:'';width:10px;height:10px;border-radius:50%;background:var(--c)}
.kb-card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:10px;margin-bottom:8px;box-shadow:0 1px 2px rgba(0,0,0,.04);cursor:grab}
.kb-card.ms{border-left:4px solid #7c3aed}
.kb-card .t{font-weight:700;font-size:14px;margin:3px 0}
.kb-card .p{font-size:11px;color:var(--brand);background:#eaf1fb;border-radius:999px;padding:1px 8px;display:inline-block}
.kb-card .w{font-size:11px;color:var(--mute);margin-left:4px}
.kb-card .m{font-size:12px;color:var(--mute);display:flex;justify-content:space-between;gap:6px;margin-top:6px}
.kb-card .m .late{color:var(--bad);font-weight:700}
.kb-card .pg{height:5px;background:#e5e7eb;border-radius:3px;margin-top:7px;overflow:hidden}
.kb-card .pg i{display:block;height:100%;background:#3b82f6}
.kb-card.s-완료 .pg i{background:#16a34a}.kb-card.s-검토 .pg i{background:#d97706}
.kb-card .pr{font-size:11px;color:#b91c1c;font-weight:700;margin-left:4px}
body.mobile .sch-m-seg{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-bottom:10px}
body.mobile .sch-m-seg button{min-height:44px;border:1px solid var(--line);border-radius:10px;background:#fff;font-size:14px}
body.mobile .sch-m-seg button.on{background:var(--brand);border-color:var(--brand);color:#fff;font-weight:700}
body.mobile .sch-m-ph{margin:14px 2px 6px;font-weight:800;font-size:15px}
body.mobile .sch-m-row{background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin-bottom:6px}
body.mobile .sch-m-row .h{display:flex;gap:8px;align-items:baseline}
body.mobile .sch-m-row .h b{flex:1;font-size:15px}
body.mobile .sch-m-row .d{font-size:12px;color:var(--mute)}
body.mobile .sch-m-tr{position:relative;height:10px;background:#f1f5f9;border-radius:5px;margin-top:8px}
body.mobile .sch-m-tr .b{position:absolute;top:0;bottom:0;border-radius:5px;background:#93c5fd;overflow:hidden}
body.mobile .sch-m-tr .b i{position:absolute;left:0;top:0;bottom:0;background:#2563eb}
body.mobile .sch-m-tr .b.s-완료 i{background:#16a34a}body.mobile .sch-m-tr .b.s-완료{background:#bbf7d0}
body.mobile .sch-m-tr .b.s-대기{background:#e5e7eb}
body.mobile .sch-m-tr .b.s-검토{background:#fde68a}body.mobile .sch-m-tr .b.s-검토 i{background:#d97706}
body.mobile .sch-m-tr .td{position:absolute;top:-4px;bottom:-4px;width:2px;background:#ef4444}
body.mobile .sch-m-tr .dm{position:absolute;top:-2px;width:12px;height:12px;margin-left:-6px;transform:rotate(45deg);background:#7c3aed}
body.mobile .sch-m-ms{display:flex;gap:8px;overflow-x:auto;padding-bottom:4px;margin-bottom:6px}
body.mobile .sch-m-ms .m{flex:none;background:#fff;border:1px solid var(--line);border-radius:10px;padding:10px 12px;min-height:44px}
body.mobile .sch-m-ms .m b{display:block;font-size:14px}
body.mobile .sch-m-ms .m span{font-size:12px;color:var(--mute)}
`;
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);   // safe-text (고정 CSS)

  // ─────────── 공통 ───────────
  const d2n = s => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ''); return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) / DAY : null; };
  const n2s = n => new Date(n * DAY).toISOString().slice(0, 10);
  const todayN = () => d2n(today());
  const md = s => s ? s.slice(5).replace('-', '/') : '';
  const wbsKey = w => String(w || '').split('.').map(x => String(+x || 0).padStart(4, '0')).join('.');
  const depth = w => String(w || '').split('.').length - 1;
  const fld = k => colDef(COL).fields.find(f => f.key === k) || {};
  const projects = () => fld('project').options || [];
  const isLate = r => r.status !== '완료' && d2n(r.end) != null && d2n(r.end) < todayN();
  function dday(r) {
    const e = d2n(r.end); if (e == null) return '';
    if (r.status === '완료') return '<span class="dday ok">완료</span>';
    const n = e - todayN();
    return `<span class="dday ${n < 0 ? 'late' : n <= 7 ? 'soon' : ''}">${n === 0 ? 'D-DAY' : n > 0 ? 'D-' + n : 'D+' + (-n)}</span>`;
  }
  function rows() {
    let rs = (S.data[COL] || []).slice();
    if (ST.proj) rs = rs.filter(r => r.project === ST.proj);
    if (ST.mine && S.me) rs = rs.filter(r => r.teamId === S.me.teamId);
    return rs;
  }
  const projSelect = () => `<select id="schP"><option value="">프로젝트 전체</option>${projects().map(p => `<option ${p === ST.proj ? 'selected' : ''}>${esc(p)}</option>`).join('')}</select>`;
  function bindTop(main, again) {
    const p = $('#schP', main); if (p) p.onchange = () => { ST.proj = p.value; again(main); };
    const m = $('#schMine', main); if (m) m.onchange = () => { ST.mine = m.checked; again(main); };
    $$('[data-id]', main).forEach(el => el.addEventListener('click', e => { e.stopPropagation(); openDetail(COL, el.dataset.id); }));
  }
  function milestones(rs) {
    return rs.filter(r => r.kind === '마일스톤').sort((a, b) => (a.end || '').localeCompare(b.end || ''));
  }

  // ─────────── 📅 일정·WBS (간트) ───────────
  function gantt(main) {
    const rs = rows();
    const ms = milestones(rs);
    let lo = Infinity, hi = -Infinity;
    rs.forEach(r => { const s = d2n(r.start) ?? d2n(r.end), e = d2n(r.end); if (s != null) lo = Math.min(lo, s); if (e != null) hi = Math.max(hi, e); });
    if (!isFinite(lo)) { lo = todayN() - 14; hi = todayN() + 60; }
    lo -= ((new Date(lo * DAY).getUTCDay() + 6) % 7) + 7;   // 월요일부터, 1주 여유
    hi += 14;
    PX = Math.max(6, Math.min(18, Math.floor((Math.min(main.clientWidth || 1200, 1400) - 510) / (hi - lo + 1))));
    const W = (hi - lo + 1) * PX, x = n => (n - lo) * PX, tn = todayN();
    let head = '';
    for (let n = lo; n <= hi; n++) {
      const dt = new Date(n * DAY);
      if (dt.getUTCDate() === 1 || (n === lo && dt.getUTCDate() < 20)) head += `<div class="g-mon" style="left:${x(n)}px">${dt.getUTCFullYear()}.${String(dt.getUTCMonth() + 1).padStart(2, '0')}</div>`;
      if (dt.getUTCDay() === 1) head += `<div class="g-wk" style="left:${x(n)}px">${dt.getUTCDate()}</div>`;
    }
    const grid = `background-image:repeating-linear-gradient(90deg,transparent 0,transparent ${7 * PX - 1}px,#eef0f3 ${7 * PX - 1}px,#eef0f3 ${7 * PX}px);background-position:0 0;width:${W}px`;
    const today = tn >= lo && tn <= hi ? `<div class="g-today" style="left:${x(tn)}px"></div>` : '';
    const groups = (ST.proj ? [ST.proj] : projects()).map(p => [p, rs.filter(r => r.project === p).sort((a, b) => wbsKey(a.wbs).localeCompare(wbsKey(b.wbs)))]).filter(g => g[1].length);
    const line = r => {
      const s = d2n(r.start) ?? d2n(r.end), e = d2n(r.end) ?? s;
      let bar = '';
      if (r.kind === '마일스톤') bar = `<div class="g-ms ${r.status === '완료' ? 'done' : ''}" data-id="${esc(r.id)}" style="left:${x(e) + PX / 2 - 7}px" title="${esc(r.name)}"></div><div class="g-msl" style="left:${x(e) + PX + 6}px">${esc(r.name)} ${esc(md(r.end))}</div>`;
      else if (r.kind === '단계') bar = `<div class="g-sum" style="left:${x(s)}px;width:${(e - s + 1) * PX}px"></div>`;
      else bar = `<div class="g-bar s-${esc(r.status)} ${isLate(r) ? 'late' : ''}" data-id="${esc(r.id)}" style="left:${x(s)}px;width:${Math.max(PX, (e - s + 1) * PX)}px" title="${esc(r.name)} ${esc(r.start)} ~ ${esc(r.end)}"><i style="width:${Math.max(0, Math.min(100, +r.progress || 0))}%"></i></div>`;
      return `<div class="g-row ${r.kind === '단계' ? 'phase' : ''}"><div class="g-l" data-id="${esc(r.id)}">
        <span class="c">${esc(r.wbs)}</span><span class="nm" style="padding-left:${depth(r.wbs) * 14}px">${r.kind === '마일스톤' ? '◆ ' : ''}${esc(r.name)}</span>
        <span class="c">${esc(r.owner || teamName(r.teamId))}</span><span class="c">${r.kind === '마일스톤' ? '' : esc((+r.progress || 0) + '%')}</span></div>
        <div class="g-t" style="${grid}">${today}${bar}</div></div>`;
    };
    main.innerHTML = `<div class="sch">
      <div class="sch-bar">${projSelect()}
        ${S.me ? `<label class="muted"><input type="checkbox" id="schMine" ${ST.mine ? 'checked' : ''}> 내 팀만</label>` : ''}
        <span class="count">작업 ${rs.filter(r => r.kind === '작업').length} · 마일스톤 ${ms.length} · 지연 ${rs.filter(isLate).length}</span>
        <span class="grow"></span>
        <span class="g-legend"><span style="--c:#9ca3af">대기</span><span style="--c:#3b82f6">진행</span><span style="--c:#d97706">검토</span><span style="--c:#16a34a">완료</span><span style="--c:#7c3aed">◆ 마일스톤</span><span style="--c:#ef4444">오늘</span></span>
      </div>
      <div class="card sch-ms">${ms.length ? ms.map(m => `<div class="m ${m.status === '완료' ? 'done' : ''} ${isLate(m) ? 'late' : ''}" data-id="${esc(m.id)}"><b>◆ ${esc(m.name)}</b><span>${esc(m.project)} · ${esc(md(m.end))}</span>${dday(m)}</div>`).join('') : '<span class="muted">마일스톤이 없습니다</span>'}</div>
      <div class="card gantt">
        <div class="g-row head"><div class="g-l"><span>WBS</span><span>작업명</span><span>담당</span><span>진척</span></div><div class="g-t" style="width:${W}px">${head}${today}</div></div>
        ${groups.map(([p, list]) => `<div class="g-row proj"><div class="g-l"><span></span><span class="nm">📁 ${esc(p)}</span><span></span><span></span></div><div class="g-t" style="${grid};height:30px">${today}</div></div>${list.map(line).join('')}`).join('') || '<div class="empty">작업이 없습니다</div>'}
      </div></div>`;
    bindTop(main, gantt);
    const g = $('.gantt', main); if (g && tn >= lo && x(tn) + 470 > g.clientWidth - 80) g.scrollLeft = Math.max(0, x(tn) - 520);   // 오늘이 화면 밖일 때만 오늘 근처로
  }
  function ganttMobile(main) {
    const rs = rows();
    const ms = milestones(rs).filter(m => m.status !== '완료').slice(0, 6);
    const groups = (ST.proj ? [ST.proj] : projects()).map(p => [p, rs.filter(r => r.project === p).sort((a, b) => wbsKey(a.wbs).localeCompare(wbsKey(b.wbs)))]).filter(g => g[1].length);
    const tn = todayN();
    main.innerHTML = `<div class="sch-bar">${projSelect()}</div>
      <div class="m-h">다가오는 마일스톤</div>
      <div class="sch-m-ms">${ms.map(m => `<div class="m" data-id="${esc(m.id)}"><b>◆ ${esc(m.name)}</b><span>${esc(m.project)} · ${esc(md(m.end))}</span>${dday(m)}</div>`).join('') || '<span class="muted">예정된 마일스톤이 없습니다</span>'}</div>
      ${groups.map(([p, list]) => {
        let lo = Infinity, hi = -Infinity;
        list.forEach(r => { const s = d2n(r.start) ?? d2n(r.end), e = d2n(r.end); if (s != null) lo = Math.min(lo, s); if (e != null) hi = Math.max(hi, e); });
        const span = Math.max(1, hi - lo + 1), pc = n => ((n - lo) / span * 100).toFixed(2);
        return `<div class="sch-m-ph">📁 ${esc(p)} <span class="muted" style="font-weight:400;font-size:12px">${esc(md(n2s(lo)))} ~ ${esc(md(n2s(hi)))}</span></div>` + list.filter(r => r.kind !== '단계').map(r => {
          const s = d2n(r.start) ?? d2n(r.end), e = d2n(r.end) ?? s;
          const bar = r.kind === '마일스톤' ? `<i class="dm" style="left:${pc(e)}%;${r.status === '완료' ? 'background:#16a34a' : ''}"></i>` : `<span class="b s-${esc(r.status)}" style="left:${pc(s)}%;width:${((e - s + 1) / span * 100).toFixed(2)}%"><i style="width:${Math.max(0, Math.min(100, +r.progress || 0))}%"></i></span>`;
          return `<div class="sch-m-row" data-id="${esc(r.id)}"><div class="h"><b>${r.kind === '마일스톤' ? '◆ ' : ''}${esc(r.name)}</b>${dday(r)}</div>
            <div class="d">${esc(r.wbs)} · ${esc(r.owner || teamName(r.teamId))} · ${esc(md(r.start))} ~ ${esc(md(r.end))}${r.kind === '마일스톤' ? '' : ' · ' + esc((+r.progress || 0) + '%')}</div>
            <div class="sch-m-tr">${bar}${tn >= lo && tn <= hi ? `<span class="td" style="left:${pc(tn)}%"></span>` : ''}</div></div>`;
        }).join('');
      }).join('') || '<div class="empty">작업이 없습니다</div>'}`;
    bindTop(main, ganttMobile);
  }

  // ─────────── 🗂 칸반 ───────────
  const COLOR = { 대기: '#9ca3af', 진행: '#3b82f6', 검토: '#d97706', 완료: '#16a34a' };
  function card(r) {
    const late = isLate(r);
    return `<div class="kb-card s-${esc(r.status)} ${r.kind === '마일스톤' ? 'ms' : ''}" draggable="${canWrite() ? 'true' : 'false'}" data-id="${esc(r.id)}">
      <span class="p">${esc(r.project)}</span><span class="w">${esc(r.wbs)}</span>${r.priority === '긴급' ? '<span class="pr">긴급</span>' : ''}
      <div class="t">${r.kind === '마일스톤' ? '◆ ' : ''}${esc(r.name)}</div>
      <div class="m"><span>${esc(teamName(r.teamId))} · ${esc(r.owner || '')}</span><span class="${late ? 'late' : ''}">~${esc(md(r.end))}${late ? ' 지연' : ''}</span></div>
      ${r.kind === '마일스톤' ? '' : `<div class="pg"><i style="width:${Math.max(0, Math.min(100, +r.progress || 0))}%"></i></div>`}</div>`;
  }
  const kbRows = () => rows().filter(r => r.kind !== '단계').sort((a, b) => (a.end || '').localeCompare(b.end || ''));
  async function move(id, status) {
    const r = (S.data[COL] || []).find(x => x.id === id);
    if (!r || r.status === status) return;
    const rec = Object.assign({}, r, { status });
    if (status === '완료') rec.progress = 100;
    try { await api('saveRecord', { col: COL, record: rec, baseUpdatedAt: r.updatedAt }); toast(`'${r.name}' → ${status}`); await load(true); renderView(); }   // safe-text (toast 는 textContent)
    catch (e) { toast(e.message, true); }
  }
  function kanban(main) {
    const rs = kbRows();
    main.innerHTML = `<div class="sch">
      <div class="sch-bar">${projSelect()}
        ${S.me ? `<label class="muted"><input type="checkbox" id="schMine" ${ST.mine ? 'checked' : ''}> 내 팀만</label>` : ''}
        <span class="count">${rs.length}건 · 카드를 끌어 다른 열에 놓으면 상태가 바뀝니다 (등록팀 · 관리자)</span></div>
      <div class="kb">${STATUS.map(s => { const list = rs.filter(r => r.status === s); return `<div class="kb-col" data-s="${esc(s)}"><h3 style="--c:${COLOR[s]}">${esc(s)} <em>${list.length}</em></h3>${list.map(card).join('')}</div>`; }).join('')}</div></div>`;
    bindTop(main, kanban);
    $$('.kb-card', main).forEach(c => c.addEventListener('dragstart', e => { e.dataTransfer.setData('text/plain', c.dataset.id); }));
    $$('.kb-col', main).forEach(col => {
      col.addEventListener('dragover', e => { e.preventDefault(); col.classList.add('over'); });
      col.addEventListener('dragleave', () => col.classList.remove('over'));
      col.addEventListener('drop', e => { e.preventDefault(); col.classList.remove('over'); move(e.dataTransfer.getData('text/plain'), col.dataset.s); });
    });
  }
  function kanbanMobile(main) {
    const rs = kbRows();
    const list = rs.filter(r => r.status === ST.mStatus);
    main.innerHTML = `<div class="sch-bar">${projSelect()}</div>
      <div class="sch-m-seg">${STATUS.map(s => `<button data-ms="${esc(s)}" class="${s === ST.mStatus ? 'on' : ''}">${esc(s)} ${rs.filter(r => r.status === s).length}</button>`).join('')}</div>
      <div class="m-cards">${list.map(r => `<div class="m-card" data-id="${esc(r.id)}">
        <div class="m-ttl">${r.kind === '마일스톤' ? '◆ ' : ''}${esc(r.name)} ${dday(r)}</div>
        <div class="m-chips"><i>${esc(r.project)}</i><i>${esc(r.wbs)}</i>${r.priority !== '보통' ? `<i>${esc(r.priority)}</i>` : ''}</div>
        <div class="m-meta">${esc(teamName(r.teamId))} · ${esc(r.owner || '')} · ~${esc(md(r.end))}${r.kind === '마일스톤' ? '' : ' · ' + esc((+r.progress || 0) + '%')}</div></div>`).join('') || '<div class="empty">해당 상태의 작업이 없습니다</div>'}</div>`;
    bindTop(main, kanbanMobile);
    $$('[data-ms]', main).forEach(b => b.onclick = () => { ST.mStatus = b.dataset.ms; kanbanMobile(main); });
  }

  VIEWS.gantt = { label: '📅 일정', admin: false, render: gantt };
  VIEWS.gantt.mobile = ganttMobile;
  VIEWS.kanban = { label: '🗂 칸반', admin: false, render: kanban };
  VIEWS.kanban.mobile = kanbanMobile;
})();
