/* moments.js - the parts of the sequence editor that add something to a clip:
 *   effects at one kill or for the whole clip (clip.fx, played by moments.py)
 *   the cinematic camera shot of a clip      (clip.cine, played by cinematic.py)
 * The kinds of effects and their settings come from moments.py (S.meta.fx), so a new kind shows up here by itself. */

const FX_ICON = { xray: 'eye', slowmo: 'clock', zoom: 'search', look: 'palette', hud: 'hide', cmd: 'code', cine: 'cam' };
const fxKind = k => S.meta.fx.kinds[k];
const fxOf = c => (c.fx || []).filter(f => fxKind(f.kind));
const fxCount = kind => S.clips.reduce((n, c) => n + fxOf(c).filter(f => f.kind === kind).length, 0);

// ------------------------------------------------------------ when does it happen
function fxWindow(c, f) {                                // same as resolve() in moments.py: [first tick, last tick], null = outside the clip
  if (f.tick == null) return [c.start_tick, c.end_tick];
  const k = fxKind(f.kind), a = Math.max(c.start_tick, f.tick - Math.round((f.before ?? k.before) * TICK)), b = Math.min(c.end_tick, f.tick + Math.round((f.after ?? k.after) * TICK));
  return b - a < 4 ? null : [a, b];
}
function cineWindow(c) {                                 // same as window() in cinematic.py
  const cn = c.cine, shot = cn && S.meta.cinematic_shots.find(s => s.id === cn.shot); if (!shot) return null;
  const s = c.start_tick, e = c.end_tick, n = Math.round((cn.seconds || shot.seconds) * TICK), w = cn.where || shot.where;
  let a = s, b = s + n;
  if (w === 'end') [a, b] = [e - n, e];
  else if (w === 'whole') [a, b] = [s, e];
  else if (w !== 'start') {
    const t = w.startsWith('kill:') ? +w.slice(5) : w === 'last_kill' ? (c.last_tick || Math.max(s, e - 2 * TICK)) : (c.first_tick || s + 2 * TICK);
    a = t - Math.floor(0.3 * n); b = a + n;
    if (w.startsWith('kill:') && (a >= e || b <= s)) [a, b] = [s, s + n];
  }
  a = Math.max(s, a); b = Math.min(e, b);
  if (b - a < TICK / 2) { b = Math.min(e, a + TICK / 2); a = Math.max(s, b - TICK / 2); }
  return [a, b];
}
function slowExtra(c) {                                  // seconds that slow motion adds to the finished clip
  let last = -Infinity, sum = 0;
  for (const f of fxOf(c).filter(x => x.kind === 'slowmo').map(x => ({ w: fxWindow(c, x), s: (x.speed ?? 50) / 100 })).filter(x => x.w).sort((x, y) => x.w[0] - y.w[0])) {
    const a = Math.max(f.w[0], last); if (f.w[1] <= a) continue;
    sum += (f.w[1] - a) / TICK * (1 / f.s - 1); last = f.w[1];
  }
  return sum;
}
const killName = (c, tick) => { const i = clipsKills(c).findIndex(k => k.tick === tick); return i < 0 ? 'a kill' : `kill ${i + 1}`; };
const fxDetail = f => ({ slowmo: `${f.speed ?? 50}%`, zoom: `${((f.amount ?? 160) / 100).toFixed(1)}\u00d7`, look: S.meta.fx.looks[f.preset] || '' }[f.kind] || '');
const shotName = c => S.meta.cinematic_shots.find(s => s.id === c.cine?.shot)?.name || '';
function whereNames(c) {                                 // the "when" choices of a shot, with this clip's own kills
  const kills = clipsKills(c).filter(k => k.tick >= c.start_tick && k.tick <= c.end_tick);
  return { ...S.meta.cinematic_where, ...Object.fromEntries(kills.map(k => [`kill:${k.tick}`, `Around ${killName(c, k.tick)} (${k.victim})`])) };
}

// ------------------------------------------------------------ pieces of the editor
function fxChips(c, list) {
  return list.map(f => `<button class="fxc" data-fx="${f.id}" data-kind="${f.kind}" title="Click to change">${I(FX_ICON[f.kind], 'sm')} ${esc(fxKind(f.kind).name)}${fxDetail(f) ? ` <small>${esc(fxDetail(f))}</small>` : ''}</button>`).join('');
}
function fxKillCell(c, tick, inside) {                   // the effects of one row in the kill list
  const shot = c.cine?.where === `kill:${tick}` ? `<button class="fxc" data-shot data-kind="cine" title="Click to change">${I('cam', 'sm')} ${esc(shotName(c))}</button>` : '';
  return `<div class="fxcell">${fxChips(c, fxOf(c).filter(f => f.tick === tick))}${shot}${inside ? `<button class="fxadd" data-fxadd="${tick}" title="Add an effect at this kill">${I('plus', 'sm')} Effect</button>` : ''}</div>`;
}
function fxBars(c, pct) {                                // the thin bars under a clip in the timeline: {html, rows}
  const all = fxOf(c).map(f => ({ w: fxWindow(c, f), id: f.id, kind: f.kind, name: fxKind(f.kind).name, drag: f.tick != null }));
  const cw = cineWindow(c); if (cw) all.unshift({ w: cw, id: '', kind: 'cine', name: shotName(c) });
  const ends = [];
  const html = all.filter(x => x.w).sort((x, y) => x.w[0] - y.w[0]).map(x => {
    let r = ends.findIndex(e => e <= x.w[0]); if (r < 0) r = ends.length;
    ends[r] = x.w[1];
    return `<div class="fxb" data-kind="${x.kind}" data-clip="${c.id}" data-bar="${x.id}" style="left:${pct(x.w[0])}%;width:${(pct(x.w[1]) - pct(x.w[0])).toFixed(3)}%;top:${55 + r * 17}px" title="${esc(x.name)} \u00b7 ${secs(x.w[1] - x.w[0]).toFixed(1)}s \u00b7 click to change${x.drag ? ', drag the ends to make it longer or shorter' : ''}">${x.drag ? '<i class="fl"></i>' : ''}${I(FX_ICON[x.kind], 'sm')}<span>${esc(x.name)}</span>${x.drag ? '<i class="fr"></i>' : ''}</div>`;
  }).join('');
  return { html, rows: ends.length };
}
function fxPanel(c) {                                    // below the kill list: whole-clip effects and the camera shot
  const cn = c.cine, w = cn && whereNames(c), def = cn && S.meta.cinematic_shots.find(s => s.id === cn.shot);
  const lost = fxOf(c).filter(f => f.tick != null && !fxWindow(c, f)).length;
  return `<div class="fxp"><div><div class="seq-h"><b>Effects for the whole clip</b></div><div class="fxcell">${fxChips(c, fxOf(c).filter(f => f.tick == null))}<button class="fxadd" data-fxadd="">${I('plus', 'sm')} Effect</button></div>
      ${lost ? `<div class="muted" style="font-size:11px;margin-top:6px">${lost} effect${lost > 1 ? 's belong' : ' belongs'} to a kill that is not in this clip, so ${lost > 1 ? 'they are' : 'it is'} skipped.</div>` : ''}</div>
    <div><div class="seq-h"><b>Cinematic camera shot</b></div><div class="fxcell">${cn && def ? `<button class="fxc" data-shot data-kind="cine">${I('cam', 'sm')} ${esc(def.name)}</button><span class="muted">${esc(w[cn.where || def.where] || '')} \u00b7 ${cn.seconds || def.seconds}s</span>
        <button class="btn sm" data-shot-tweak>${cineTweaked(cn) ? 'Tweaked' : 'Tweak'}</button><button class="btn sm" data-shot-off>${I('trash', 'sm')} Remove</button>` : `<button class="fxadd" data-shot>${I('plus', 'sm')} Choose a shot</button><span class="muted">The camera leaves his eyes for a few seconds.</span>`}</div></div></div>`;
}
function wireFx(card, c, i) {
  $$('[data-fxadd]', card).forEach(b => b.onclick = () => fxMenu(b, c, b.dataset.fxadd === '' ? null : +b.dataset.fxadd));
  $$('.fxc[data-fx]', card).forEach(b => b.onclick = () => fxDialog(c, c.fx.find(f => f.id === b.dataset.fx)));
  $$('[data-shot]', card).forEach(b => b.onclick = () => shotDialog(c));
  const tw = $('[data-shot-tweak]', card), off = $('[data-shot-off]', card);
  if (tw) tw.onclick = () => cineTweakDialog(i);
  if (off) off.onclick = () => seqEdit(`Clip ${i + 1}: camera shot removed`, () => { delete c.cine; });
}
function dragFx(e, bar, inner, span) {                   // timeline: click a bar to change it, drag its ends to change the length
  const c = S.clips.find(x => x.id === bar.dataset.clip), f = (c.fx || []).find(x => x.id === bar.dataset.bar);
  const open = () => { S.clipSel = c.id; seqRefresh(); f ? fxDialog(c, f) : shotDialog(c); };
  const side = e.target.classList.contains('fl') ? 'before' : e.target.classList.contains('fr') ? 'after' : null;
  e.preventDefault();
  if (!side || !f) { bar.onpointerup = () => { bar.onpointerup = null; open(); }; return; }
  const ppt = inner.getBoundingClientRect().width / span, x0 = e.clientX, k = fxKind(f.kind), v0 = f[side] ?? k[side], w0 = fxWindow(c, f);
  let v = v0;
  bar.setPointerCapture(e.pointerId);
  bar.onpointermove = ev => {
    v = Math.min(30, Math.max(0, Math.round((v0 + (ev.clientX - x0) / ppt / TICK * (side === 'before' ? -1 : 1)) * 10) / 10));
    const w = fxWindow(c, { ...f, [side]: v }) || w0;
    bar.style.left = `${(w[0] - +inner.dataset.t0) / span * 100}%`; bar.style.width = `${(w[1] - w[0]) / span * 100}%`;
    $('span', bar).textContent = `${secs(w[1] - w[0]).toFixed(1)}s`;
  };
  bar.onpointerup = bar.onpointercancel = () => {
    bar.onpointermove = bar.onpointerup = bar.onpointercancel = null; S.clipSel = c.id;
    if (v === v0) seqRefresh(); else seqEdit(`${k.name}: ${v}s ${side} ${killName(c, f.tick)}`, () => { f[side] = v; });
  };
}

// ------------------------------------------------------------ dialogs
function fxMenu(anchor, c, tick) {
  $('.popover')?.remove();
  const p = document.createElement('div'); p.className = 'popover fxmenu';
  p.innerHTML = Object.entries(S.meta.fx.kinds).map(([k, v]) => `<button data-add="${k}">${I(FX_ICON[k] || 'wand')}<span><b>${esc(v.name)}</b><small>${esc(v.blurb)}</small></span></button>`).join('')
    + (tick != null ? `<button data-add="cine">${I('cam')}<span><b>Cinematic shot</b><small>The camera leaves his eyes around this kill. One per clip.</small></span></button>` : '');
  document.body.appendChild(p);
  const r = anchor.getBoundingClientRect(), h = p.offsetHeight;
  p.style.position = 'fixed'; p.style.left = `${Math.max(10, Math.min(r.left, innerWidth - p.offsetWidth - 10))}px`;
  p.style.top = `${r.bottom + 8 + h < innerHeight ? r.bottom + 8 : Math.max(10, r.top - h - 8)}px`;
  const close = () => { p.remove(); document.removeEventListener('mousedown', away); document.removeEventListener('keydown', key); };
  const away = e => { if (!p.contains(e.target)) close(); }, key = e => { if (e.key === 'Escape') close(); };
  setTimeout(() => { document.addEventListener('mousedown', away); document.addEventListener('keydown', key); }, 0);
  $$('[data-add]', p).forEach(b => b.onclick = () => {
    close();
    if (b.dataset.add === 'cine') shotDialog(c, tick);
    else fxDialog(c, { id: 'f' + Date.now().toString(36) + Math.floor(Math.random() * 1e3), kind: b.dataset.add, tick }, true);
  });
}
const xrayOptions = () => `<div class="grid2 xr-live"><label class="field">HUD while X-ray is on<select data-x="hud">${Object.entries(S.meta.fx.xray_hud).map(([k, v]) => `<option value="${k}" ${S.style.xray.hud === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></label>
    <label class="field">How<select data-x="method"><option value="take">Record those parts again (recommended)</option><option value="live" ${S.style.xray.method === 'live' ? 'selected' : ''}>Keep the live HUD (experiment)</option></select></label></div>
  <div class="muted xr-live" style="font-size:11.5px">CS2 can't draw X-ray under the live-player HUD. The app therefore records the X-ray parts once more in a second CS2 session and blends them in (X-ray for the whole video means this HUD for the whole video). The experiment tries to force the outline in one go and may show nothing.</div>`;
function wireXray(root) {
  const live = S.style.hud_style === 'live';
  $$('.xr-live', root).forEach(el => { el.hidden = !live; });
  const sync = () => { const h = $('[data-x=hud]', root); if (h) h.disabled = S.style.xray.method === 'live'; };
  $$('[data-x]', root).forEach(el => el.onchange = () => { S.style.xray[el.dataset.x] = el.value; persist(); sync(); });
  sync();
}
function fxDialog(c, f, isNew) {
  const k = fxKind(f.kind), i = seqIndex(c.id), kills = clipsKills(c).filter(x => x.tick >= c.start_tick && x.tick <= c.end_tick);
  const num = (key, label, v, min, max, step, unit) => `<label class="field" data-row="${key}">${label}<div class="slider"><input type="range" data-v="${key}" min="${min}" max="${max}" step="${step}" value="${v}"><output>${v}</output></div>${unit ? `<span class="muted" style="font-size:11px">${unit}</span>` : ''}</label>`;
  const old = f.tick != null && !kills.some(x => x.tick === f.tick) ? `<option value="${f.tick}" selected>A kill outside this clip</option>` : '';
  modal({
    title: `${k.name} \u00b7 clip ${i + 1}`,
    body: `<div class="col" style="gap:12px"><div class="muted">${esc(k.blurb)}</div>
      <label class="field">When<select id="fx-when">${old}${kills.map((x, j) => `<option value="${x.tick}" ${x.tick === f.tick ? 'selected' : ''}>${killName(c, x.tick)[0].toUpperCase() + killName(c, x.tick).slice(1)} \u00b7 ${esc(wname(x.weapon))} \u2192 ${esc(x.victim)}</option>`).join('')}<option value="" ${f.tick == null ? 'selected' : ''}>The whole clip</option></select></label>
      ${num('before', 'Starts before the kill', f.before ?? k.before, 0, 10, 0.1, 'seconds')}${num('after', 'Ends after the kill', f.after ?? k.after, 0, 10, 0.1, 'seconds')}
      ${f.kind === 'look' ? `<label class="field">Look<select id="fx-look">${Object.entries(S.meta.fx.looks).map(([v, n]) => `<option value="${v}" ${(f.preset || 'mono') === v ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></label>` : ''}
      ${Object.entries(k.extra).map(([key, x]) => num(key, x.label, f[key] ?? x.def, x.min, x.max, 5, f.kind === 'slowmo' ? 'percent of normal speed. The clip is recorded with more frames, so it stays smooth.' : 'percent')).join('')}
      ${f.kind === 'cmd' ? `<label class="field">When it starts<textarea rows="3" id="fx-start" placeholder="one command per line, e.g. mirv_fov 70">${esc(f.start || '')}</textarea></label><label class="field">When it ends<textarea rows="3" id="fx-end" placeholder="put things back, e.g. mirv_fov default">${esc(f.end || '')}</textarea></label><div class="muted" style="font-size:11.5px">CS2 and HLAE console commands, exactly as you type them. Quotes can't be used. If you change a setting at the start, change it back at the end.</div>` : ''}
      ${f.kind === 'xray' ? xrayOptions() : ''}
      ${kills.length > 1 ? `<label class="check"><input type="checkbox" id="fx-all"> ${isNew ? 'Add' : 'Copy'} this to every kill in the clip</label>` : ''}</div>`,
    actions: [...(isNew ? [] : [{ label: 'Remove', fn: () => { seqEdit(`Clip ${i + 1}: ${k.name} removed`, () => { c.fx = c.fx.filter(x => x.id !== f.id); }); } }]), { label: isNew ? 'Add' : 'Done', primary: true, fn: () => {
      const m = $('#overlay-root .scrim:last-child'), v = { id: f.id, kind: f.kind }, when = $('#fx-when', m).value;
      v.tick = when === '' ? null : +when;
      $$('[data-v]', m).forEach(r => { if (v.tick != null || !['before', 'after'].includes(r.dataset.v)) v[r.dataset.v] = +r.value; });
      if (f.kind === 'look') v.preset = $('#fx-look', m).value;
      if (f.kind === 'cmd') { v.start = $('#fx-start', m).value; v.end = $('#fx-end', m).value; }
      const list = [v], all = $('#fx-all', m)?.checked && v.tick != null;
      if (all) kills.filter(x => x.tick !== v.tick).forEach((x, n) => list.push({ ...v, id: `${f.id}-${n}${Math.floor(Math.random() * 1e3)}`, tick: x.tick }));
      seqEdit(`Clip ${i + 1}: ${k.name} ${all ? 'at every kill' : v.tick == null ? 'for the whole clip' : 'at ' + killName(c, v.tick)}`, () => {
        const rest = fxOf(c).filter(x => x.id !== f.id && !(all && x.kind === f.kind && list.some(n => n.tick === x.tick)));      // "every kill" replaces, it doesn't pile up
        c.fx = [...rest, ...list];
      });
    } }],
    onOpen: m => {
      const when = $('#fx-when', m.el), sync = () => { ['before', 'after'].forEach(x => { $(`[data-row=${x}]`, m.el).hidden = when.value === ''; }); const a = $('#fx-all', m.el); if (a) a.closest('label').hidden = when.value === ''; };
      when.onchange = sync; sync();
      $$('input[type=range]', m.el).forEach(r => r.oninput = () => { r.closest('.slider').querySelector('output').textContent = r.value; });
      if (f.kind === 'xray') wireXray(m.el);
    },
  });
}

// ------------------------------------------------------------ cinematic shots
/** Pick the shot of one clip. tick = "around this kill". */
function shotDialog(c, tick) {
  const i = seqIndex(c.id), shots = S.meta.cinematic_shots, cams = S.meta.cinematic_camera, cs = S.style.cinematic;
  let cn = c.cine ? clone(c.cine) : null;
  const pick = s => { cn = { ...(cn?.shot === s.id ? cn : {}), shot: s.id, seconds: cn?.shot === s.id ? cn.seconds : s.seconds, where: tick != null ? `kill:${tick}` : cn?.where || s.where }; };
  if (cn && tick != null) cn.where = `kill:${tick}`;
  modal({
    title: `Cinematic shot \u00b7 clip ${i + 1}`, wide: true,
    body: `<div class="shot-set" id="sh-set"></div><div class="cine-grid pickable">${shots.map(s => `<button class="cine-card" data-pickshot="${s.id}"><div class="cine-pic" data-pic="${s.id}"></div><b>${esc(s.name)}</b><div class="muted">${esc(s.blurb)}</div></button>`).join('')}</div>
      <label class="check" style="margin-top:14px"><input type="checkbox" id="sh-all"> Use this shot on every clip</label>`,
    actions: [{ label: 'Settings for all shots', fn: () => { cineAllDialog(); return false; } }, ...(c.cine ? [{ label: 'Remove', fn: () => { seqEdit(`Clip ${i + 1}: camera shot removed`, () => { delete c.cine; }); } }] : []),
      { label: 'Done', primary: true, fn: () => {
        if (!cn) return;
        const all = $('#sh-all').checked;
        seqEdit(all ? `${shots.find(s => s.id === cn.shot).name} on every clip` : `Clip ${i + 1}: ${shots.find(s => s.id === cn.shot).name}`, () => {
          (all ? S.clips : [c]).forEach(x => { x.cine = clone(cn); if (x !== c && (x.cine.where || '').startsWith('kill:')) x.cine.where = 'last_kill'; });
        });
      } }],
    onOpen: m => {
      const draw = () => {
        const s = cn && shots.find(x => x.id === cn.shot), w = whereNames(c);
        $$('[data-pickshot]', m.el).forEach(b => b.classList.toggle('on', b.dataset.pickshot === cn?.shot));
        $('#sh-set', m.el).innerHTML = s ? `<label class="field">When<select data-s="where">${Object.entries(w).map(([k, v]) => `<option value="${k}" ${(cn.where || s.where) === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></label>
          <label class="field">Length (seconds)<input type="number" data-s="seconds" min="1" max="30" step="0.5" value="${cn.seconds || s.seconds}"></label>
          <label class="field">Camera<select data-s="camera"><option value="">Default (${esc(s.victim || !cams[cs.camera] ? s.camera_name : cams[cs.camera])})</option>${Object.entries(cams).map(([k, v]) => `<option value="${k}" ${cn.camera === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></label>`
          : '<div class="muted">Pick a shot. The camera films him from outside for a few seconds, then goes back to his eyes.</div>';
        $$('[data-s]', m.el).forEach(el => el.onchange = () => {
          const k = el.dataset.s;
          if (k === 'seconds') cn.seconds = Math.min(30, Math.max(1, +el.value || 3)); else if (el.value) cn[k] = el.value; else delete cn[k];
          draw();
        });
      };
      draw();
      $$('[data-pickshot]', m.el).forEach(b => b.onclick = () => { pick(shots.find(s => s.id === b.dataset.pickshot)); draw(); m.body.scrollTo({ top: 0, behavior: 'smooth' }); });
      $$('[data-pic]', m.el).forEach(async el => { try { el.innerHTML = cineSvg(await cineSketch(el.dataset.pic, cs.distance, shots.find(s => s.id === el.dataset.pic).victim ? null : cs.camera)); } catch { /* the sketch is optional */ } });
    },
  });
}
function cineAllDialog() {
  modal({ title: 'Settings for all cinematic shots', wide: true, body: `<div class="grid3">${cineSettingsHtml()}</div>`, actions: [{ label: 'Done', primary: true }], onOpen: m => wire(m.body), onClose: () => persist() });
}
