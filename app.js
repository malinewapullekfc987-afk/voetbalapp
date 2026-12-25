'use strict';
const $ = (s, e = document) => e.querySelector(s);
const MAP = {'&': '&amp;', '<': '&lt;', '>': '&gt;'};
const esc = s => String(s == null ? '' : s).replace(/[&<>]/g, c => MAP[c]);
const TZ = 'Europe/Brussels';
const fd = (iso, o) => { if (!iso) return '?'; const d = new Date(iso); if (isNaN(d)) return esc(iso);
  return d.toLocaleString('nl-BE', Object.assign({timeZone: TZ}, o || {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'})); };
const fds = iso => fd(iso, {day: 'numeric', month: 'short'});
const pct = x => x == null ? '–' : (x > 0 && x < 0.01 ? '<1' : Math.round(x * 100)) + '%';
const n1 = x => x == null ? '–' : x.toFixed(1).replace('.', ',');
const ord = n => n + 'e';
const ls = {get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }};
const cache = {};
function get(p) {
  if (!cache[p]) cache[p] = fetch('data/' + p, {cache: 'no-cache'}).then(r => { if (!r.ok) throw new Error(p + ' (' + r.status + ')'); return r.json(); })
    .catch(e => { delete cache[p]; throw e; });
  return cache[p];
}
const view = h => { $('#view').innerHTML = h; window.scrollTo(0, 0); };
const favs = () => ls.get('favs', []);
const isFav = id => favs().includes(id);
const CHECK = {ok: ['ok', 'klopt met officiële stand'], afwijkend: ['warn', 'eigen berekening wijkt af van officiële stand'],
  geen_officiele_stand: ['warn', 'nog geen officiële stand'], geen_klassement: ['', 'reeks zonder klassement']};
const pill = (c, t) => `<span class='pill ${c}'>${esc(t)}</span>`;
const formDots = f => `<span class='form'>${(f || []).map(x => `<i class='${x}'>${x === 'W' ? 'W' : x === 'D' ? 'G' : 'V'}</i>`).join('')}</span>`;
const confCls = l => l === 'hoog' ? 'ok' : l === 'laag' ? 'warn' : '';

/* ---------- simulatie in de browser (zelfde model als de dagelijkse berekening) ---------- */
function poisson(lam) { const L = Math.exp(-lam); let k = 0, p = 1; do { k++; p *= Math.random(); } while (p > L); return k - 1; }
function simulate(b, n, tid, fix = {}) {
  const ids = b.own.map(r => r.team_id), idx = {}; ids.forEach((t, i) => idx[t] = i);
  const N = ids.length, base = b.own.map(r => [r.points, r.wins, r.goals_for, r.goals_against]);
  const rem = b.matches.filter(m => b.forecasts[m.id]).map(m => ({h: idx[m.home.id], a: idx[m.away.id], lh: b.forecasts[m.id].lam_h, la: b.forecasts[m.id].lam_a, want: fix[m.id] ? (fix[m.id] === 'D' ? 0 : ((fix[m.id] === 'W') === (m.home.id === tid) ? 1 : -1)) : null}));
  const myPos = new Int32Array(n);
  const cnt = ids.map(() => new Array(N).fill(0)), sumP = new Array(N).fill(0), sumPts = new Array(N).fill(0), mine = new Float32Array(n);
  const ti = idx[tid], pos = new Array(N), order = ids.map((_, i) => i);
  const P = new Float64Array(N), W = new Float64Array(N), F = new Float64Array(N), A = new Float64Array(N), R = new Float64Array(N);
  for (let s = 0; s < n; s++) {
    for (let i = 0; i < N; i++) { P[i] = base[i][0]; W[i] = base[i][1]; F[i] = base[i][2]; A[i] = base[i][3]; R[i] = Math.random(); }
    for (const m of rem) {
      let g1 = poisson(m.lh), g2 = poisson(m.la);
      for (let k = 0; m.want !== null && Math.sign(g1 - g2) !== m.want && k < 200; k++) { g1 = poisson(m.lh); g2 = poisson(m.la); }
      if (m.want !== null && Math.sign(g1 - g2) !== m.want) { g1 = m.want > 0 ? 1 : 0; g2 = m.want < 0 ? 1 : 0; }
      F[m.h] += g1; A[m.h] += g2; F[m.a] += g2; A[m.a] += g1;
      if (g1 > g2) { P[m.h] += 3; W[m.h]++; } else if (g1 < g2) { P[m.a] += 3; W[m.a]++; } else { P[m.h]++; P[m.a]++; }
    }
    order.sort((x, y) => (P[y] - P[x]) || (W[y] - W[x]) || ((F[y] - A[y]) - (F[x] - A[x])) || (F[y] - F[x]) || (R[y] - R[x]));
    for (let r = 0; r < N; r++) { cnt[order[r]][r]++; sumP[order[r]] += r + 1; }
    for (let i = 0; i < N; i++) sumPts[i] += P[i];
    mine[s] = P[ti]; myPos[s] = order.indexOf(ti) + 1;
  }
  const out = {n, teams: {}};
  ids.forEach((t, i) => { out.teams[t] = {probs: cnt[i].map(c => c / n), expPos: sumP[i] / n, expPts: sumPts[i] / n}; });
  const sorted = Array.from(mine).sort((a, b) => a - b), q = p => sorted[Math.min(n - 1, Math.floor(p * n))];
  const ps = Array.from(myPos).sort((a, b) => a - b), qp = p => ps[Math.min(n - 1, Math.floor(p * n))];
  out.scenPos = [qp(0.1), qp(0.5), qp(0.9)];
  out.scen = {optimistisch: q(0.9), realistisch: q(0.5), pessimistisch: q(0.1)};
  const pr = out.teams[tid].probs; let acc = 0, med = N;
  for (let r = 0; r < N; r++) { acc += pr[r]; if (acc >= 0.5) { med = r + 1; break; } }
  const w1 = pr.reduce((s, p, r) => s + (Math.abs(r + 1 - med) <= 1 ? p : 0), 0), g = b.model.games[tid] || 0, rn = (b.difficulty[tid] || {}).n_remaining || 0, reasons = [];
  if (g < 8) reasons.push('slechts ' + g + ' gespeelde wedstrijden als basis');
  if (rn > g) reasons.push('meer wedstrijden te gaan dan al gespeeld');
  if (w1 < 0.5) reasons.push('eindpositie wisselt sterk over de simulaties');
  out.conf = {pct: Math.round(w1 * 1000) / 10, med, reasons, level: (reasons.length && (g < 8 || w1 < 0.5)) ? 'laag' : (w1 >= 0.75 && g >= 12 ? 'hoog' : 'gemiddeld')};
  return out;
}

/* ---------- grafieken (SVG) ---------- */
function posChart(probs, cur) {
  const n = probs.length, W = 320, H = 100, pad = 8, bw = (W - 2 * pad) / n, mx = Math.max(...probs, 0.01);
  let s = `<svg class='chart' viewBox='0 0 ${W} ${H + 16}' role='img' aria-label='Kans per eindpositie'>`;
  probs.forEach((p, i) => {
    const h = (p / mx) * (H - 20), x = pad + i * bw, y = H - h, cls = (i + 1) === cur ? 'bar cur' : i === 0 ? 'bar top' : i === n - 1 ? 'bar bot' : 'bar';
    s += `<rect class='${cls}' x='${(x + 1).toFixed(1)}' y='${y.toFixed(1)}' width='${Math.max(1, bw - 2).toFixed(1)}' height='${h.toFixed(1)}' rx='2'/>`;
    if (n <= 16 && p >= 0.03) s += `<text class='lbl' x='${(x + bw / 2).toFixed(1)}' y='${(y - 3).toFixed(1)}' text-anchor='middle'>${Math.round(p * 100)}</text>`;
    if (n <= 16 || (i + 1) % 5 === 0) s += `<text class='ax' x='${(x + bw / 2).toFixed(1)}' y='${H + 11}' text-anchor='middle'>${i + 1}</text>`;
  });
  return s + '</svg>';
}
function lineChart(pts, fmt, invert) {   // pts: [[label, value]]
  if (pts.length < 2) return '';
  const W = 320, H = 90, pad = 22, vs = pts.map(p => p[1]), lo = Math.min(...vs), hi = Math.max(...vs), sp = (hi - lo) || 1;
  const X = i => pad + i * (W - 2 * pad) / (pts.length - 1), Y = v => { const t = (v - lo) / sp; return 10 + (invert ? t : 1 - t) * (H - 24); };
  let s = `<svg class='chart' viewBox='0 0 ${W} ${H + 14}'><polyline class='ln' points='${pts.map((p, i) => X(i).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' ')}'/>`;
  pts.forEach((p, i) => { s += `<circle class='pt' cx='${X(i).toFixed(1)}' cy='${Y(p[1]).toFixed(1)}' r='3'/>`;
    if (i === 0 || i === pts.length - 1) s += `<text class='ax' x='${X(i).toFixed(1)}' y='${H + 10}' text-anchor='middle'>${esc(p[0])}</text><text class='lbl' x='${X(i).toFixed(1)}' y='${(Y(p[1]) - 6).toFixed(1)}' text-anchor='middle'>${fmt(p[1])}</text>`; });
  return s + '</svg>';
}
const wdl = p => `<div class='wdl' title='thuis / gelijk / uit'><i class='h' style='width:${p[0] * 100}%'></i><i class='x' style='width:${p[1] * 100}%'></i><i class='a' style='width:${p[2] * 100}%'></i></div>`;

/* ---------- gedeelde onderdelen ---------- */
const srcLine = (b, extra) => `<div class='mut small'>Bron: ${esc(b.source.name)} · ${b.source.official ? 'officieel' : 'niet-officieel'} · bijgewerkt ${fd(b.updated_at)}${extra || ''}${b.attribution ? ' · ' + esc(b.attribution) : ''}</div>`;
function matchRow(m, label, linkId) {
  const done = m.hg != null || m.status === 'gespeeld';
  const sc = done ? `${m.hg == null ? '–' : m.hg} - ${m.ag == null ? '–' : m.ag}` : (m.status === 'uitgesteld' ? 'uitg.' : fd(m.start, {hour: '2-digit', minute: '2-digit'}));
  return `<div class='m'><div class='d'>${fds(m.start)}</div><div>${linkId ? `<a href='#/team/${linkId}'>` : ''}${esc(m.home)} – ${esc(m.away)}${linkId ? '</a>' : ''}<div class='mut small'>${esc(label || m.series || '')}</div></div><div class='sc'>${sc}</div></div>`;
}
const favBtn = id => `<button class='star' data-act='fav' data-id='${id}' aria-label='favoriet'>${isFav(id) ? '★' : '☆'}</button>`;

/* ---------- startscherm ---------- */
function teamCard(c, t) {
  const rows = t.series.map(s => {
    const lead = s.has_table ? `<span class='big'>${ord(s.position)}</span> <span class='mut'>${s.points} ptn · ${s.played} gesp.</span>` : `<span class='mut'>${s.kind === 'beker' ? 'beker-/groepsreeks' : 'geen klassement'} · ${s.n_remaining} te gaan</span>`;
    const pr = s.exp_pos != null ? `<div class='mut small'>Verwacht: plaats ${n1(s.exp_pos)} · ${Math.round(s.exp_pts)} ptn · kampioen ${pct(s.p_first)} ${pill(confCls(s.confidence), 'betrouwbaarheid ' + s.confidence)}</div>` : '';
    return `<a class='card link' style='background:var(--card2)' href='#/team/${t.id}/${s.id}'><div class='row'><span class='mut small'>${esc(s.name)}</span>${formDots(s.form)}</div><div>${lead}</div>${pr}</a>`;
  }).join('');
  const nx = t.next ? `<div class='mut small'>Volgende: ${fds(t.next.start)} · ${esc(t.next.home)} – ${esc(t.next.away)}</div>` : '';
  return `<div class='card'><div class='row'><h3>${esc(t.name)}</h3>${favBtn(t.id)}</div>${rows || `<div class='mut'>Geen reeks gevonden.</div>`}${nx}</div>`;
}
async function home() {
  const [h, teams, idx] = await Promise.all([get('home.json'), get('teams.json'), get('index.json')]);
  const pro = await get('pro.json').catch(() => null);
  const sn = {}; idx.series.forEach(s => sn[s.id] = s.name);
  let html = `<input id='q' type='search' placeholder='Zoek een club of ploeg…' autocomplete='off' aria-label='zoeken'><div id='res'></div>`;
  const fv = favs();
  if (fv.length) {
    const byId = {}; h.clubs.forEach(c => c.teams.forEach(t => byId[t.id] = [c, t]));
    html += `<h2>Favoriete ploegen</h2>` + fv.map(id => byId[id] ? teamCard(...byId[id]) : (() => { const t = teams.find(x => x.id === id); return t ? `<a class='card link' href='#/team/${id}'><div class='row'><b>${esc(t.name)}</b>${favBtn(id)}</div></a>` : ''; })()).join('');
  }
  h.clubs.forEach(c => { html += `<h2>Dashboard ${esc(c.name)}</h2>` + c.teams.map(t => teamCard(c, t)).join(''); });
  if (pro) html += `<h2>Profcompetities</h2>` + (pro.enabled === false ? `<div class='note info'>${esc(pro.message)}</div>` : pro.competitions.map(c => `<div class='card'><div class='row'><h3>${esc(c.name)}</h3><span class='mut small'>${esc(c.country)}</span></div>${c.top.map(t => `<a class='k' href='#/team/${t.team_id}/${c.id}'><span>${t.position}. ${esc(t.name)}</span><b>${t.points} ptn · ${t.played} gesp.</b></a>`).join('')}<div class='mut small'>${c.n_remaining} wedstrijden te gaan${c.kind === 'beker' ? ' · geen eindstandvoorspelling voor dit toernooiformat' : ''}</div></div>`).join('') + `<div class='mut small'>${esc(pro.attribution)}. Niet-officiële gegevens, enige vertraging mogelijk.</div>` + (pro.errors && pro.errors.length ? `<div class='note'>Bij de laatste update gaf een deel van de profgegevens een fout.</div>` : ''));
  html += `<h2>Recente uitslagen</h2><div class='card'>${h.recent.slice(0, 10).map(m => matchRow(m, m.team + ' · ' + m.series, m.team_id)).join('') || `<div class='mut'>Nog geen uitslagen.</div>`}</div>`;
  html += `<h2>Komende wedstrijden</h2><div class='card'>${h.upcoming.slice(0, 10).map(m => matchRow(m, m.team + ' · ' + m.series, m.team_id)).join('') || `<div class='mut'>Geen geplande wedstrijden.</div>`}</div>`;
  html += `<h2>Belangrijkste voorspellingen</h2><div class='card'>${h.predictions.slice(0, 6).map(p => `<a class='k' href='#/team/${p.team_id}/${p.series_id}'><span>${esc(p.team)}<br><span class='mut small'>${esc(p.series)} · verwacht plaats ${n1(p.exp_pos)}</span></span><b>${pct(p.p_first)}</b></a>`).join('') || `<div class='mut'>Nog geen voorspellingen beschikbaar.</div>`}<div class='note info small'>Kans op de titel, berekend uit de huidige stand en het resterende programma. Een berekende waarschijnlijkheid is geen zekerheid.</div></div>`;
  view(html);
  $('#q').addEventListener('input', e => {
    const q = e.target.value.trim().toLowerCase(); if (q.length < 2) { $('#res').innerHTML = ''; return; }
    const r = teams.filter(t => (t.name || '').toLowerCase().includes(q)).sort((a, b) => (b.tracked - a.tracked) || a.name.localeCompare(b.name)).slice(0, 15);
    $('#res').innerHTML = `<div class='card'>${r.map(t => `<a class='k' href='#/team/${t.id}'><span>${esc(t.name)}<br><span class='mut small'>${t.series.map(s => esc(sn[s] || s)).join(' · ')}</span></span>${t.tracked ? pill('ok', 'club') : ''}</a>`).join('') || `<div class='mut'>Geen ploegen gevonden.</div>`}</div>`;
  });
}

/* ---------- ploegpagina ---------- */
let CUR = null;
const standTable = (rows, tid, official) => `<div class='scroll'><table><tr><th>#</th><th>Ploeg</th><th>G</th><th>W</th><th>G</th><th>V</th><th>Doelp.</th><th>Ptn</th></tr>${rows.map(r => {
  const id = r.team_id, gf = official ? r.gf : r.goals_for, ga = official ? r.ga : r.goals_against;
  return `<tr class='${id === tid ? 'me' : ''}'><td>${r.position}</td><td><a href='#/team/${id}'>${esc(r.name)}</a></td><td>${r.played}</td><td>${official ? r.won : r.wins}</td><td>${official ? r.drawn : r.draws}</td><td>${official ? r.lost : r.losses}</td><td>${gf}:${ga}</td><td><b>${r.points}</b></td></tr>`; }).join('')}</table></div>`;
async function teamPage(tid, sid) {
  const [teams, idx] = await Promise.all([get('teams.json'), get('index.json')]);
  const e = teams.find(t => t.id === tid);
  if (!e) return view(`<div class='card'>Ploeg niet gevonden. <a href='#/'>Terug</a></div>`);
  const meta = {}; idx.series.forEach(s => meta[s.id] = s);
  if (!sid || !e.series.includes(sid)) sid = e.series.find(s => meta[s] && meta[s].check !== 'geen_klassement' && meta[s].check !== 'geen_officiele_stand' && meta[s].n_played > 0) || e.series[0];
  if (!sid) return view(`<div class='card'><h1>${esc(e.name)}</h1><div class='note'>Voor deze ploeg is geen competitiereeks gevonden.</div></div>`);
  const b = await get('series/' + sid + '.json');
  CUR = {b, tid, sid, mode: ls.get('mode', 'snel'), fix: ls.get('fix:' + sid + ':' + tid, {})};
  const name = (b.teams[tid] || {}).name || e.name;
  const off = (b.official || []).find(r => r.team_id === tid), own = b.own.find(r => r.team_id === tid);
  const hasTable = !!(off && off.points != null), snap = hasTable ? {pos: off.position, pts: off.points, g: off.played, w: off.won, d: off.drawn, l: off.lost, gf: off.gf, ga: off.ga} : null;
  const st = b.stats[tid] || {}, ck = CHECK[b.check.status] || ['', b.check.status];
  let html = `<div class='row'><a class='mut' href='#/'>‹ Start</a>${favBtn(tid)}</div><h1>${esc(name)}</h1>`;
  html += `<div class='row'><span class='mut'>${esc(b.name)}</span>${pill(ck[0], ck[1])}</div>${srcLine(b)}`;
  if (e.series.length > 1) html += `<div style='margin:8px 0'><select id='ser' aria-label='reeks'>${e.series.map(s => `<option value='${s}' ${s === sid ? 'selected' : ''}>${esc((meta[s] || {}).name || s)}</option>`).join('')}</select></div>`;
  if (b.check.status === 'afwijkend') html += `<div class='note'>Mijn eigen berekening uit de wedstrijden wijkt af van de officiële stand voor ${b.check.mismatches.length} ploeg(en) in deze reeks (bijvoorbeeld door forfaits of correcties). De officiële stand blijft leidend; de voorspelling gebruikt de eigen berekende stand.</div>`;
  if (b.kind === 'beker') html += `<div class='note info'>Dit is een beker- of groepsreeks met ${Object.keys(b.teams).length} ploegen en weinig wedstrijden per ploeg. Een voorspelling van de eindpositie is hier niet zinvol en wordt niet getoond.</div>`;
  if (hasTable) {
    html += `<div class='card'><div class='grid'><div class='stat'><b>${snap.pos}<small>e</small></b><span>positie</span></div><div class='stat'><b>${snap.pts}</b><span>punten</span></div><div class='stat'><b>${snap.g}</b><span>gespeeld</span></div><div class='stat'><b>${snap.w}-${snap.d}-${snap.l}</b><span>W-G-V</span></div><div class='stat'><b>${snap.gf}:${snap.ga}</b><span>doelpunten</span></div><div class='stat'><b class='${snap.gf - snap.ga >= 0 ? 'pos' : 'neg'}'>${snap.gf - snap.ga > 0 ? '+' : ''}${snap.gf - snap.ga}</b><span>doelsaldo</span></div></div>
    <div class='row' style='margin-top:10px'><span>Vorm ${formDots(st.form)}</span><span class='mut small'>thuis ${st.home && st.home.ppg != null ? n1(st.home.ppg) : '–'} · uit ${st.away && st.away.ppg != null ? n1(st.away.ppg) : '–'} ptn/wedstr.</span></div></div>`;
  } else html += `<div class='note info'>${b.check.status === 'geen_klassement' ? 'Voor deze reeks publiceert Voetbal Vlaanderen geen punten of klassement.' : 'Voor deze reeks is nog geen officiële stand beschikbaar.'}${b.n_played ? '' : ' Er zijn ook nog geen gespeelde wedstrijden met een uitslag, dus er is niets om een voorspelling op te baseren.'}</div>`;
  if (hasTable && b.n_played > 0 && b.kind !== 'beker') {
    html += `<h2>Voorspelling eindstand</h2><div class='card'><div class='row'><div class='seg' id='modes'><button data-act='mode' data-m='snel' class='${CUR.mode === 'snel' ? 'on' : ''}'>Snelle analyse</button><button data-act='mode' data-m='uitgebreid' class='${CUR.mode === 'uitgebreid' ? 'on' : ''}'>Uitgebreid</button></div></div><div id='pred'><div class='spin'>Berekenen…</div></div></div>`;
  }
  const mine = b.matches.filter(m => m.home.id === tid || m.away.id === tid);
  const open = mine.filter(m => b.forecasts[m.id]);
  if (html.includes("id='pred'") && open.length) html += `<h2>Wat-als-simulator</h2><div class='card'><div class='mut small'>Kies zelf een resultaat; de voorspelling hierboven rekent opnieuw. Alleen op dit toestel, officiële uitslagen veranderen niet.</div>${open.map(m => { const home = m.home.id === tid; return `<div class='k'><span>${fds(m.start)} · ${home ? 'thuis' : 'uit'} · ${esc((home ? m.away : m.home).name)}</span><select data-fix='${m.id}' aria-label='resultaat'>${[['', '?'], ['W', 'winst'], ['D', 'gelijk'], ['L', 'verlies']].map(([v, l]) => `<option value='${v}' ${(CUR.fix[m.id] || '') === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>`; }).join('')}</div>`;
  const rem = mine.filter(m => m.status === 'gepland' || m.status === 'uitgesteld'), done = mine.filter(m => m.status === 'gespeeld');
  html += `<h2>Komende wedstrijden (${rem.length})</h2><div class='card' id='prog'>${progHtml(b, tid, rem)}</div>`;
  html += `<h2>Uitslagen</h2><div class='card'>${done.slice().reverse().slice(0, 12).map(m => `<div class='m'><div class='d'>${fds(m.start)}</div><div>${esc(m.home.name)} – ${esc(m.away.name)}${m.forfeit ? `<div class='mut small'>forfait</div>` : ''}</div><div class='sc'>${m.home_goals == null ? 'ff' : m.home_goals + ' - ' + m.away_goals}</div></div>`).join('') || `<div class='mut'>Nog geen uitslagen.</div>`}</div>`;
  html += `<h2>Stand</h2><div class='card'>` + (hasTable ? standTable(b.official, tid, true) : standTable(b.own.filter(r => r.played > 0), tid, false) + (b.n_played ? `<div class='mut small'>Eigen berekening (geen officiële stand).</div>` : `<div class='mut'>Nog geen gespeelde wedstrijden.</div>`)) + `<div class='mut small' style='margin-top:6px'>${esc(b.tiebreak.note)}</div></div>`;
  const miss = ['Resultaten uit vorige seizoenen zijn nog niet gekoppeld: de analyse gebruikt alleen dit seizoen.', 'Onderlinge resultaten uit de laatste drie seizoenen ontbreken om dezelfde reden.',
    'Doorschuivende spelers in de jeugd: geen betrouwbare gegevens beschikbaar.', 'Officiële tiebreak-regels van deze reeks zijn niet gecontroleerd.'];
  if (b.n_played < 8) miss.push('Weinig gespeelde wedstrijden in deze reeks (' + b.n_played + '): voorspellingen zijn minder onderbouwd.');
  b.warnings.forEach(w => miss.push(w));
  html += `<h2>Ontbrekende of onzekere gegevens</h2><div class='card'><ul class='tl'>${miss.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
  view(html);
  const sel = $('#ser'); if (sel) sel.addEventListener('change', () => { location.hash = '#/team/' + tid + '/' + sel.value; });
  document.querySelectorAll('[data-fix]').forEach(x => x.addEventListener('change', () => {
    if (x.value) CUR.fix[x.dataset.fix] = x.value; else delete CUR.fix[x.dataset.fix];
    ls.set('fix:' + sid + ':' + tid, CUR.fix); runPred();
  }));
  if ($('#pred')) setTimeout(runPred, 30);
}
function progHtml(b, tid, rem) {
  const rat = id => (b.stats[id] || {}).rating, oppPos = id => { const r = (b.official || []).find(x => x.team_id === id); return r && r.position; };
  const d = b.difficulty[tid] || {}, nT = Object.keys(b.teams).length;
  const hdr = d.difficulty_rank ? `<div class='mut small' style='margin-bottom:6px'>Moeilijkheid resterend programma: ${d.difficulty_rank} van ${nT} (1 = zwaarst). Gemiddelde tegenstandersterkte ${n1(d.avg_opponent_rating)} (1,0 = competitiegemiddelde).</div>` : '';
  return hdr + (rem.map(m => {
    const home = m.home.id === tid, opp = home ? m.away : m.home, f = b.forecasts[m.id], r = rat(opp.id);
    const lab = r == null ? '' : r > 1.25 ? 'sterk' : r < 0.8 ? 'zwak' : 'gemiddeld';
    const prev = b.matches.find(x => x.status === 'gespeeld' && ((x.home.id === tid && x.away.id === opp.id) || (x.home.id === opp.id && x.away.id === tid)));
    return `<div class='m'><div class='d'>${fds(m.start)}</div><div><a href='#/team/${opp.id}'>${home ? 'thuis' : 'uit'} · ${esc(opp.name)}</a><div class='mut small'>${oppPos(opp.id) ? ord(oppPos(opp.id)) + ' · ' : ''}${lab ? 'tegenstander ' + lab : ''}${prev ? ' · eerder dit seizoen ' + (prev.home_goals == null ? 'forfait' : prev.home_goals + '-' + prev.away_goals) : ''}</div>${f ? wdl(home ? f.p : [f.p[2], f.p[1], f.p[0]]) : ''}</div><div class='sc'>${m.status === 'uitgesteld' ? 'uitg.' : fd(m.start, {hour: '2-digit', minute: '2-digit'})}</div></div>`;
  }).join('') || `<div class='mut'>Geen resterende wedstrijden.</div>`) + `<div class='mut small'>Balkje: kans op winst (groen), gelijkspel (blauw) en verlies (rood) voor deze ploeg.</div>`;
}
function runPred() {
  if (!CUR) return; const {b, tid, mode} = CUR, n = mode === 'uitgebreid' ? 20000 : 1000, el = $('#pred'); if (!el) return;
  el.innerHTML = `<div class='spin'>${n.toLocaleString('nl-BE')} simulaties uitvoeren…</div>`;
  setTimeout(() => {
    const t0 = performance.now(), res = simulate(b, n, tid, CUR.fix), ms = Math.round(performance.now() - t0);
    const me = res.teams[tid], off = (b.official || []).find(r => r.team_id === tid), cur = off ? off.position : null, N = me.probs.length;
    const up = cur ? me.probs.slice(0, cur - 1).reduce((s, x) => s + x, 0) : null, down = cur ? me.probs.slice(cur).reduce((s, x) => s + x, 0) : null;
    const d = cur ? me.expPos - cur : 0, dc = d < -0.15 ? 'pos' : d > 0.15 ? 'neg' : 'neu', ptsLeft = off ? me.expPts - off.points : null;
    let h = `<div class='grid' style='margin-top:10px'><div class='stat'><b>${n1(me.expPos)}</b><span>verwachte plaats</span></div><div class='stat'><b>${Math.round(me.expPts)}</b><span>verwachte ptn</span></div><div class='stat'><b class='${dc}'>${d > 0 ? '+' : ''}${n1(d)}</b><span>t.o.v. nu (${cur ? ord(cur) : '–'})</span></div></div>`;
    h += `<div class='mut small' style='margin:8px 0 2px'>Kans per eindpositie (%)</div>${posChart(me.probs, cur)}`;
    h += `<div class='k'><span>Kans hoger te eindigen dan nu</span><b class='pos'>${pct(up)}</b></div><div class='k'><span>Kans lager te eindigen dan nu</span><b class='neg'>${pct(down)}</b></div>`;
    if (ptsLeft != null) h += `<div class='k'><span>Verwachte punten uit resterende wedstrijden</span><b>${n1(ptsLeft)}</b></div>`;
    h += `<div class='k'><span>Scenario's (eindpunten)</span><b><span class='pos'>${Math.round(res.scen.optimistisch)}</span> · ${Math.round(res.scen.realistisch)} · <span class='neg'>${Math.round(res.scen.pessimistisch)}</span></b></div><div class='k'><span>Scenario's (eindplaats)</span><b><span class='pos'>${ord(res.scenPos[0])}</span> · ${ord(res.scenPos[1])} · <span class='neg'>${ord(res.scenPos[2])}</span></b></div><div class='mut small'>optimistisch (90e percentiel) · realistisch (mediaan) · pessimistisch (10e percentiel)</div>`;
    h += `<div class='k' style='margin-top:8px'><span>Betrouwbaarheid</span><b>${res.conf.pct}% ${pill(confCls(res.conf.level), res.conf.level)}</b></div>`;
    h += `<div class='mut small'>${res.conf.reasons.length ? 'Onzeker door: ' + res.conf.reasons.map(esc).join('; ') + '.' : 'Geen bijzondere onzekerheidsfactoren gevonden in de gebruikte gegevens.'} Dit percentage meet hoe stabiel de eindpositie over de simulaties is, niet hoe vaak het model gelijk had (zie Nauwkeurigheid).</div>`;
    h += `<div class='mut small'>${n.toLocaleString('nl-BE')} simulaties in ${ms} ms · model ${esc(b.model.version)} · een berekende waarschijnlijkheid is geen zekerheid.</div>`;
    if (mode === 'uitgebreid') {
      const rows = Object.keys(res.teams).map(t => ({t, name: (b.teams[t] || {}).name, e: res.teams[t]})).sort((x, y) => x.e.expPos - y.e.expPos);
      h += `<h3 style='margin-top:14px'>Verwachte eindstand alle ploegen</h3><div class='scroll'><table><tr><th>#</th><th>Ploeg</th><th>Ptn</th><th>Kampioen</th><th>Laatste</th></tr>${rows.map((r, i) => `<tr class='${r.t === tid ? 'me' : ''}'><td>${i + 1}</td><td>${esc(r.name)}</td><td>${Math.round(r.e.expPts)}</td><td>${pct(r.e.probs[0])}</td><td>${pct(r.e.probs[N - 1])}</td></tr>`).join('')}</table></div>`;
      const hist = (window.__hist || {})[b.id + ':' + tid];
      h += `<h3 style='margin-top:14px'>Verloop van de voorspelling</h3>` + (hist && hist.length > 1 ? lineChart(hist.map(x => [x[0].slice(5), x[1]]), v => n1(v), true) + `<div class='mut small'>Verwachte eindpositie per dag (opgeslagen, nooit achteraf aangepast).</div>` : `<div class='mut small'>Nog te weinig opgeslagen dagen voor een grafiek (dagelijks wordt een bevroren voorspelling bewaard).</div>`);
    }
    el.innerHTML = h;
  }, 20);
}

/* ---------- vergelijken ---------- */
async function compare(arg) {
  const h = await get('home.json'), groups = {};
  h.clubs.forEach(c => c.teams.forEach(t => {
    const s = t.series.find(x => x.has_table && x.kind !== 'beker'); if (!s || !t.age_group) return;
    const key = t.age_group === 'Senioren' ? t.name.replace(/ +[AB]$/, '') : t.age_group;
    ((groups[key] = groups[key] || {})[c.slug] = groups[key][c.slug] || []).push({c, t, s});
  }));
  const slugs = h.clubs.map(c => c.slug), keys = Object.keys(groups).filter(k => slugs.every(sl => groups[k][sl])), all = Object.keys(groups);
  let html = `<h1>Vergelijk</h1><div class='mut small'>Alleen ploegen uit dezelfde categorie worden vergeleken, omdat een vergelijking anders sportief niet zinvol is.</div>`;
  if (!keys.length) return view(html + `<div class='note'>Er is geen categorie waarin beide clubs een ploeg met klassement hebben. Beschikbaar: ${all.map(k => esc(k) + ' (' + Object.keys(groups[k]).join(', ') + ')').join('; ') || 'niets'}.</div>`);
  const key = keys.includes(arg) ? arg : keys[0];
  html += `<div style='margin:10px 0'><select id='cat'>${keys.map(k => `<option ${k === key ? 'selected' : ''}>${esc(k)}</option>`).join('')}</select></div>`;
  const cols = [];
  for (const sl of slugs) for (const x of groups[key][sl]) { const b = await get('series/' + x.s.id + '.json'); cols.push({x, b}); }
  const ppg = c => c.x.s.played ? c.x.s.points / c.x.s.played : null, diff = c => (c.b.difficulty[c.x.t.id] || {}).avg_opponent_rating;
  html += cols.map(c => `<div class='card'><div class='row'><h3>${esc(c.x.c.name)} ${esc(c.x.t.name)}</h3>${formDots(c.x.s.form)}</div><div class='mut small'>${esc(c.x.s.name)}</div>
  <div class='k'><span>Positie</span><b>${ord(c.x.s.position)} van ${c.x.s.n_teams}</b></div><div class='k'><span>Punten (per wedstrijd)</span><b>${c.x.s.points} (${ppg(c) == null ? '–' : n1(ppg(c))})</b></div>
  <div class='k'><span>Resterend programma (sterkte tegenstanders)</span><b>${diff(c) == null ? '–' : n1(diff(c))}</b></div><div class='k'><span>Verwachte eindplaats</span><b>${c.x.s.exp_pos == null ? '–' : n1(c.x.s.exp_pos)}</b></div>
  <div class='k'><span>Kans op de titel</span><b>${pct(c.x.s.p_first)}</b></div></div>`).join('');
  if (cols.length >= 2) {
    const same = cols.every(c => c.x.s.id === cols[0].x.s.id), a = cols[0], z = cols[cols.length - 1], better = (ppg(a) || 0) === (ppg(z) || 0) ? null : (ppg(a) > ppg(z) ? a : z);
    html += `<h2>Conclusie</h2><div class='card'>${same ? '' : `<div class='note'>De ploegen spelen in verschillende reeksen (${cols.map(c => esc(c.x.s.name)).join(' en ')}) en dus niet tegen dezelfde tegenstanders of op hetzelfde niveau. Dit is een indicatie, geen eerlijke rangschikking.</div>`}
    <div class='k'><span>Presteert momenteel beter (punten/wedstrijd)</span><b>${better ? esc(better.x.c.name + ' ' + better.x.t.name) : 'gelijk'}</b></div>
    <div class='k'><span>Moeilijker restprogramma</span><b>${same || (diff(a) != null && diff(z) != null) ? esc(diff(a) === diff(z) ? 'gelijk' : (diff(a) > diff(z) ? a : z).x.c.name + ' ' + (diff(a) > diff(z) ? a : z).x.t.name) : '–'}</b></div>
    <div class='k'><span>Meer kans om hoger te eindigen (titelkans)</span><b>${(a.x.s.p_first || 0) === (z.x.s.p_first || 0) ? 'gelijk' : esc((a.x.s.p_first > z.x.s.p_first ? a : z).x.c.name + ' ' + (a.x.s.p_first > z.x.s.p_first ? a : z).x.t.name)}</b></div>
    <div class='k'><span>Historische prestaties</span><b class='unc'>niet beschikbaar</b></div><div class='mut small'>Vorige seizoenen zijn nog niet gekoppeld aan deze bron.</div></div>`;
  }
  view(html);
  $('#cat').addEventListener('change', e => { location.hash = '#/compare/' + encodeURIComponent(e.target.value); });
}

/* ---------- nauwkeurigheid ---------- */
async function accuracy() {
  const a = await get('accuracy.json');
  let html = `<h1>Nauwkeurigheid</h1><div class='mut small'>Elke wedstrijdvoorspelling wordt vastgelegd voor de wedstrijd (14 dagen vooraf) en nooit aangepast. Na de officiële uitslag wordt ze beoordeeld.</div>`;
  html += `<div class='card'><div class='grid'><div class='stat'><b>${a.n_logged}</b><span>vastgelegd</span></div><div class='stat'><b>${a.n_evaluated}</b><span>beoordeeld</span></div><div class='stat'><b>${a.accuracy == null ? '–' : pct(a.accuracy)}</b><span>juiste uitkomst</span></div><div class='stat'><b>${a.brier == null ? '–' : a.brier.toFixed(2).replace('.', ',')}</b><span>Brier-score</span></div></div></div>`;
  if (!a.n_evaluated) return view(html + `<div class='note info'>Er zijn nog geen beoordeelde voorspellingen. Zodra vastgelegde wedstrijden officieel gespeeld zijn, verschijnen hier de resultaten en hoe de nauwkeurigheid evolueert. Er wordt niets verzonnen of achteraf aangepast.</div>`);
  html += `<div class='note info small'>Brier-score: lager is beter. Zonder kennis (altijd 1/3 per uitkomst) is ze ${a.baseline_brier_uniform.toFixed(2).replace('.', ',')}.</div>`;
  if (a.by_month.length > 1) html += `<h2>Verloop door het seizoen</h2><div class='card'>${lineChart(a.by_month.map(m => [m.month.slice(2), m.accuracy]), v => pct(v), false)}</div>`;
  html += `<h2>Kalibratie</h2><div class='card'><div class='scroll'><table><tr><th>Voorspelde kans</th><th>Aantal</th><th>Werkelijk</th></tr>${a.calibration.filter(c => c.n).map(c => `<tr><td>${c.bin}</td><td>${c.n}</td><td>${pct(c.observed)}</td></tr>`).join('')}</table></div></div>`;
  html += `<h2>Laatste beoordeelde wedstrijden</h2><div class='card'>${a.recent.slice().reverse().map(r => `<div class='k'><span>${esc(r.home)} – ${esc(r.away)}<br><span class='mut small'>voorspeld ${r.pick}, uitkomst ${r.actual}</span></span><b class='${r.hit ? 'pos' : 'neg'}'>${r.hit ? '✓' : '✗'}</b></div>`).join('')}</div>`;
  view(html);
}

/* ---------- instellingen ---------- */
async function settings() {
  const [m, ev] = await Promise.all([get('meta.json'), get('events.json').catch(() => [])]), th = ls.get('theme', 'auto');
  let html = `<h1>Instellingen</h1><h2>Weergave</h2><div class='card'><div class='seg'>${[['auto', 'Automatisch'], ['light', 'Licht'], ['dark', 'Donker']].map(x => `<button data-act='theme' data-v='${x[0]}' class='${th === x[0] ? 'on' : ''}'>${x[1]}</button>`).join('')}</div></div>`;
  html += `<h2>Meldingen</h2><div class='card'><div class='mut small'>Meldingen werken via de gratis app <b>ntfy</b> (Android/iOS). Je geeft zelf toestemming in die app, en je bepaalt welke soorten je wilt ontvangen door alleen de gewenste kanalen te openen. Weiger je meldingen, dan blijft deze app gewoon werken.</div>`;
  const tp = m.ntfy || {};
  html += Object.keys(tp).length ? Object.keys(tp).map(k => `<div class='tgl'><span>${esc(m.ntfy_categories[k])}<br><span class='mut small'>kanaal: ${esc(tp[k])}</span></span><a class='pill ok' href='https://ntfy.sh/${encodeURIComponent(tp[k])}' target='_blank' rel='noopener'>Openen</a></div>`).join('') : `<div class='note'>Meldingskanalen zijn nog niet ingesteld.</div>`;
  html += `<div class='mut small'>Open de link, kies in ntfy 'Abonneren' en sta meldingen toe. Wie de kanaalnaam kent, kan meelezen; er staan geen persoonlijke gegevens in.</div></div>`;
  html += `<h2>Recente meldingen</h2><div class='card'>${(ev || []).slice(0, 10).map(e => `<div class='k'><span>${esc(e.title)}<br><span class='mut small'>${esc(e.message)}</span></span><span class='mut small'>${fd(e.at)}</span></div>`).join('') || `<div class='mut'>Nog geen meldingen verstuurd.</div>`}</div>`;
  html += `<h2>Gegevens</h2><div class='card'><div class='k'><span>Laatste update</span><b>${fd(m.updated_at)}</b></div><div class='k'><span>Bron</span><b>${esc(m.source)}</b></div><div class='k'><span>Model</span><b>${esc(m.model_version)}</b></div><div class='k'><span>Fouten bij laatste update</span><b class='${m.errors.length ? 'neg' : 'pos'}'>${m.errors.length}</b></div>${m.errors.length ? `<details><summary class='mut small'>Toon</summary><ul class='tl'>${m.errors.map(x => `<li>${esc(x)}</li>`).join('')}</ul></details>` : ''}</div>`;
  html += `<h2>Over deze app</h2><div class='card mut small'>Gegevens worden automatisch om de paar uur opgehaald (GitHub Actions, gratis) en zijn dus niet in real time. De gratis hosting garandeert geen 100% beschikbaarheid. Installeren: kies in Chrome het menu → 'App installeren'.<br><br><button data-act='clearfav'>Favorieten wissen</button></div>`;
  view(html);
}

/* ---------- navigatie ---------- */
let tok = 0;
function route() {
  const parts = location.hash.slice(1).replace(/^[/]/, '').split('/'), r = parts[0] || '', t = ++tok;
  document.querySelectorAll('#tabs a').forEach(a => a.classList.toggle('on', a.dataset.r === (['team', 'series'].includes(r) ? '' : r)));
  view(`<div class='spin'>Laden…</div>`);
  const run = r === 'team' ? teamPage(parts[1], parts[2]) : r === 'compare' ? compare(decodeURIComponent(parts[1] || '')) : r === 'accuracy' ? accuracy() : r === 'settings' ? settings() : home();
  run.catch(err => { if (t === tok) view(`<div class='card'><h3>Er ging iets mis</h3><div class='mut'>${esc(err.message)}</div><div class='mut small'>Zijn er nog geen gegevens opgehaald, of ben je offline zonder eerder opgeslagen kopie?</div></div>`); });
}
document.addEventListener('click', e => {
  const t = e.target.closest('[data-act]'); if (!t) return; const a = t.dataset.act;
  if (a === 'fav') { e.preventDefault(); const id = t.dataset.id, f = favs(), i = f.indexOf(id); if (i >= 0) f.splice(i, 1); else f.push(id); ls.set('favs', f); t.textContent = isFav(id) ? '★' : '☆'; }
  if (a === 'mode' && CUR) { CUR.mode = t.dataset.m; ls.set('mode', CUR.mode); document.querySelectorAll('#modes button').forEach(b => b.classList.toggle('on', b.dataset.m === CUR.mode)); runPred(); }
  if (a === 'theme') { ls.set('theme', t.dataset.v); applyTheme(); document.querySelectorAll('[data-act=theme]').forEach(b => b.classList.toggle('on', b === t)); }
  if (a === 'clearfav') { ls.set('favs', []); t.textContent = 'Gewist'; }
});
function applyTheme() { document.documentElement.dataset.theme = ls.get('theme', 'auto'); }
async function boot() {
  applyTheme();
  try {
    const m = await get('meta.json'), age = (Date.now() - new Date(m.updated_at)) / 36e5;
    $('#status').innerHTML = `Bijgewerkt ${fd(m.updated_at)}<br>bron: Voetbal Vlaanderen (officieel)`;
    let b = '';
    if (age > 12) b += `<div class='note'>De gegevens zijn ${Math.round(age)} uur oud. De automatische update liep mogelijk niet.</div>`;
    if (m.errors && m.errors.length) b += `<div class='note'>Bij de laatste update gaf een deel van de bron een fout; sommige gegevens kunnen ontbreken.</div>`;
    $('#banner').innerHTML = b;
    get('prediction_history.json').then(h => { window.__hist = h; }).catch(() => {});
  } catch (e) { $('#status').textContent = 'geen gegevens'; }
  window.addEventListener('hashchange', route); route();
  if ('serviceWorker' in navigator && location.protocol.startsWith('http')) navigator.serviceWorker.register('sw.js').catch(() => {});
}
boot();
