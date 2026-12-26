// ============================================================ skin picker (knife, gloves, agents, guns)
// The picks are saved in S.style.skin and written into DemoTools2's own DemoTools2.cfg by the app
// (skins.py) right before CS2 starts, so nobody has to open DemoTools2's Insert menu.
//
//   S.style.skin = { on, any_model, everyone: LOADOUT|null, players: {steamid: {name, loadout}}, presets: {name: LOADOUT} }
//   LOADOUT      = { t: {slot: item}, ct: {slot: item} }      slot = 'knife' | 'gloves' | 'agent' | 'gun:<definition index>'
//   item         = { def, paint, wear, seed, st (-1 = no StatTrak, else kills), name }     agent: { path }

const SK = { cat: null, target: null, side: 't', both: true, preset: '' };
const WEARS = [['FN', 0, 0.07], ['MW', 0.07, 0.15], ['FT', 0.15, 0.38], ['WW', 0.38, 0.45], ['BS', 0.45, 1]];
const WEAR_NAMES = { FN: 'Factory New', MW: 'Minimal Wear', FT: 'Field-Tested', WW: 'Well-Worn', BS: 'Battle-Scarred' };

async function skinCatalogue() {
  if (SK.cat) return SK.cat;
  const r = await fetch('/web/assets/items.json');
  if (!r.ok) throw new Error('The item list (web/assets/items.json) is missing.');
  const c = await r.json();
  c.byDef = Object.fromEntries(c.weapons.map(w => [w.d, w]));
  SK.cat = c;
  return c;
}
const skImg = i => (!i ? '' : /^https?:/.test(i) ? i : SK.cat.img_prefix + i);
const skPic = (i, cls = '') => (i ? `<img class="${cls}" loading="lazy" src="${esc(skImg(i))}" alt="" onerror="this.style.visibility='hidden'">` : '');
const skFinish = (def, paint) => (SK.cat.skins[def] || []).find(f => f.p === paint);
const skOther = side => (side === 't' ? 'ct' : 't');
const skEmpty = () => ({ t: {}, ct: {} });

// ---- reading and changing the loadout being edited
function skLoadout(create = false) {
  const sk = S.style.skin;
  if (SK.target === 'everyone') { if (!sk.everyone && create) sk.everyone = skEmpty(); return sk.everyone; }
  let p = sk.players[SK.target];
  if (!p && create) p = sk.players[SK.target] = { name: playerName(SK.target), loadout: skEmpty() };
  return p && p.loadout;
}
const playerName = sid => (S.demo?.players.find(p => p.steamid === sid)?.name) || S.style.skin.players[sid]?.name || 'player';
const skGet = slot => skLoadout()?.[SK.side]?.[slot];
function skSet(slot, item) {
  const lo = skLoadout(true);
  const sides = slot === 'agent' || !SK.both ? [SK.side] : ['t', 'ct'];
  for (const sd of sides) { if (item) lo[sd][slot] = clone(item); else delete lo[sd][slot]; }
  if (SK.target !== 'everyone') S.style.skin.players[SK.target].name = playerName(SK.target);
  persist();
}
const skCount = lo => (lo ? Object.keys(lo.t).length + Object.keys(lo.ct).length : 0);
function skTitle(slot, item) {
  if (!item) return '';
  if (slot === 'agent') return SK.cat.agents.find(a => a.p === item.path)?.n || item.path;
  const w = SK.cat.byDef[item.def], f = skFinish(item.def, item.paint);
  return `${w ? w.n : item.def} | ${f ? f.n : item.paint}${item.st >= 0 ? ' (StatTrak)' : ''}`;
}
function skItemImg(slot, item) {
  if (!item) return '';
  if (slot === 'agent') return SK.cat.agents.find(a => a.p === item.path)?.i || '';
  return skFinish(item.def, item.paint)?.i || '';
}
function skinSummary(st) {
  if (!st.skin.on) return 'Off';
  const n = Object.values(st.skin.players).filter(p => skCount(p.loadout)).length + (skCount(st.skin.everyone) ? 1 : 0);
  return n ? `On \u00b7 ${n} loadout${n > 1 ? 's' : ''}` : 'On \u00b7 nothing picked';
}

// ---- the main dialog
async function skinDialog() {
  try { await skinCatalogue(); } catch (e) { return fail(e); }
  const sk = S.style.skin;
  if (!SK.target || (SK.target !== 'everyone' && !S.demo?.players.some(p => p.steamid === SK.target) && !sk.players[SK.target])) {
    SK.target = S.player || 'everyone';
  }
  let root;
  const m = modal({
    title: 'Skin changer', wide: true, onClose: () => { persist(); S.tab === 'gen' && renderGenerator(); },
    body: '<div id="sk-body"></div>',
    actions: [{ label: 'Confirm', primary: true }],
    onOpen: mm => { root = $('#sk-body', mm.body); draw(); },
  });

  function draw() {
    const lo = skLoadout() || skEmpty();
    const players = (S.demo?.players || []).map(p => ({ steamid: p.steamid, name: p.name }));
    for (const [sid, p] of Object.entries(sk.players)) if (skCount(p.loadout) && !players.some(q => q.steamid === sid)) players.push({ steamid: sid, name: p.name, away: true });
    const tab = (id, label, count, extra = '') => `<div class="chip ${SK.target === id ? 'on' : ''}" data-tg="${id}" title="${esc(label)}">${id === 'everyone' ? '' : avatar(label, id, 22)}<span class="nm">${esc(label)}</span>${count ? '<i class="dot"></i>' : ''}${extra}</div>`;
    const card = (slot, title, sub) => {
      const it = lo[SK.side][slot];
      return `<div class="sk-card ${it ? 'set' : ''}" data-slot="${slot}"><div class="sk-pic">${skPic(skItemImg(slot, it)) || '<span class="sk-ph">+</span>'}</div><b>${esc(title)}</b><small>${esc(it ? skTitle(slot, it) : sub)}</small>${it ? '<button class="sk-x" data-rm="' + slot + '" title="Remove">\u00d7</button>' : ''}</div>`;
    };
    const guns = Object.keys(lo[SK.side]).filter(s => s.startsWith('gun:')).sort((a, b) => SK.cat.byDef[a.slice(4)].n.localeCompare(SK.cat.byDef[b.slice(4)].n));
    const dll = S.cfg.skin_dll_path;
    root.innerHTML = `
      <div class="sk-top">
        <label class="check"><input type="checkbox" data-k="style.skin.on"> Use these skins in renders</label>
        <span class="sk-state ${dll ? 'ok' : 'bad'}">${dll ? 'DemoTools2.dll chosen' : 'Choose DemoTools2.dll below'}</span>
      </div>
      <details class="sk-about" ${dll ? '' : 'open'}><summary>DemoTools2.dll and how this works</summary>
        <div class="note info" style="margin:8px 0">Skins come from <b>DemoTools2</b> by janglijoshi (free, MIT licence, <span class="mono">github.com/janglijoshi/DemoTools2</span>), a DLL that HLAE loads into CS2. cs-clipper Studio does <b>not</b> include it: download <span class="mono">DemoTools2.dll</span> from its Releases page, keep it in a folder of its own and choose it here. Before each render this app writes your picks into the <span class="mono">DemoTools2.cfg</span> next to the DLL (the original is kept as <span class="mono">DemoTools2.cfg.cs-clipper-backup</span>), so you never need DemoTools2's own Insert menu. Its own window still works if you want it.</div>
        <label class="field">Path to DemoTools2.dll<div class="row"><input type="text" data-k="cfg.skin_dll_path" placeholder="C:\\Tools\\DemoTools2\\DemoTools2.dll"><button class="btn" id="sk-b">Browse</button></div></label>
        <div class="muted" style="margin-top:8px;font-size:12px">A DLL runs inside the game with full access to it, so only use files you trust, and only with this app's <span class="mono">-insecure</span> recordings, never online. If skins do not show up, DemoTools2 writes <span class="mono">DemoTools2.log</span> next to the DLL; it says what it could not apply. Skins appear on players that are in the demo: the picks are saved per player (Steam ID), so they work again in every demo that player is in.</div>
      </details>
      <div class="sk-presets">
        <select id="sk-preset"><option value="">No preset</option>${Object.keys(sk.presets).map(n => `<option ${SK.preset === n ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select>
        <span id="sk-psave"><button class="btn sm" id="sk-save">Save as preset</button>${SK.preset ? '<button class="btn sm" id="sk-del">Delete preset</button>' : ''}</span>
        <span class="grow"></span>
        ${SK.target !== 'everyone' ? '<button class="btn sm" id="sk-toall" title="Players without their own loadout get this one">Use for everyone</button>' : ''}
        <button class="btn sm" id="sk-clear">Clear this loadout</button>
      </div>
      <div class="sk-tabs">${tab('everyone', 'Everyone', skCount(sk.everyone))}${players.map(p => tab(p.steamid, p.name, skCount(sk.players[p.steamid]?.loadout), p.away ? '<small class="muted">not in this demo</small>' : '')).join('')}</div>
      <div class="muted sk-who">${SK.target === 'everyone' ? 'Used for every player in the demo who has no loadout of their own.' : 'These picks follow this player (by Steam ID) into every demo.'}</div>
      <div class="section-title">Knife / Gloves / Agents</div>
      <div class="sk-cards">
        ${card('knife', 'Knife', 'Not selected')}${card('gloves', 'Gloves', 'Not selected')}${card('agent', SK.side === 't' ? 'T Agent' : 'CT Agent', 'Not selected')}
      </div>
      <div class="section-title" style="margin-top:16px">Weapons</div>
      <div class="sk-cards">${guns.map(s => card(s, SK.cat.byDef[s.slice(4)].n, '')).join('')}<div class="sk-card add" id="sk-add"><div class="sk-pic"><span class="sk-ph">+</span></div><b>Add weapon</b></div></div>
      <div class="sk-bar">
        <div class="seg"><button data-sd="t" class="${SK.side === 't' ? 'on' : ''}">T</button><button data-sd="ct" class="${SK.side === 'ct' ? 'on' : ''}">CT</button></div>
        <label class="check"><input type="checkbox" id="sk-both" ${SK.both ? 'checked' : ''}> Apply to both sides</label>
        <span class="grow"></span>
        <label class="check" title="DemoTools2 normally only swaps in knives, gloves and agents that somebody in the demo already has. This lets it add the others too. That is the part of DemoTools2 that is least reliable: on some demo versions it can crash CS2 (it then remembers that and stops trying)."><input type="checkbox" data-k="style.skin.any_model"> Allow models nobody in the demo has</label>
        <button class="btn sm" id="sk-cfg">Show config file</button>
      </div>`;
    wire(root, k => { if (k === 'style.skin.on' || k === 'cfg.skin_dll_path') draw(); });
    $('#sk-b', root).onclick = async () => {
      const p = await pickFile('file', 'Choose DemoTools2.dll', [['DLL', '*.dll']]);
      if (p) { S.cfg.skin_dll_path = p; persistCfg(); if (/demotools2/i.test(p)) { sk.on = true; persist(); } draw(); }
    };
    $$('[data-tg]', root).forEach(c => c.onclick = () => { SK.target = c.dataset.tg; SK.preset = ''; draw(); });
    $$('[data-sd]', root).forEach(b => b.onclick = () => { SK.side = b.dataset.sd; draw(); });
    $('#sk-both', root).onchange = e => { SK.both = e.target.checked; };
    $$('.sk-card[data-slot]', root).forEach(c => c.onclick = e => {
      if (e.target.closest('[data-rm]')) return;
      const slot = c.dataset.slot;
      slot === 'agent' ? agentPicker(draw) : finishPicker({ slot, onDone: draw });
    });
    $$('[data-rm]', root).forEach(b => b.onclick = () => { skSet(b.dataset.rm, null); draw(); });
    $('#sk-add', root).onclick = () => finishPicker({ slot: 'gun', onDone: draw });
    $('#sk-clear', root).onclick = () => {
      if (SK.target === 'everyone') sk.everyone = null; else delete sk.players[SK.target];
      SK.preset = ''; persist(); draw();
    };
    const toall = $('#sk-toall', root);
    if (toall) toall.onclick = () => { sk.everyone = clone(skLoadout(true)); persist(); toast('Everyone without their own loadout now gets this one'); draw(); };
    $('#sk-preset', root).onchange = e => {
      SK.preset = e.target.value;
      if (SK.preset) { const lo2 = clone(sk.presets[SK.preset]); if (SK.target === 'everyone') sk.everyone = lo2; else sk.players[SK.target] = { name: playerName(SK.target), loadout: lo2 }; persist(); }
      draw();
    };
    $('#sk-save', root).onclick = () => {
      const box = $('#sk-psave', root);
      box.innerHTML = '<input type="text" id="sk-pn" placeholder="Preset name" style="width:160px;height:30px"> <button class="btn sm primary" id="sk-pok">Save</button>';
      const inp = $('#sk-pn', root); inp.focus();
      const ok = () => {
        const n = inp.value.trim().slice(0, 40); if (!n) return draw();
        if (!skCount(skLoadout())) { toast('Pick something first'); return draw(); }
        sk.presets[n] = clone(skLoadout()); SK.preset = n; persist(); toast(`Preset "${n}" saved`); draw();
      };
      $('#sk-pok', root).onclick = ok; inp.onkeydown = e => { if (e.key === 'Enter') ok(); };
    };
    const del = $('#sk-del', root);
    if (del) del.onclick = () => { delete sk.presets[SK.preset]; SK.preset = ''; persist(); draw(); };
    $('#sk-cfg', root).onclick = showSkinConfig;
  }
}

async function showSkinConfig() {
  const skin = S.style.skin;
  const players = S.demo ? S.demo.players.map(p => ({ steamid: p.steamid, name: p.name }))
    : Object.entries(skin.players).map(([steamid, v]) => ({ steamid, name: v.name }));
  let text;
  try { text = (await api('/api/skins/preview', { skin, players })).text; } catch (e) { return fail(e); }
  modal({
    title: 'DemoTools2.cfg that the next render writes', wide: true,
    body: `<p class="muted" style="margin-top:0">${S.demo ? 'For the players of the demo that is open.' : 'No demo is open, so this shows the saved players only.'} The real file also keeps whatever DemoTools2 already wrote there.</p><pre class="sk-pre">${esc(text)}</pre>`,
    actions: [{ label: 'Close', primary: true }],
  });
}

// ---- picking a knife / gloves / gun finish
function finishPicker({ slot, onDone }) {
  const cat = SK.cat;
  const cur = slot === 'gun' ? null : skGet(slot);
  const groupOf = slot === 'knife' ? ['Knives'] : slot === 'gloves' ? ['Gloves'] : ['Pistols', 'Rifles', 'SMGs', 'Heavy'];
  const models = cat.weapons.filter(w => groupOf.includes(w.g));
  let def = cur ? cur.def : null, paint = cur ? cur.paint : null, q = '';
  let wear = cur ? cur.wear : 0.0001, seed = cur ? cur.seed : 1, st = cur ? cur.st : -1, tag = cur ? cur.name : '';
  const lockedModel = slot.startsWith('gun:');
  if (lockedModel) { const c = skGet(slot); def = c.def; paint = c.paint; wear = c.wear; seed = c.seed; st = c.st; tag = c.name; }
  let R;
  const title = slot === 'knife' ? 'Choose a knife' : slot === 'gloves' ? 'Choose gloves' : lockedModel ? 'Change the finish' : 'Add a weapon';
  modal({
    title, wide: true,
    body: `<div class="pk ${lockedModel ? 'one' : ''}">
        ${lockedModel ? '' : '<div class="pk-models" id="pk-models"></div>'}
        <div class="pk-main"><input type="search" id="pk-q" placeholder="Search finishes (name)"><div class="pk-grid" id="pk-grid"></div></div>
      </div><div class="pk-detail" id="pk-detail"></div>`,
    actions: [{ label: 'Select', primary: true, fn: () => {
      if (def == null || paint == null) { toast('Pick a model and a finish first'); return false; }
      const f = skFinish(def, paint);
      const wr = Math.min(f.hi, Math.max(f.lo, wear));
      skSet(slot === 'gun' ? 'gun:' + def : slot, { def, paint, wear: wr, seed, st: f.st ? st : -1, name: tag.trim().slice(0, 20) });
      onDone && onDone();
    } }],
    onOpen: m => { R = m.body; drawModels(); drawGrid(); drawDetail(); $('#pk-q', R).oninput = e => { q = e.target.value.trim().toLowerCase(); drawGrid(); }; },
  });

  function drawModels() {
    const box = $('#pk-models', R); if (!box) return;
    let last = '';
    box.innerHTML = models.map(w => (w.g !== last ? (last = w.g, `<div class="pk-grp">${w.g}</div>`) : '') + `<button class="pk-m ${w.d === def ? 'on' : ''}" data-d="${w.d}">${esc(w.n)}</button>`).join('');
    $$('[data-d]', box).forEach(b => b.onclick = () => { def = +b.dataset.d; paint = null; drawModels(); drawGrid(); drawDetail(); });
  }
  function drawGrid() {
    const grid = $('#pk-grid', R);
    if (def == null) { grid.innerHTML = '<div class="muted" style="padding:20px">Pick a model on the left first.</div>'; return; }
    const rows = (cat.skins[def] || []).filter(f => !q || f.n.toLowerCase().includes(q));
    grid.innerHTML = rows.map(f => `<button class="pk-f ${f.p === paint ? 'on' : ''}" data-p="${f.p}" style="--rc:${f.c}" title="${esc(f.n)}">${skPic(f.i)}<span>${esc(f.n)}</span></button>`).join('') || '<div class="muted" style="padding:20px">No finish matches.</div>';
    $$('[data-p]', grid).forEach(b => b.onclick = () => {
      paint = +b.dataset.p;
      const f = skFinish(def, paint);
      wear = Math.min(f.hi, Math.max(f.lo, wear, f.lo + 0.0001));
      if (!f.st) st = -1;
      drawGrid(); drawDetail();
    });
  }
  function drawDetail() {
    const box = $('#pk-detail', R);
    const f = paint != null ? skFinish(def, paint) : null;
    if (!f) { box.innerHTML = '<span class="muted">Pick a finish to set its wear, pattern and name tag.</span>'; return; }
    const w = cat.byDef[def];
    box.innerHTML = `<div class="pk-sel">${skPic(f.i)}<div><b>${esc(w.n)} | ${esc(f.n)}</b><small class="muted">Float range ${f.lo} - ${f.hi}</small></div></div>
      <div class="pk-ctl"><div class="wearbtns">${WEARS.map(([k, a, b]) => { const lo = Math.max(a, f.lo), hi = Math.min(b, f.hi); return `<button class="btn sm" data-w="${k}" ${lo >= hi ? 'disabled' : ''} title="${WEAR_NAMES[k]}">${k}</button>`; }).join('')}</div>
        <label class="field">Wear<div class="row"><input type="range" id="pk-wr" min="${f.lo}" max="${f.hi}" step="0.0001" value="${wear}"><input type="number" id="pk-wn" min="${f.lo}" max="${f.hi}" step="0.0001" value="${wear}" style="width:96px"></div></label></div>
      <div class="pk-ctl"><label class="field">Pattern seed (0 - 1000)<div class="row"><input type="number" id="pk-sd" min="0" max="1000" step="1" value="${seed}" style="width:96px"><button class="btn sm" id="pk-rnd" title="Random pattern">Random</button></div></label>
        <label class="field">Name tag (optional, 20 letters)<input type="text" id="pk-nt" maxlength="20" value="${esc(tag)}"></label></div>
      <div class="pk-ctl">${f.st ? `<label class="check"><input type="checkbox" id="pk-st" ${st >= 0 ? 'checked' : ''}> StatTrak\u2122</label><label class="field">Kills counted<input type="number" id="pk-sk" min="0" max="999999" value="${st >= 0 ? st : 0}" ${st >= 0 ? '' : 'disabled'} style="width:110px"></label>` : '<span class="muted">This finish has no StatTrak\u2122.</span>'}</div>`;
    const setWear = v => { wear = Math.min(f.hi, Math.max(f.lo, +v || 0)); $('#pk-wr', box).value = wear; $('#pk-wn', box).value = wear; };
    $('#pk-wr', box).oninput = e => setWear(e.target.value);
    $('#pk-wn', box).onchange = e => setWear(e.target.value);
    $$('[data-w]', box).forEach(b => b.onclick = () => { const [, a, c] = WEARS.find(x => x[0] === b.dataset.w); setWear((Math.max(a, f.lo) + Math.min(c, f.hi)) / 2); });
    $('#pk-sd', box).onchange = e => { seed = Math.min(1000, Math.max(0, Math.round(+e.target.value || 0))); e.target.value = seed; };
    $('#pk-rnd', box).onclick = () => { seed = 1 + Math.floor(Math.random() * 1000); $('#pk-sd', box).value = seed; };
    $('#pk-nt', box).oninput = e => { tag = e.target.value.replace(/[\r\n]/g, ' '); };
    const stb = $('#pk-st', box);
    if (stb) {
      stb.onchange = () => { st = stb.checked ? +$('#pk-sk', box).value || 0 : -1; $('#pk-sk', box).disabled = !stb.checked; };
      $('#pk-sk', box).oninput = e => { if (stb.checked) st = Math.max(0, Math.round(+e.target.value || 0)); };
    }
  }
}

// ---- picking an agent (T agents on the T side, CT agents on the CT side)
function agentPicker(onDone) {
  const side = SK.side, list = SK.cat.agents.filter(a => a.t === side);
  let q = '';
  const cur = skGet('agent');
  let box, close;
  modal({
    title: side === 't' ? 'Choose a T agent' : 'Choose a CT agent', wide: true,
    body: `<input type="search" id="ag-q" placeholder="Search agents"><div class="pk-grid ag" id="ag-grid"></div><div class="muted" style="margin-top:10px;font-size:12px">Agents are set per side. Their model replaces the player's while they play ${side === 't' ? 'T' : 'CT'}.</div>`,
    actions: [],
    onOpen: m => {
      box = m.body; close = m.close; draw();
      $('#ag-q', box).oninput = e => { q = e.target.value.trim().toLowerCase(); draw(); };
    },
  });
  function draw() {
    const g = $('#ag-grid', box);
    g.innerHTML = list.filter(a => !q || a.n.toLowerCase().includes(q)).map(a => `<button class="pk-f ${cur && cur.path === a.p ? 'on' : ''}" data-a="${esc(a.p)}" style="--rc:${a.c}" title="${esc(a.n)}">${skPic(a.i)}<span>${esc(a.n)}</span></button>`).join('') || '<div class="muted" style="padding:20px">No agent matches.</div>';
    $$('[data-a]', g).forEach(b => b.onclick = () => { skSet('agent', { path: b.dataset.a }); close(); onDone && onDone(); });
  }
}
