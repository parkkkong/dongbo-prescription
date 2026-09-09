'use strict';
/* 東寶適方 — 프론트엔드 로직 (바닐라, 빌드 없음)
 *
 * 보안: 데이터 출처는 로컬 읽기전용 SQLite(동의보감 한문 코퍼스)로 사용자 입력이
 * 저장되지 않는다. 그럼에도 DOM 에 들어가는 모든 동적 문자열은 esc() 로
 * <>&" 를 이스케이프한 뒤에만 innerHTML 에 대입한다(숫자·상수 제외). */

const $  = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const el = (tag, cls, txt) => { const n = document.createElement(tag); if (cls) n.className = cls; if (txt != null) n.textContent = txt; return n; };
const esc = s => (s == null ? '' : String(s)).replace(/[&<>"]/g, c => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;' }[c]));

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error(path + ' → ' + r.status);
  return r.json();
}
const post = (path, body) => api(path, {
  method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body),
});

const S = {
  view: 'search',
  mode: 'symptoms',        // symptoms | herbs | name
  chips: [],
  selId: null,
  browse: null,            // {mun, jeung} 트리 브라우징 상태
};

/* ================= 부팅 ================= */
document.addEventListener('DOMContentLoaded', () => {
  wireNav();
  wireSearch();
  wireHerbs();
  initWonmun();
  loadCorpus();
  loadTree();
  bootFromUrl();
});

/* URL 딥링크: ?symptoms=A,B / ?herbs=A,B / ?name=X / ?p=<id> / ?herb=<token> / ?view=stats */
function bootFromUrl() {
  const u = new URLSearchParams(location.search);
  const go = v => $(`.view[data-view="${v}"]`).click();
  if (u.get('wm')) setTimeout(() => openWonmun(+u.get('wm'), u.get('wmname') || ''), 200);
  if (u.get('view') === 'stats') return go('stats');
  if (u.get('herb')) { go('herbs'); return showHerb(u.get('herb')); }
  if (u.get('p')) return openDetail(u.get('p'));
  for (const [mode, key] of [['symptoms', 'symptoms'], ['herbs', 'herbs'], ['name', 'name']]) {
    const raw = u.get(key);
    if (raw == null) continue;
    $(`.seg-b[data-mode="${mode}"]`).click();
    S.chips = raw.split(',').map(x => x.trim()).filter(Boolean);
    renderChips();
    setTimeout(runSearch, 60);
    return;
  }
}

async function loadCorpus() {
  try {
    const s = await api('/api/stats');
    $('#corpusPill').innerHTML =
      `CORPUS <b>${s.prescriptions.toLocaleString()}</b> 처방 · ${s.herb_vocab} 약재 · ${s.symptom_vocab} 병증`;
  } catch { $('#corpusPill').textContent = 'CORPUS ····'; }
}

/* ================= 상단 뷰 전환 ================= */
function wireNav() {
  $('#viewnav').addEventListener('click', e => {
    const b = e.target.closest('.view'); if (!b) return;
    S.view = b.dataset.view;
    $$('.view').forEach(v => v.classList.toggle('is-active', v === b));
    $$('.pane').forEach(p => p.classList.toggle('is-active', p.dataset.pane === S.view));
    if (S.view === 'stats') loadStats();
  });
}

/* ================= 트리 ================= */
async function loadTree() {
  let tree;
  try { tree = await api('/api/tree'); }
  catch { $('#tree').innerHTML = '<div class="empty">트리 로드 실패 — 서버/DB 확인</div>'; return; }
  const root = el('div');
  tree.forEach(py => root.appendChild(treeNode(py, 0)));   // 3단계 전부 즉시 생성
  $('#tree').innerHTML = '';
  $('#tree').appendChild(root);
  $('#treeFilter').addEventListener('input', debounce(e => filterTree(root, e.target.value.trim()), 110));
}

function treeNode(item, level) {
  const node = el('div', 'tnode');
  node.dataset.label = item.name;
  node.dataset.ko = item.name_ko || '';
  const children = item.jeungs || item.muns || null;
  const hasKids = Array.isArray(children) && children.length > 0;

  const row = el('div', `trow t-l${level}`);
  const tw = el('span', 'tw', hasKids ? '▸' : '·');
  const lab = el('span', 'tlabel', item.name);
  const cnt = el('span', 'tcount', item.count);
  row.append(tw, lab, cnt);
  node.appendChild(row);

  if (hasKids) {
    const kids = el('div', 'tchildren');
    children.forEach(c => kids.appendChild(treeNode(c, level + 1)));
    node.appendChild(kids);
  }

  row.addEventListener('click', () => {
    if (hasKids) {
      const open = node.classList.toggle('is-open');
      tw.textContent = open ? '▾' : '▸';
    }
    if (level >= 1) {
      $$('.trow').forEach(r => r.classList.remove('is-sel'));
      row.classList.add('is-sel');
      const mun = level === 1 ? item.name : node.parentElement.closest('.tnode').dataset.label;
      const jeung = level === 2 ? item.name : '';
      browseSection(mun, jeung);
    }
  });
  return node;
}

function _glyph(n) {
  const tw = n.querySelector(':scope > .trow > .tw');
  if (tw) tw.textContent = n.querySelector(':scope > .tchildren')
    ? (n.classList.contains('is-open') ? '▾' : '▸') : '·';
}

function filterTree(root, q) {
  q = q.toLowerCase();
  const all = $$('.tnode', root);
  if (!q) {
    all.forEach(n => { n.style.display = ''; n.classList.remove('is-open'); _glyph(n); });
    return;
  }
  all.forEach(n => (n.style.display = 'none'));
  all.forEach(n => {
    if (!((n.dataset.label + ' ' + n.dataset.ko).toLowerCase().includes(q))) return;
    n.style.display = '';
    n.classList.add('is-open'); _glyph(n);
    $$('.tnode', n).forEach(d => (d.style.display = ''));      // 매치 노드의 하위도 노출
    let p = n.parentElement.closest('.tnode');                 // 조상 노출 + 펼침
    while (p) { p.style.display = ''; p.classList.add('is-open'); _glyph(p); p = p.parentElement.closest('.tnode'); }
  });
}

async function browseSection(mun, jeung) {
  S.browse = { mun, jeung };
  if (S.view !== 'search') $('.view[data-view="search"]').click();
  setCrumbs([['門', mun, 'cyan'], jeung ? ['證', jeung] : null, ['MODE', 'BROWSE']]);
  $('#resHead').textContent = `${mun}${jeung ? ' ː ' + jeung : ''}`;
  $('#resList').innerHTML = '<div class="empty">LOADING…</div>';
  const q = new URLSearchParams({ mun, jeung, limit: '300' });
  const data = await api('/api/prescriptions?' + q);
  renderResults(data.items.map(x => ({ ...x, score: null })), `${data.total}건`);
}

/* ================= 검색 ================= */
function wireSearch() {
  const seg = $('#searchMode');
  seg.addEventListener('click', e => {
    const b = e.target.closest('.seg-b'); if (!b) return;
    S.mode = b.dataset.mode;
    $$('.seg-b', seg).forEach(x => x.classList.toggle('is-active', x === b));
    S.chips = [];
    renderChips();
    $('#qinput').placeholder = S.mode === 'name' ? '처방명 입력 후 Enter…' : '한자·한글 입력 후 Enter…';
    $('#qinput').focus();
  });

  const input = $('#qinput');
  input.addEventListener('keydown', e => {
    if (e.isComposing || e.keyCode === 229) return;   // 한글/한자 조합 중이면 무시
    if (e.key === 'Enter') {
      e.preventDefault();
      const cur = $('#ac .ac-item.is-cur');
      if (cur) { pickAc(cur); return; }        // 화살표로 고른 항목 → pickAc
      hideAc();
      if (S.mode === 'name') { runSearch(); return; }   // 처방명: 입력값 그대로 검색
      if (input.value.trim()) addChip(input.value.trim());
      input.value = '';
      runSearch();                              // 병증·약재: 칩 추가 후 바로 검색
    } else if (e.key === 'Backspace' && !input.value && S.chips.length) {
      S.chips.pop(); renderChips();
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault(); moveAc(e.key === 'ArrowDown' ? 1 : -1);
    } else if (e.key === 'Escape') hideAc();
  });
  input.addEventListener('input', debounce(() => acSuggest(input.value.trim(), acKind()), 130));
  input.addEventListener('blur', () => setTimeout(hideAc, 150));

  $('#runBtn').addEventListener('click', runSearch);
  $('#chips').addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    S.chips.splice(+b.dataset.i, 1); renderChips();
  });
}

const acKind = () => (S.mode === 'herbs' ? 'herb' : S.mode === 'name' ? 'prescription' : 'symptom');

function addChip(v) { v = v.trim(); if (v && !S.chips.includes(v)) { S.chips.push(v); renderChips(); } }
function renderChips() {
  $('#chips').innerHTML = S.chips.map((c, i) =>
    `<span class="qchip">${esc(c)}<button data-i="${i}" title="제거">×</button></span>`).join('');
}

async function acSuggest(q, kind) {
  if (!q) return hideAc();
  let rows;
  try { rows = await api(`/api/suggest?kind=${kind}&q=${encodeURIComponent(q)}`); }
  catch { return hideAc(); }
  const box = $('#ac');
  if (!rows.length) return hideAc();
  box.innerHTML = rows.map(r => {
    if (kind === 'herb')
      return `<div class="ac-item" data-v="${esc(r.value)}"><span class="a-ko">${esc(r.name_ko)}</span><span class="a-hj">${esc(r.hanja || '')}</span><span class="a-x">${esc(r.extra || '')} · ${r.n}</span></div>`;
    if (kind === 'prescription')
      return `<div class="ac-item" data-v="${esc(r.value)}" data-name="${esc(r.name_ko)}"><span class="a-ko">${esc(r.name_ko)}</span><span class="a-hj">${esc(r.name_hanja || '')}</span><span class="a-x">${esc(r.mun)} ː ${esc(r.jeung)}</span></div>`;
    return `<div class="ac-item" data-v="${esc(r.value)}"><span class="a-ko">${esc(r.value)}</span><span class="a-hj">${esc(r.surface || '')}</span><span class="a-x">${r.n}</span></div>`;
  }).join('');
  box.hidden = false;
  const items = $$('.ac-item', box);
  if (items[0]) items[0].classList.add('is-cur');   // 첫 항목 자동 선택 → Enter 바로 가능
  items.forEach(it => {
    const go = ev => { ev.preventDefault(); pickAc(it); };
    it.addEventListener('mousedown', go);
    it.addEventListener('click', go);
    it.addEventListener('mousemove', () => {         // 마우스 올린 항목을 현재 선택으로
      items.forEach(x => x.classList.remove('is-cur'));
      it.classList.add('is-cur');
    });
  });
}
function hideAc() { const b = $('#ac'); b.hidden = true; b.innerHTML = ''; }
function moveAc(d) {
  const items = $$('#ac .ac-item'); if (!items.length) return;
  let i = items.findIndex(x => x.classList.contains('is-cur'));
  items.forEach(x => x.classList.remove('is-cur'));
  i = (i + d + items.length) % items.length;
  items[i].classList.add('is-cur');
  try { items[i].scrollIntoView({ block: 'nearest' }); } catch {}
}
function pickAc(it) {
  $('#qinput').value = '';
  hideAc();
  if (S.mode === 'name') {
    openDetail(it.dataset.v);          // 처방명: 해당 처방 상세 즉시 표시
  } else {
    addChip(it.dataset.v);
    $('#qinput').focus();
    runSearch();                       // 병증·약재: 칩 추가 후 바로 검색
  }
}

async function runSearch() {
  const k = +$('#kval').value || 12;
  if (S.mode === 'name') {
    const q = S.chips[0] || $('#qinput').value.trim();
    if (!q) return;
    setCrumbs([['MODE', '처방명'], ['Q', q]]);
    const data = await api('/api/prescriptions?' + new URLSearchParams({ q, limit: '100' }));
    renderResults(data.items.map(x => ({ ...x, score: null })), `${data.total}건`);
    return;
  }
  if (!S.chips.length) { addChip($('#qinput').value.trim()); $('#qinput').value = ''; }
  if (!S.chips.length) return;
  const ep = S.mode === 'herbs' ? '/api/search/by_herbs' : '/api/search/by_symptoms';
  const key = S.mode === 'herbs' ? 'herbs' : 'symptoms';
  $('#resList').innerHTML = '<div class="empty">RUNNING…</div>';
  const res = await post(ep, { [key]: S.chips, k });
  setCrumbs([
    ['MODE', S.mode === 'herbs' ? '약재→처방' : '병증→처방'],
    ['TERMS', (res.query_terms || []).join(', ') || '—'],
    res.unresolved && res.unresolved.length ? ['UNRESOLVED', res.unresolved.join(', ')] : null,
  ]);
  renderResults(res.hits, `${res.hits.length}건 · TOP ${k}`);
}

function renderResults(hits, headNote) {
  $('#resHead').innerHTML = `결과 <span class="rate">${esc(headNote || '')}</span>`;
  const list = $('#resList');
  if (!hits || !hits.length) { list.innerHTML = '<div class="empty">결과 없음.</div>'; return; }
  list.innerHTML = '';
  hits.forEach(h => {
    const row = el('div', 'rrow' + (h.is_reference ? ' ref' : ''));
    row.dataset.id = h.presc_id || h.id;
    const sc = (h.score == null) ? '' : (h.score >= 0 ? h.score.toFixed(3) : '0');
    const bar = (h.score == null) ? '' :
      `<div class="rbar"><i style="width:${Math.max(3, Math.min(100, h.score * 100))}%"></i></div>`;
    row.innerHTML =
      `<div class="score">${sc}</div>
       <div class="rname"><span class="ko">${esc(h.name_ko)}</span><span class="hj">${esc(h.name_hanja || '')}</span>
         <span class="loc">${esc(h.mun || '')} ː ${esc(h.jeung || '')}</span></div>
       ${bar}`;
    row.addEventListener('click', () => {
      $$('.rrow').forEach(r => r.classList.remove('is-sel'));
      row.classList.add('is-sel');
      openDetail(row.dataset.id);
    });
    list.appendChild(row);
  });
}

/* ================= 처방 상세 ================= */
async function openDetail(id) {
  S.selId = id;
  const d = $('#detail');
  d.innerHTML = '<div class="empty">LOADING…</div>';
  let p;
  try { p = await api('/api/prescription/' + encodeURIComponent(id)); }
  catch { d.innerHTML = '<div class="empty warn">불러오기 실패.</div>'; return; }

  const herbs = p.herbs || [];
  const hasSusi = herbs.some(h => (h.susi || '').trim());
  const herbRows = herbs.map(h => {
    const r = (h.dose_ratio || 0) * 100;
    return `<tr>
      <td class="hko">${esc(h.herb_id)}</td>
      <td class="hhj">${esc(h.hanja || h.surface || '')}</td>
      ${hasSusi ? `<td class="hsusi">${esc(h.susi || '')}</td>` : ''}
      <td class="hdose">${esc(h.dose_text || '')}</td>
      <td class="ratio"><i style="width:${Math.max(2, r * 1.4)}px"></i><span>${r.toFixed(1)}%</span></td></tr>`;
  }).join('');

  const links = [
    ...(p.links || []).map(l => `<div class="link-line" data-n="${esc(l.to_ref)}"><span class="rel">${esc(l.relation)}→</span>${esc(l.to_ref)}</div>`),
    ...(p.backlinks || []).map(l => `<div class="link-line" data-id="${esc(l.from_id)}"><span class="rel">←${esc(l.relation)}</span>${esc(l.from_id)}</div>`),
  ].join('');

  d.innerHTML = `
    <div class="dsec">
      <div class="dtitle"><span class="ko">${esc(p.name_ko)}</span><span class="hj">${esc(p.name_hanja || '')}</span></div>
      <div class="dmeta"><b>출전</b> ${
        p.source_ref
          ? `${esc(p.source_ref_full || p.source_ref)}${
              p.source_ref_full && p.source_ref_full !== p.source_ref
                ? ` <span class="cite-abbr">《${esc(p.source_ref)}》</span>` : ''}`
          : '—'
      }${p.is_reference ? ' &nbsp; <span class="pill-mini">참조 전용</span>' : ''}</div>
      <div class="dmeta" style="margin-top:3px"><b>원문</b> ${
        p.source_md_line
          ? `<span class="wm-link" data-line="${p.source_md_line}" data-name="${esc(p.name_hanja || '')}">${esc(p.source_location || '—')} ▸ 조문 보기</span>`
          : esc(p.source_location || '—')
      }</div>
    </div>
    <div class="dsec"><div class="dlabel">적응증</div><div class="dtext">${esc(p.indication_text || '—')}</div></div>
    ${p.prep_method ? `<div class="dsec"><div class="dlabel">조제법</div><div class="dtext">${esc(p.prep_method)}</div></div>` : ''}
    ${herbRows ? `<div class="dsec"><div class="dlabel">약재 구성 ${herbs.length}종</div>
      <table class="htable"><thead><tr><th>ID</th><th>약재명</th>${hasSusi ? '<th>수치</th>' : ''}<th>용량</th><th>비율</th></tr></thead>
      <tbody>${herbRows}</tbody></table></div>` : ''}
    ${links ? `<div class="dsec"><div class="dlabel">링크</div><div class="links">${links}</div></div>` : ''}
    <div class="dsec"><div class="dlabel">유사 처방 <span class="pill-mini">약재공간</span></div><div id="simOut"><div class="empty">LOADING…</div></div></div>
  `;

  bindLinkLines(d);
  const wm = $('.wm-link', d);
  if (wm) wm.addEventListener('click', () => openWonmun(+wm.dataset.line, wm.dataset.name));

  // 유사 처방: 버튼 없이 기본 출력
  try {
    const r = await api(`/api/similar/${encodeURIComponent(id)}?space=herbs&k=10`);
    $('#simOut').innerHTML = r.hits.map(h =>
      `<div class="link-line" data-id="${esc(h.presc_id)}">${h.score.toFixed(3)} &nbsp; ${esc(h.name_ko)} <span class="hhj">${esc(h.name_hanja || '')}</span> · ${esc(h.mun)}ː${esc(h.jeung)}</div>`
    ).join('') || '<div class="empty">—</div>';
    bindLinkLines($('#simOut'));
  } catch { $('#simOut').innerHTML = '<div class="empty warn">유사 처방 로드 실패.</div>'; }
}

function bindLinkLines(root) {
  $$('.link-line', root).forEach(l => l.addEventListener('click', () => {
    if (l.dataset.id) openDetail(l.dataset.id);
    else if (l.dataset.n) { $('#qinput'); openByName(l.dataset.n); }
  }));
}
async function openByName(name) {
  try {
    const r = await api('/api/suggest?kind=prescription&q=' + encodeURIComponent(name));
    if (r[0]) openDetail(r[0].value);
  } catch {}
}

/* ================= 원문 조문 모달 ================= */
function initWonmun() {
  const modal = $('#wmModal');
  const close = () => { modal.hidden = true; };
  $('#wmClose').addEventListener('click', close);
  modal.addEventListener('mousedown', e => { if (e.target === modal) close(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && !modal.hidden) close(); });
}

async function openWonmun(line, nameHanja) {
  const modal = $('#wmModal');
  $('#wmTitle').textContent = '원문 조문';
  $('#wmBody').innerHTML = '<div class="empty">LOADING…</div>';
  modal.hidden = false;
  let ch;
  try { ch = await api('/api/wonmun?line=' + line); }
  catch { $('#wmBody').innerHTML = '<div class="empty warn">원문을 불러오지 못했습니다.</div>'; return; }
  $('#wmTitle').textContent = `원문 · ${ch.heading}`;
  let body = esc(ch.text);
  if (nameHanja) {
    body = body.split(esc(nameHanja)).join(`<mark>${esc(nameHanja)}</mark>`);
  }
  $('#wmBody').innerHTML =
    `<span class="wm-h">${esc(ch.heading)}</span>` + body;
  $('#wmBody').scrollTop = 0;
  // 하이라이트된 첫 위치로 부드럽게
  const m = $('#wmBody mark');
  if (m) m.scrollIntoView({ block: 'center', behavior: 'smooth' });
}

/* ================= 약재 사전 ================= */
function wireHerbs() {
  const inp = $('#herbInput');
  inp.addEventListener('input', debounce(async () => {
    const q = inp.value.trim(); if (!q) return hideHerbAc();
    let rows; try { rows = await api('/api/suggest?kind=herb&q=' + encodeURIComponent(q)); } catch { return; }
    const box = $('#herbAc');
    box.innerHTML = rows.map(r => `<div class="ac-item" data-v="${esc(r.value)}"><span class="a-ko">${esc(r.name_ko)}</span><span class="a-hj">${esc(r.hanja || '')}</span><span class="a-x">${esc(r.extra || '')} · ${r.n}</span></div>`).join('');
    box.hidden = !rows.length;
    $$('.ac-item', box).forEach(it => it.addEventListener('mousedown', ev => { ev.preventDefault(); inp.value = ''; hideHerbAc(); showHerb(it.dataset.v); }));
  }, 130));
  inp.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); if (inp.value.trim()) showHerb(inp.value.trim()); hideHerbAc(); } });
  inp.addEventListener('blur', () => setTimeout(hideHerbAc, 150));
}
function hideHerbAc() { const b = $('#herbAc'); b.hidden = true; b.innerHTML = ''; }

async function showHerb(token) {
  const card = $('#herbCard');
  card.innerHTML = '<div class="empty">LOADING…</div>';
  let h; try { h = await api('/api/herb/' + encodeURIComponent(token)); }
  catch { card.innerHTML = '<div class="empty warn">약재를 찾지 못했습니다.</div>'; return; }
  card.innerHTML = `
    <div class="dsec">
      <div class="dtitle"><span class="ko">${esc(h.name_ko)}</span><span class="hj">${esc(h.hanja || '')}</span>
        <span class="pill-mini">${h.source === 'synthetic' ? '합성 term' : 'ontology'}</span></div>
      <div class="dmeta"><b>이명</b> ${esc(h.aka || '—')}</div>
      <div class="dmeta" style="margin-top:3px"><b>기원</b> ${esc(h.origin || '—')}</div>
      <div class="dmeta" style="margin-top:3px"><b>분류</b> ${esc(h.category || '—')} &nbsp; <b>수록</b> ${h.n_prescriptions}개 처방</div>
    </div>`;
  $('#herbUseHead').textContent = `이 약재가 든 처방 (유사도순)`;
  const out = $('#herbUses');
  out.innerHTML = '<div class="empty">LOADING…</div>';
  const r = await post('/api/search/by_herbs', { herbs: [h.herb_id], k: 30 });
  out.innerHTML = '';
  if (!r.hits.length) { out.innerHTML = '<div class="empty">—</div>'; return; }
  r.hits.forEach(x => {
    const row = el('div', 'rrow');
    row.innerHTML = `<div class="score">${x.score.toFixed(3)}</div>
      <div class="rname"><span class="ko">${esc(x.name_ko)}</span><span class="hj">${esc(x.name_hanja || '')}</span>
      <span class="loc">${esc(x.mun)} ː ${esc(x.jeung)}</span></div><div></div>`;
    row.addEventListener('click', () => { $('.view[data-view="search"]').click(); openDetail(x.presc_id); });
    out.appendChild(row);
  });
}

/* ================= 통계 · 데이터 ================= */
async function loadStats() {
  const w = $('#statsWrap');
  if (w.dataset.loaded) return;
  w.innerHTML = '<div class="empty">LOADING…</div>';
  let s, ev, um;
  try {
    [s, ev, um] = await Promise.all([
      api('/api/stats'), api('/api/eval').catch(() => null), api('/api/unmatched').catch(() => null),
    ]);
  } catch { w.innerHTML = '<div class="empty warn">통계 로드 실패.</div>'; return; }

  const cell = (n, l) => `<div class="stat-cell"><div class="n">${n}</div><div class="l">${l}</div></div>`;
  const grid = `<div class="stat-grid">
    ${cell(s.prescriptions.toLocaleString(), '처방')}
    ${cell(s.with_herbs.toLocaleString(), '약재 보유 처방')}
    ${cell(s.reference, '참조 전용')}
    ${cell(s.herb_vocab, '약재 어휘')}
    ${cell(s.symptom_vocab, '병증 어휘')}
    ${cell(s.herb_rows.toLocaleString(), '약재 행')}
    ${cell(s.symptom_rows.toLocaleString(), '병증 행')}
    ${cell(s.links, '링크')}
  </div>`;

  let evHtml = '';
  if (ev) {
    const t = (o, name) => o ? `<dt>${name} recall@1 / @5 / @10</dt><dd><span class="g">${o['recall@1']}</span> / ${o['recall@5']} / ${o['recall@10']} &nbsp; (MRR ${o.mrr}, median ${o.median_rank})</dd>` : '';
    evHtml = `<div class="stat-h">SELF-RANK 회귀 평가</div><dl class="kv">
      ${t(ev.symptom_self_rank, '병증공간')}${t(ev.herb_self_rank_sanity, '약재공간(sanity)')}</dl>`;
  }
  const umHtml = um ? `<div class="stat-h">미매칭 약재 토큰 (보정용)</div><div class="md-box">${esc(um.markdown)}</div>` : '';

  w.innerHTML = `<div class="stat-h">코퍼스</div>${grid}${evHtml}${umHtml}`;
  w.dataset.loaded = '1';
}

/* ================= 유틸 ================= */
function setCrumbs(parts) {
  const box = $('#crumbs');
  box.innerHTML = parts.filter(Boolean).map(([k, v, cls]) =>
    `<span class="chip ${cls || ''}"><span class="k">${esc(k)}</span><span class="v">${esc(v)}</span></span>`
  ).join('<span class="sep">/</span>');
}
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
