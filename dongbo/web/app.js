'use strict';
/* 東醫方索 — 프론트엔드 로직 (바닐라, 빌드 없음)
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
  loadCorpus();
  loadTree();
  bootFromUrl();
});

/* URL 딥링크: ?symptoms=A,B / ?herbs=A,B / ?name=X / ?p=<id> / ?herb=<token> / ?view=stats */
function bootFromUrl() {
  const u = new URLSearchParams(location.search);
  const go = v => $(`.view[data-view="${v}"]`).click();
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
  tree.forEach(py => root.appendChild(treeNode(py.name, py.count, 0, py.muns)));
  $('#tree').innerHTML = '';
  $('#tree').appendChild(root);

  $('#treeFilter').addEventListener('input', e => {
    const q = e.target.value.trim();
    $$('.tnode', root).forEach(n => {
      const hit = !q || n.dataset.label.includes(q);
      n.style.display = hit ? '' : 'none';
      if (hit && q) { let p = n.parentElement.closest('.tnode'); while (p) { p.style.display = ''; p.classList.add('is-open'); p = p.parentElement.closest('.tnode'); } }
    });
  });
}

function treeNode(label, count, level, children) {
  const node = el('div', 'tnode');
  node.dataset.label = label;
  const hasKids = Array.isArray(children) && children.length > 0;
  const row = el('div', `trow t-l${level}`);
  const tw = el('span', 'tw', hasKids ? '▸' : '·');
  const lab = el('span', 'tlabel', label);
  const cnt = el('span', 'tcount', count);
  row.append(tw, lab, cnt);
  node.appendChild(row);

  let kids = null;
  if (hasKids) { kids = el('div', 'tchildren'); node.appendChild(kids); }

  row.addEventListener('click', () => {
    if (kids) {
      const open = node.classList.toggle('is-open');
      tw.textContent = open ? '▾' : '▸';
      if (open && !kids.dataset.filled) {
        children.forEach(c => {
          const grand = c.jeungs || c.muns || null;   // 門 → jeungs, 편 → muns
          kids.appendChild(treeNode(c.name, c.count, level + 1, grand));
        });
        kids.dataset.filled = '1';
      }
    }
    // 門(level 1) / 證(level 2) 클릭 → 섹션 브라우징
    if (level >= 1) {
      $$('.trow').forEach(r => r.classList.remove('is-sel'));
      row.classList.add('is-sel');
      const mun = level === 1 ? label : node.parentElement.closest('.tnode').dataset.label;
      const jeung = level === 2 ? label : '';
      browseSection(mun, jeung);
    }
  });
  return node;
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
    if (e.key === 'Enter') {
      e.preventDefault();
      const cur = $('#ac .ac-item.is-cur');
      if (cur) { pickAc(cur); return; }
      addChip(input.value.trim()); input.value = ''; hideAc();
      if (S.mode === 'name') runSearch();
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
  $$('.ac-item', box).forEach(it => it.addEventListener('mousedown', ev => { ev.preventDefault(); pickAc(it); }));
}
function hideAc() { const b = $('#ac'); b.hidden = true; b.innerHTML = ''; }
function moveAc(d) {
  const items = $$('#ac .ac-item'); if (!items.length) return;
  let i = items.findIndex(x => x.classList.contains('is-cur'));
  items.forEach(x => x.classList.remove('is-cur'));
  i = (i + d + items.length) % items.length;
  items[i].classList.add('is-cur'); items[i].scrollIntoView({ block: 'nearest' });
}
function pickAc(it) {
  if (S.mode === 'name') { hideAc(); $('#qinput').value = ''; openDetail(it.dataset.v); }
  else { addChip(it.dataset.v); $('#qinput').value = ''; hideAc(); $('#qinput').focus(); }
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

  const herbRows = (p.herbs || []).map(h => {
    const r = (h.dose_ratio || 0) * 100;
    return `<tr class="${h.meta_source === 'synthetic' ? 'synth' : ''}">
      <td class="hko">${esc(h.herb_id)}</td>
      <td class="hhj">${esc(h.hanja || h.surface || '')}</td>
      <td class="hsusi">${esc(h.susi || '')}</td>
      <td class="hdose">${esc(h.dose_text || '')}</td>
      <td class="ratio"><i style="width:${Math.max(2, r * 1.4)}px"></i><span>${r.toFixed(1)}%</span></td>
      <td class="hcat">${esc(h.category || '')}</td></tr>`;
  }).join('');

  // 병증 = 적응증(治…)에서 추출한 것 / 변증 = 門·챕터·證 헤더에서 온 것. 한자만 표기.
  const symChips = list => {
    const seen = new Set();
    return list.map(s => {
      if (seen.has(s.surface)) return '';
      seen.add(s.surface);
      return `<span class="sym${s.negated ? ' neg' : ''}">${esc(s.surface)}</span>`;
    }).join('');
  };
  const byeongjeung = symChips((p.symptoms || []).filter(s => s.source === 'indication'));
  const byeonjeung = symChips((p.symptoms || []).filter(s => s.source !== 'indication'));

  const links = [
    ...(p.links || []).map(l => `<div class="link-line" data-n="${esc(l.to_ref)}"><span class="rel">${esc(l.relation)}→</span>${esc(l.to_ref)}</div>`),
    ...(p.backlinks || []).map(l => `<div class="link-line" data-id="${esc(l.from_id)}"><span class="rel">←${esc(l.relation)}</span>${esc(l.from_id)}</div>`),
  ].join('');

  d.innerHTML = `
    <div class="dsec">
      <div class="dtitle"><span class="ko">${esc(p.name_ko)}</span><span class="hj">${esc(p.name_hanja || '')}</span></div>
      <div class="dmeta"><b>《</b>${esc(p.mun)} ː ${esc(p.jeung)}<b>》</b> &nbsp; <b>출전</b> ${esc(p.source_ref || '—')}
        ${p.is_reference ? ' &nbsp; <span class="pill-mini">참조 전용</span>' : ''}</div>
      <div class="dmeta" style="margin-top:3px"><b>원문</b> ${esc(p.source_location || '—')}${p.source_md_line ? ` · line ${p.source_md_line}` : ''}</div>
    </div>
    <div class="dsec"><div class="dlabel">적응증</div><div class="dtext">${esc(p.indication_text || '—')}</div></div>
    ${p.prep_method ? `<div class="dsec"><div class="dlabel">조제법</div><div class="dtext">${esc(p.prep_method)}</div></div>` : ''}
    ${herbRows ? `<div class="dsec"><div class="dlabel">약재 ${p.herbs.length}종 <span class="pill-mini">* 합성 term</span></div>
      <table class="htable"><thead><tr><th>ID</th><th>한자</th><th>수치</th><th>용량</th><th>비율</th><th>분류</th></tr></thead>
      <tbody>${herbRows}</tbody></table></div>` : ''}
    ${byeongjeung ? `<div class="dsec"><div class="dlabel">병증 <span class="pill-mini">적응증</span></div><div class="sym-list">${byeongjeung}</div></div>` : ''}
    ${byeonjeung ? `<div class="dsec"><div class="dlabel">변증 <span class="pill-mini">門 · 證</span></div><div class="sym-list">${byeonjeung}</div></div>` : ''}
    ${links ? `<div class="dsec"><div class="dlabel">링크</div><div class="links">${links}</div></div>` : ''}
    <div class="dsec"><button class="btn btn-sm" id="simBtn">유사 처방 ▸</button><div id="simOut"></div></div>
  `;

  $('#simBtn').addEventListener('click', async () => {
    $('#simOut').innerHTML = '<div class="empty">LOADING…</div>';
    const r = await api(`/api/similar/${encodeURIComponent(id)}?space=herbs&k=8`);
    $('#simOut').innerHTML = '<div class="dlabel" style="margin:10px 0 6px">약재공간 유사</div>' +
      (r.hits.map(h => `<div class="link-line" data-id="${esc(h.presc_id)}">${h.score.toFixed(3)} &nbsp; ${esc(h.name_ko)} <span class="hhj">${esc(h.name_hanja || '')}</span> · ${esc(h.mun)}ː${esc(h.jeung)}</div>`).join('') || '<div class="empty">—</div>');
    bindLinkLines($('#simOut'));
  });
  bindLinkLines(d);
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
