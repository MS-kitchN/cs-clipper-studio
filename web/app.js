/* cs-clipper Studio - the interface. Plain JavaScript, no libraries.
   Sections: helpers - icons - state - theme - demos - players tab - generator tab - dialogs - queue - settings - boot */
'use strict';

// ============================================================ helpers
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const get = (o, p) => p.split('.').reduce((a, k) => (a == null ? a : a[k]), o);
const set = (o, p, v) => { const ks = p.split('.'); const last = ks.pop(); ks.reduce((a, k) => (a[k] ??= {}), o)[last] = v; };
const clone = o => JSON.parse(JSON.stringify(o));
const isObj = v => v && typeof v === 'object' && !Array.isArray(v);
const deepMerge = (a, b) => { for (const k in b) a[k] = isObj(b[k]) && isObj(a[k]) ? deepMerge(a[k], b[k]) : b[k]; return a; };
const mmss = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const bytes = n => (n >= 1e9 ? (n / 1e9).toFixed(2) + ' GB' : (n / 1e6).toFixed(n < 1e7 ? 1 : 0) + ' MB');
const hue = s => { let h = 0; for (const c of s) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
const TICK = 64;

async function api(path, body) {
  const opt = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  if ((r.headers.get('content-type') || '').includes('image')) return r.blob();
  let j; try { j = await r.json(); } catch { throw new Error('Server error ' + r.status); }
  if (!r.ok || j.error) throw new Error(j.error || 'Server error ' + r.status);
  return j;
}

function toast(msg, kind = '', action) {
  const t = document.createElement('div');
  t.className = 'toast ' + kind;
  t.innerHTML = `<span>${esc(msg)}</span>${action ? `<a>${esc(action.label)}</a>` : ''}`;
  if (action) $('a', t).onclick = () => { action.fn(); t.remove(); };
  $('#toasts').appendChild(t);
  setTimeout(() => t.remove(), action ? 7000 : 4200);
}
const fail = e => toast(e.message || String(e), 'bad');

// ============================================================ icons (simple strokes, drawn for this app)
const ICONS = {
  logo: '<path d="M5 5l14 7-14 7z"/>',
  film: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 4v16M17 4v16M3 9h4M3 15h4M17 9h4M17 15h4"/>',
  queue: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
  gear: '<path d="M10.10 5.16L10.37 2.24L13.63 2.24L13.90 5.16L15.50 5.82L17.75 3.94L20.06 6.25L18.18 8.50L18.84 10.10L21.76 10.37L21.76 13.63L18.84 13.90L18.18 15.50L20.06 17.75L17.75 20.06L15.50 18.18L13.90 18.84L13.63 21.76L10.37 21.76L10.10 18.84L8.50 18.18L6.25 20.06L3.94 17.75L5.82 15.50L5.16 13.90L2.24 13.63L2.24 10.37L5.16 10.10L5.82 8.50L3.94 6.25L6.25 3.94L8.50 5.82z"/><circle cx="12" cy="12" r="3.1"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.4v.01"/>',
  plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>', check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6"/>',
  sliders: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  play: '<path d="M7 4.5l12 7.5-12 7.5z"/>', stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  up: '<path d="M6 14l6-6 6 6"/>', down: '<path d="M6 10l6 6 6-6"/>', chev: '<path d="M9 6l6 6-6 6"/>',
  grip: '<circle cx="9" cy="6" r="1.2"/><circle cx="15" cy="6" r="1.2"/><circle cx="9" cy="12" r="1.2"/><circle cx="15" cy="12" r="1.2"/><circle cx="9" cy="18" r="1.2"/><circle cx="15" cy="18" r="1.2"/>',
  palette: '<path d="M12 3a9 9 0 1 0 0 18c1.4 0 2-.9 2-1.8 0-1.4-1-1.6-1-2.7 0-.9.7-1.5 1.6-1.5H17a4 4 0 0 0 4-4c0-4-4-8-9-8z"/><circle cx="7.5" cy="11" r="1"/><circle cx="10" cy="7" r="1"/><circle cx="15" cy="7.5" r="1"/>',
  file: '<path d="M6 3h8l5 5v13H6z"/><path d="M14 3v5h5"/>',
  refresh: '<path d="M20 6v5h-5M4 18v-5h5"/><path d="M19 11a7 7 0 0 0-12-3M5 13a7 7 0 0 0 12 3"/>',
  download: '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>', eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  wand: '<path d="M5 19L17 7M14 4l1 2 2 1-2 1-1 2-1-2-2-1 2-1zM19 12l.7 1.3 1.3.7-1.3.7L19 16l-.7-1.3L17 14l1.3-.7z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  moon: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/>',
  shield: '<path d="M12 3l8 3v6c0 4.5-3.2 8-8 9-4.8-1-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M21 16l-5-5-8 8"/>',
  mouse: '<rect x="7" y="3" width="10" height="18" rx="5"/><path d="M12 3v7M7 10h10"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3.5 2"/>', search: '<circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5M8 10.5h5M10.5 8v5"/>',
  hide: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><path d="M4 4l16 16"/>', code: '<path d="M5 6l5 6-5 6M12 18h7"/>',
  cam: '<rect x="3" y="7" width="13" height="10" rx="2"/><path d="M16 11l5-3v8l-5-3z"/>',
  // kill flags
  headshot: '<circle cx="12" cy="12" r="7.5"/><circle cx="12" cy="12" r="2"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/>',
  wallbang: '<path d="M3 6h18M3 12h18M3 18h18M8 6v6M16 12v6"/>',
  thru_smoke: '<path d="M7 18a4 4 0 0 1 0-8 5 5 0 0 1 9.5-1A4.5 4.5 0 0 1 17 18z"/>',
  blind: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><path d="M4 4l16 16"/>',
  noscope: '<circle cx="12" cy="12" r="7.5"/><path d="M5 5l14 14"/>',
  airborne: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  assisted_flash: '<path d="M13 2L4 14h7l-1 8 9-12h-7z"/>',
};
const I = (n, c = '') => `<svg class="i ${c}" viewBox="0 0 24 24">${ICONS[n] || ''}</svg>`;
const FLAG_NAMES = { headshot: 'Headshot', wallbang: 'Wallbang', thru_smoke: 'Through smoke', blind: 'Attacker blind', noscope: 'No-scope', airborne: 'Airborne', assisted_flash: 'Flash assist' };

// weapon icons: web/assets/weapons/<name>.svg (white art, tinted to the text color with a CSS mask)
const NAMES = {
  ak47: 'AK-47', m4a1: 'M4A4', m4a4: 'M4A4', m4a1_silencer: 'M4A1-S', m4a1_silencer_off: 'M4A1-S', awp: 'AWP', ssg08: 'SSG 08',
  usp_silencer: 'USP-S', usp_silencer_off: 'USP-S', hkp2000: 'P2000', deagle: 'Desert Eagle', glock: 'Glock-18', galilar: 'Galil AR',
  sg556: 'SG 553', sg553: 'SG 553', aug: 'AUG', famas: 'FAMAS', mac10: 'MAC-10', mp9: 'MP9', mp7: 'MP7', mp5sd: 'MP5-SD', ump45: 'UMP-45',
  p90: 'P90', bizon: 'PP-Bizon', p250: 'P250', fiveseven: 'Five-SeveN', tec9: 'Tec-9', cz75a: 'CZ75-Auto', elite: 'Dual Berettas',
  revolver: 'R8 Revolver', nova: 'Nova', xm1014: 'XM1014', mag7: 'MAG-7', sawedoff: 'Sawed-Off', m249: 'M249', negev: 'Negev',
  scar20: 'SCAR-20', g3sg1: 'G3SG1', hegrenade: 'HE Grenade', inferno: 'Molotov / Incendiary', molotov: 'Molotov', incgrenade: 'Incendiary',
  flashbang: 'Flashbang', smokegrenade: 'Smoke', decoy: 'Decoy', taser: 'Zeus x27', planted_c4: 'C4',
};
const WALIAS = { m4a4: 'm4a1', usp: 'usp_silencer', sg553: 'sg556', molotov: 'firebomb', inferno: null, world: null, '': null };
function wfile(w, team) {
  w = (w || '').toLowerCase().replace(/^weapon_/, '');
  if (w === 'inferno') return team === 2 ? 'firebomb' : 'incgrenade';
  if (w in WALIAS) return WALIAS[w];
  if (S.wm?.[w]) return w;
  return /knife|bayonet/.test(w) ? 'knife' : null;
}
const wname = w => { w = (w || '').toLowerCase().replace(/^weapon_/, ''); return NAMES[w] || (/knife|bayonet/.test(w) ? 'Knife' : (w || '?')); };
const wicon = (file, h = 18) => {
  const m = S.wm?.[file]; if (!m) return '';
  return `<span class="wi" style="width:${(h * m[0] / m[1]).toFixed(1)}px;height:${h}px;--src:url(/web/assets/weapons/${file}.svg)"></span>`;
};
const wsvg = (w, team, h = 18) => { const f = wfile(w, team); return f ? wicon(f, h) : `<span class="muted">${esc(wname(w))}</span>`; };
const flagIcon = f => (f === 'headshot' ? wicon('kill_headshot', 16) : f === 'assisted_flash' ? wicon('flashbang_assist', 16) : I(f));
const teamCls = t => (t === 2 ? 't' : t === 3 ? 'ct' : '');

// ============================================================ state
const S = {
  cfg: null, check: null, meta: null, lib: [], demo: null, player: null, sel: new Set(), clips: [], style: null, theme: null,
  screen: 'studio', tab: 'players', jobs: [], running: false, projects: {}, clipSel: null, hover: null,
  open: {}, // queue: which job logs are expanded
  layout: null, helpTab: 'guide', setTab: 'general', update: null, demoSettings: 'shared',                                // 'shared': one look for every demo, 'separate': each demo keeps its own
  wm: null, mapPics: {}, floor: 'both', radarImgs: {}, side: {}, safetyAck: false,
};
let persistTimer, cfgTimer;
function saveProject() {                                  // remember the open demo's clips (and its own settings)
  if (!S.demo) return;
  const p = S.projects[S.demo.id] = { ...S.projects[S.demo.id], clips: S.clips, player: S.player };
  if (S.demoSettings === 'separate') p.style = clone(S.style);
}
function loadDemoStyle(id) {                              // separate settings: the demo's own, or the defaults for a new demo
  if (S.demoSettings === 'separate') S.style = deepMerge(clone(S.meta.defaults), clone(S.projects[id]?.style || {}));
}
function persist() {
  clearTimeout(persistTimer);
  persistTimer = setTimeout(() => {
    saveProject();
    api('/api/state', { demoSettings: S.demoSettings, style: S.style, theme: S.theme, layout: S.layout, projects: S.projects, mapPics: S.mapPics, lastDemo: S.demo?.id || null }).catch(() => {});
  }, 500);
}
const cfgDirty = {};                                     // only what you changed is sent, so the page never undoes a setting the app changed itself
function persistCfg(key) {
  Object.assign(cfgDirty, key ? { [key]: S.cfg[key] } : S.cfg);
  clearTimeout(cfgTimer);
  cfgTimer = setTimeout(async () => {
    const send = { ...cfgDirty }; Object.keys(cfgDirty).forEach(k => delete cfgDirty[k]);
    try { const r = await api('/api/config', send); S.cfg = r.config; S.check = r.check; refreshChecks(); } catch (e) { fail(e); }
  }, 600);
}

// ============================================================ shell
function renderRail() {
  const n = S.jobs.filter(j => ['ready', 'waiting', 'running', 'validating'].includes(j.status)).length;
  const b = (id, icon, name, badge) => `<button class="${S.screen === id ? 'on' : ''}" data-go="${id}" title="${name}">${I(icon)}<span class="lbl">${name}</span>${badge ? `<span class="badge">${badge}</span>` : ''}</button>`;
  $('#rail').innerHTML = `<button class="logo ${S.screen === 'help' ? 'on' : ''}" data-go="help" title="Help, what's new and about"><img src="/web/assets/logo.svg" alt=""><span class="lbl">Help and about</span></button>${b('studio', 'film', 'Studio')}${b('queue', 'queue', 'Render queue', n)}${b('settings', 'gear', 'Settings')}`;
  $$('#rail [data-go]').forEach(el => el.onclick = () => go(el.dataset.go));
}
function renderStatus() {
  const lastSafe = [...S.jobs].reverse().find(j => j.safety?.insecure);
  const verified = lastSafe?.safety.insecure === 'verified';
  $('#statusbar').innerHTML = `<button class="brandchip" id="about-btn" title="What's new in this version">cs-clipper Studio <b>v${esc(S.meta?.version || '')}</b></button>${updateReady() ? `<button class="updchip" id="upd-btn">Update to v${esc(S.update.latest)}</button>` : ''}<button class="safe" id="safe-btn" title="Click for details">${I('shield')} CS2 is always launched with -insecure (VAC off)${verified ? ' \u00b7 verified on the last run' : ''}</button>
    <span>HLAE ${S.check?.hlae_version || 'not found'}</span><span class="right muted">Runs on this computer</span>`;
  $('#safe-btn').onclick = safetyDialog;
  $('#about-btn').onclick = () => { S.helpTab = 'new'; go('help'); };
  if ($('#upd-btn')) $('#upd-btn').onclick = updateDialog;
}
// ------------------------------------------------------------ updates (updater.py does the work)
const updateReady = () => !!(S.update?.newer && S.update.ready);
async function checkUpdates(force) {
  S.update = await api('/api/update/check', { force });
  renderStatus();
  return S.update;
}
function updateDialog() {
  const u = S.update;
  modal({
    title: `Version ${u.latest} is available`,
    body: `<p style="margin:0 0 10px">You have version ${esc(u.current)}.</p>${u.notes.trim() ? `<div class="section-title">What's new</div><div class="relnotes">${esc(u.notes.trim())}</div>` : ''}
      <p class="muted" style="margin:12px 0 0">${u.can_install ? 'The app downloads the new version from GitHub, checks it, and restarts. Your settings, demos and recordings stay.' : 'This copy runs from source, so it cannot replace itself. Download the new version from GitHub.'}</p>
      <p style="margin:8px 0 0"><a href="${esc(u.page)}" target="_blank" rel="noopener">Open the download page</a></p>`,
    actions: [{ label: 'Later' }, ...(u.can_install ? [{ label: 'Install and restart', primary: true, fn: () => { installUpdate(); } }] : [])],
  });
}
async function installUpdate() {
  const b = busy('Updating cs-clipper Studio'), wait = ms => new Promise(r => setTimeout(r, ms));
  try {
    const { task } = await api('/api/update/install', {});
    for (;;) {
      await wait(400);
      const t = await api('/api/task/' + task);
      b.set(t.progress * 0.9, t.text);
      if (t.done) { if (t.error) throw new Error(t.error); break; }
    }
    b.set(0.93, 'Restarting. This takes a few seconds.');
    await api('/api/update/restart', {});
    const old = S.meta.version;
    let gone = false;
    for (let n = 0; n < 120; n++) {                        // wait for the app to come back, then load its new page
      await wait(700);
      try {
        const p = await (await fetch('/api/ping')).json();
        if (p.version !== old) return location.reload();
        if (gone) throw Object.assign(new Error('The update could not be installed, so the old version was kept. Try again, or use the download page.'), { final: true });
      } catch (e) { if (e.final) throw e; gone = true; }
    }
    throw new Error('The app did not come back. Close this window and start cs-clipper Studio again.');
  } catch (e) { fail(e); } finally { b.done(); }
}

// ------------------------------------------------------------ change notes (CHANGELOG.md)
const vnum = v => String(v || '0').split('.').map(Number);
const vcmp = (a, b) => { const x = vnum(a), y = vnum(b); for (let i = 0; i < Math.max(x.length, y.length); i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0); return 0; };
const notesHtml = list => list.map(v => `<section class="notes"><h3>Version ${esc(v.version)}${v.date ? ` <small class="muted">${esc(v.date)}</small>` : ''}</h3>${v.parts.map(p => `${p.title ? `<h4>${esc(p.title)}</h4>` : ''}<ul>${p.items.map(t => `<li>${esc(t)}</li>`).join('')}</ul>`).join('')}</section>`).join('');
function whatsNew(before) {                               // once, on the first start after an update
  const v = S.meta.version, list = (S.meta.changelog || []).filter(c => vcmp(c.version, v) <= 0 && (before ? vcmp(c.version, before) > 0 : c.version === v));
  if (list.length) modal({ title: `Updated to version ${v}`, body: notesHtml(list), actions: [{ label: 'Got it', primary: true }] });
}
function safetyDialog() {
  const lastSafe = [...S.jobs].reverse().find(j => j.safety?.insecure);
  const st = lastSafe?.safety.insecure;
  modal({
    title: 'Why recording is VAC-safe',
    body: `<div class="safe-card"><div class="big-shield">${I('shield')}</div><div>
      <b>Every recording starts CS2 with <span class="mono">-insecure</span>.</b>
      <ul>
        <li>With <span class="mono">-insecure</span> VAC does not load, so tools like HLAE cannot trigger a VAC ban in that session. CS2 also refuses to join VAC-secured servers while it is on.</li>
        <li>It is built into the launch command. It is not a setting, and "extra launch options" cannot remove it.</li>
        <li>The app reads CS2's own console log after launch and closes the game if the flag is missing.</li>
        <li>It never starts if CS2 is already open, so it cannot hook a normal game by accident.</li>
        <li>CS2 only plays your demo file here. Nothing connects to a server. The game closes by itself after the last clip.</li>
      </ul>
      <p class="muted" style="margin:10px 0 0">Last run: ${st === 'verified' ? '<b style="color:var(--ok)">verified</b> (CS2 reported -insecure)' : st === 'on' ? 'flag was on the launch command' : st === 'missing' ? '<b style="color:var(--bad)">flag missing, CS2 was closed</b>' : 'no recording yet'}.</p>
      <p class="muted" style="margin:8px 0 0">Also: quit any anti-cheat client such as FACEIT's before recording, and start CS2 normally (without this app) for matchmaking or FACEIT games.</p></div></div>`,
    actions: [{ label: 'Got it', primary: true }],
  });
}
function confirmSafety() {
  if (S.safetyAck) return Promise.resolve(true);
  return new Promise(res => {
    modal({
      title: 'Before CS2 starts',
      body: `<div class="safe-card"><div class="big-shield">${I('shield')}</div><div>
        <b>CS2 will open with <span class="mono">-insecure</span> and play your demo.</b>
        <ul><li>VAC is off in this session, so it cannot ban you, and CS2 cannot join online games until you close it.</li>
        <li>Make sure CS2 and any anti-cheat client (for example FACEIT's) are closed first.</li>
        <li>Don't touch the game window while it records. It closes itself afterwards.</li></ul></div></div>`,
      actions: [{ label: 'Cancel', fn: () => res(false) }, { label: 'Start recording', primary: true, fn: () => { S.safetyAck = true; res(true); } }],
      onClose: () => res(false),
    });
  });
}
function go(screen) { S.screen = screen; S.queueSig = null; render(); if (screen === 'queue') pollQueue(); }
function render() {
  if (S.screen !== 'studio') $('#main').classList.remove('framed');
  renderRail(); renderStatus();
  $('#app').classList.toggle('no-lib', S.screen !== 'studio');
  if (S.screen === 'studio') { renderLibrary(); renderStudio(); }
  else if (S.screen === 'queue') renderQueue();
  else if (S.screen === 'settings') renderSettings();
  else renderHelp();
  $('#app').dataset.screen = S.screen;
}

// ============================================================ demos
function renderLibrary() {
  $('#library').innerHTML = `<button class="btn primary open-btn" id="open-demo">${I('plus')} Open demo</button>` +
    S.lib.map(d => `<div class="demo-card ${S.demo?.id === d.id ? 'on' : ''}" data-id="${d.id}">
      <div class="thumb" style="background-image:linear-gradient(transparent 40%,rgba(0,0,0,.75)),url('${mapUrl(d)}')"><span class="map">${esc(d.map)}</span></div>
      <div class="meta"><b title="${esc(d.name)}">${esc(d.name)}</b><span class="muted">${mmss(d.duration_s)} \u00b7 ${bytes(d.size)}</span><span class="muted">${d.kills} kills \u00b7 Rounds: ${d.rounds}</span></div>
      <button class="x pic" data-pic="${d.id}" title="Change map picture">${I('image', 'sm')}</button>
      <button class="x" data-rm="${d.id}" title="Remove from list">${I('x', 'sm')}</button></div>`).join('') +
    (S.lib.length ? '' : `<div class="muted" style="padding:6px 4px">Demos you open appear here.</div>`);
  $('#open-demo').onclick = openDemoDialog;
  $$('#library .demo-card').forEach(c => c.onclick = e => {
    if (e.target.closest('[data-rm]') || e.target.closest('[data-pic]')) return;
    selectDemo(c.dataset.id).catch(fail);
  });
  $$('#library [data-pic]').forEach(b => b.onclick = e => {
    e.stopPropagation(); const d = S.lib.find(x => x.id === b.dataset.pic);
    mapPicker(mapUrl(d), url => { S.mapPics[d.id] = url; persist(); render(); });
  });
  $$('#library [data-rm]').forEach(b => b.onclick = async e => {
    e.stopPropagation();
    await api('/api/demo/remove', { id: b.dataset.rm });
    S.lib = S.lib.filter(d => d.id !== b.dataset.rm);
    if (S.demo?.id === b.dataset.rm) { S.demo = null; S.clips = []; }
    render();
  });
}

const mapUrl = d => S.mapPics?.[d.id] || d.card_url;
async function mapPicker(current, onPick) {
  let list = [], folder = '';
  try { const r = await api('/api/maps'); list = r.maps; folder = r.folder; } catch (e) { return fail(e); }
  const m = modal({
    title: 'Map picture',
    body: `<p class="muted" style="margin-top:0">Choose the picture shown on this demo's card and render jobs. Your own images: put a picture named after the map (for example <span class="mono">de_overpass.jpg</span>) in the map_images folder.</p>
      <div class="maps-grid">${list.map(x => `<button class="map-opt ${x.url === current ? 'on' : ''}" data-url="${esc(x.url)}"><div class="im" style="background-image:url('${esc(x.url)}')"></div><span>${esc(x.name.replace(/^(de|cs)_/, '').replace(/_/g, ' '))}${x.mine ? '<small>yours</small>' : ''}</span></button>`).join('')}</div>`,
    actions: [{ label: 'Open map_images folder', fn: () => { api('/api/open', { path: folder }).catch(fail); return false; } }, { label: 'Close', primary: true }],
  });
  $$('.map-opt', m.el).forEach(b => b.onclick = () => { onPick(b.dataset.url); m.close(); });
}

function askPath(title, hint) {
  return new Promise(res => {
    const m = modal({
      title, body: `<p class="muted" style="margin-top:0">${esc(hint)}</p><input type="text" id="ap" placeholder="C:\\Users\\you\\Downloads\\match.dem">`,
      actions: [{ label: 'Cancel', fn: () => res(null) }, { label: 'OK', primary: true, fn: () => res($('#ap', m.el).value.trim().replace(/^"|"$/g, '') || null) }],
      onClose: () => res(null),
    });
    $('#ap', m.el).focus();
    $('#ap', m.el).onkeydown = e => { if (e.key === 'Enter') { res($('#ap', m.el).value.trim().replace(/^"|"$/g, '') || null); m.close(); } };
  });
}
async function pickFile(kind, title, types) {
  try { const r = await api('/api/browse', { kind, title, types }); return r.path || null; }
  catch { return askPath(title, 'The file dialog is not available here. Paste the full path:'); }
}
async function openDemoDialog() {
  let paths;
  try { paths = (await api('/api/browse', { kind: 'files', title: 'Choose one or more CS2 demos', types: [['CS2 demo (.dem, .dem.zst, .dem.bz2)', '*.dem *.zst *.bz2']] })).paths; }
  catch { const p = await askPath('Choose a CS2 demo', 'The file dialog is not available here. Paste the full path:'); paths = p ? [p] : []; }
  if (paths.length) openDemoPaths(paths);
}
function busy(text) {
  const el = document.createElement('div'); el.className = 'busy';
  el.innerHTML = `<div class="box"><div class="row"><div class="spin"></div><b id="bt">${esc(text)}</b></div><div class="bar"><i id="bf" style="width:3%"></i></div><div class="muted" id="bs"></div></div>`;
  document.body.appendChild(el);
  return { title: t => { $('#bt', el).textContent = t; }, set: (f, t) => { $('#bf', el).style.width = Math.max(3, f * 100) + '%'; $('#bs', el).textContent = t || ''; }, done: () => el.remove() };
}
const openDemoPath = path => openDemoPaths([path]);
async function openDemoPaths(list) {                      // one after the other: reading a demo takes a lot of memory
  const b = busy('Opening demo'), opened = [], failed = [];
  try {
    for (const [i, path] of list.entries()) {
      const name = path.split(/[\\/]/).pop();
      if (list.length > 1) b.title(`Opening demo ${i + 1} of ${list.length}: ${name}`);
      const show = (f, t) => b.set((i + f) / list.length, t);
      show(0, '');
      try {
        const { task } = await api('/api/load', { path });
        for (;;) {
          await new Promise(r => setTimeout(r, 450));
          const t = await api('/api/task/' + task);
          show(t.progress || 0, t.text);
          if (t.done) { if (t.error) throw new Error(t.error); opened.push(t.result.id); break; }
        }
      } catch (e) { failed.push(`${name}: ${e.message}`); }  // a broken demo doesn't stop the others
    }
    S.lib = (await api('/api/state')).library;
    if (opened.length) await selectDemo(opened[0]);
    if (list.length > 1 && opened.length) toast(`${opened.length} demo${opened.length === 1 ? '' : 's'} opened`);
    if (failed.length) throw new Error(failed.join('\n'));
  } catch (e) { fail(e); } finally { b.done(); }
}
async function selectDemo(id) {
  const next = await api('/api/demo/' + id);
  saveProject();                                          // the demo you are leaving, before anything is replaced
  S.demo = next;
  loadDemoStyle(id);
  const proj = S.projects[id];
  const me = (S.cfg.my_name || '').toLowerCase();
  S.player = proj?.player && S.demo.players.some(p => p.steamid === proj.player) ? proj.player
    : (S.demo.players.find(p => me && p.name.toLowerCase() === me) || S.demo.players[0])?.steamid;
  S.clips = proj?.clips || [];
  SEQ.undo = []; SEQ.redo = []; SEQ.round = null; SEQ.note = null;
  S.sel = new Set(); S.clipSel = null; S.hover = null; S.screen = 'studio';
  S.radarImgs = {}; computeSides();
  for (const L of S.demo.radar?.levels || []) { const im = new Image(); im.onload = () => { S.radarImgs[L.name] = im; drawRadar(); }; im.src = L.url; }
  render(); persist();
}

// ============================================================ studio
function renderStudio() {
  if (S.tab === 'cine' && S.layout.cine !== 'tab') S.tab = 'gen';   // the classic tab is switched off: shots are in the sequence editor
  const m = $('#main'), keep = m.dataset.tab === S.tab ? $('#tabbody')?.scrollTop : 0;
  m.classList.toggle('framed', !!S.demo);                 // tabs stay on top, only the part below them scrolls
  m.dataset.tab = S.demo ? S.tab : '';
  if (!S.demo) {
    m.innerHTML = `<div class="empty"><div class="big">${I('film')}</div><h2>Turn a CS2 demo into a highlight video</h2>
      <p class="muted" style="margin:0">Open a demo, pick the kills you want, choose a look, and render it from the player's point of view.</p>
      <div class="drop"><button class="btn primary" id="e-open" style="height:42px;padding:0 22px">${I('folder')} Open demo...</button>
      <div class="muted">.dem, .dem.zst and .dem.bz2 files work. Or paste a path:</div>
      <input type="text" id="e-path" placeholder="C:\\Users\\you\\Downloads\\match.dem.zst"></div></div>`;
    $('#e-open').onclick = openDemoDialog;
    $('#e-path').onkeydown = e => { if (e.key === 'Enter' && e.target.value.trim()) openDemoPath(e.target.value.trim().replace(/^"|"$/g, '')); };
    return;
  }
  m.innerHTML = `<div class="tabs"><button data-tab="players" class="${S.tab === 'players' ? 'on' : ''}">Players</button><button data-tab="gen" class="${S.tab === 'gen' ? 'on' : ''}">Video generator${S.clips.length ? ` <span class="pill">${S.clips.length}</span>` : ''}</button>${S.layout.cine === 'tab' ? `<button data-tab="cine" class="${S.tab === 'cine' ? 'on' : ''}">Cinematic${cineCount() ? ` <span class="pill">${cineCount()}</span>` : ''}</button>` : ''}</div><div id="tabbody"></div>`;
  $$('.tabs [data-tab]', m).forEach(b => b.onclick = () => { S.tab = b.dataset.tab; renderStudio(); });
  S.tab === 'players' ? renderPlayers() : S.tab === 'cine' ? renderCinematic() : renderGenerator();
  if (keep) $('#tabbody').scrollTop = keep;
}

// ------------------------------------------------------------ players tab
const playerOf = sid => S.demo.players.find(p => p.steamid === sid);
const roundOf = n => S.demo.rounds.find(r => r.round === n);
const avatar = (name, sid, size = 24) => {      // Steam picture on a coloured initial (no team ring: sides swap at half time)
  const img = sid && S.cfg?.steam_avatars !== false ? `<img src="/api/avatar/${sid}" alt="" loading="lazy" onerror="this.remove()">` : '';
  return `<span class="avatar" style="--s:${size}px;background:hsl(${hue(name || '?')} 40% 36%)"><b>${esc((name || '?')[0].toUpperCase())}</b>${img}</span>`;
};
function computeSides() {          // which side each player started on (majority of their early kills/deaths)
  const cnt = {};
  for (const k of [...S.demo.kills].sort((a, b) => a.tick - b.tick).slice(0, 60)) {
    for (const [sid, tm] of [[k.attacker_steamid, k.attacker_team], [k.victim_steamid, k.victim_team]]) {
      if (!sid || (tm !== 2 && tm !== 3)) continue;
      ((cnt[sid] ||= { 2: 0, 3: 0 })[tm])++;
    }
  }
  S.side = {};
  for (const sid in cnt) S.side[sid] = cnt[sid][2] >= cnt[sid][3] ? 2 : 3;
}
const roundName = r => (r.knife ? 'Knife round' : 'Round ' + r.game_round);
function playerKills() { return S.demo.kills.filter(k => k.attacker_steamid === S.player); }

function renderPlayers() {
  const d = S.demo, p = playerOf(S.player), body = $('#tabbody');
  body.innerHTML = `
    <div class="chips">${[[3, 'Started CT'], [2, 'Started T'], [0, 'Other']].map(([side, label]) => {
      const ps = d.players.filter(q => (S.side[q.steamid] || 0) === side); if (!ps.length) return '';
      return `<div class="chiprow"><small>${label}</small>${ps.map(q => `<div class="chip ${q.steamid === S.player ? 'on' : ''}" data-p="${q.steamid}" title="${esc(q.name)}: ${q.kills} kills">${avatar(q.name, q.steamid, 28)}<span class="nm">${esc(q.name)}<small>${q.kills} / ${q.deaths} / ${q.assists}</small></span></div>`).join('')}</div>`;
    }).join('')}</div>
    <div class="player-head">${avatar(p.name, p.steamid, 52)}<div class="grow"><h2>${esc(p.name)}</h2><div class="muted">${esc(d.map)} \u00b7 ${d.rounds.length} rounds</div></div>
      <div class="stat"><b>${p.kills}</b><span>KILLS</span></div><div class="stat"><b>${p.deaths}</b><span>DEATHS</span></div><div class="stat"><b>${p.assists}</b><span>ASSISTS</span></div>
      <button class="btn sm" id="radar-tog">${S.layout.radar === 'off' ? 'Show radar' : 'Hide radar'}</button></div>
    <div class="split fit">
      <div class="card flush kills"><div class="moments" id="moments"></div>
        <div class="actionbar"><span id="selcount" class="muted"></span><span class="right"></span>
          <button class="btn sm" id="k-all">Select all</button><button class="btn sm" id="k-multi">Multi-kills</button><button class="btn sm" id="k-none">Clear</button>
          <button class="btn sm primary" id="k-add">${I('plus', 'sm')} Add to sequence</button></div></div>
      <div class="grip" id="kill-grip" role="separator" tabindex="0" title="Drag to resize. Double-click to reset."></div>
      <div class="card flush radarcard"><div class="radar-wrap"><div class="row" style="margin-bottom:8px"><b>Radar</b><span class="muted grow">where this player's kills happened</span>${(d.radar?.levels?.length || 0) > 1 ? `<div class="seg" id="floors">${[['both', 'Both floors'], ['upper', 'Upper'], ['lower', 'Lower']].map(([v, t]) => `<button data-floor="${v}" class="${S.floor === v ? 'on' : ''}">${t}</button>`).join('')}</div>` : ''}</div>
        <div class="radar-fit"><div class="radar" id="radar"><canvas id="rc"></canvas></div></div>
        <div class="legend"><span><i style="background:#fff;box-shadow:0 0 0 1px var(--line)"></i>selected</span><span><i style="background:var(--radar-t)"></i>T</span><span><i style="background:var(--radar-ct)"></i>CT</span><span>\u2715 victim</span>${(d.radar?.levels?.length || 0) > 1 ? '<span><i class="ring"></i>lower floor</span>' : ''}</div></div></div>
    </div>`;
  $$('.chip', body).forEach(c => c.onclick = () => { S.player = c.dataset.p; S.sel = new Set(); persist(); renderPlayers(); });
  renderMoments();
  $('#k-all').onclick = () => { playerKills().forEach(k => S.sel.add(k.id)); syncSel(); };
  $('#k-none').onclick = () => { S.sel.clear(); syncSel(); };
  $('#k-multi').onclick = () => {
    const by = {}; playerKills().forEach(k => (by[k.round] ||= []).push(k));
    S.sel.clear(); Object.values(by).filter(a => a.length > 1).forEach(a => a.forEach(k => S.sel.add(k.id))); syncSel();
  };
  $('#k-add').onclick = () => addSelectedToSequence();
  $$('#floors [data-floor]', body).forEach(b => b.onclick = () => { S.floor = b.dataset.floor; $$('#floors button').forEach(x => x.classList.toggle('on', x === b)); drawRadar(); });
  new ResizeObserver(drawRadar).observe($('#radar'));
  wireKillGrip();
  $('#radar-tog').onclick = () => setLayout({ radar: S.layout.radar === 'off' ? 'right' : 'off' });
  syncSel();
}
function renderMoments() {
  const ks = playerKills(); const box = $('#moments'); const byRound = {};
  ks.forEach(k => (byRound[k.round] ||= []).push(k));
  if (!ks.length) { box.innerHTML = '<div class="empty-small">This player has no kills in this demo.</div>'; return; }
  box.innerHTML = Object.keys(byRound).map(rn => {
    const r = roundOf(+rn);
    return `<div class="round-h">${roundName(r)}<span class="line"></span><button data-round="${rn}">select round</button></div>` + byRound[rn].map(k => {
      const t = Math.max(0, (k.tick - r.live_tick) / TICK);
      return `<div class="kill" data-k="${k.id}"><span class="box">${I('check')}</span><span class="time">${mmss(t)}</span>
        <span class="who ${teamCls(k.attacker_team)}">${esc(k.attacker)}</span>${k.assister ? `<span class="assist">+ ${avatar(k.assister, k.assister_steamid, 16)}<span class="${teamCls(k.attacker_team)}">${esc(k.assister)}</span></span>` : ''}
        <span class="wpn" title="${esc(wname(k.weapon))}">${wsvg(k.weapon, k.attacker_team)}</span>
        <span class="flags">${k.flags.map(f => `<span title="${FLAG_NAMES[f] || f}">${flagIcon(f)}</span>`).join('')}</span>
        <span class="vic ${teamCls(k.victim_team)}">${avatar(k.victim, k.victim_steamid, 20)}${esc(k.victim)}</span></div>`;
    }).join('');
  }).join('');
  box.onclick = e => {
    const rb = e.target.closest('[data-round]');
    if (rb) { ks.filter(k => k.round === +rb.dataset.round).forEach(k => S.sel.add(k.id)); return syncSel(); }
    const row = e.target.closest('.kill'); if (!row) return;
    const id = +row.dataset.k; S.sel.has(id) ? S.sel.delete(id) : S.sel.add(id); syncSel();
  };
  box.onmouseover = e => { const row = e.target.closest('.kill'); const id = row ? +row.dataset.k : null; if (id !== S.hover) { S.hover = id; drawRadar(); } };
  box.onmouseleave = () => { S.hover = null; drawRadar(); };
}
function syncSel() {
  if (!$('#selcount')) return;           // the Players tab is not on screen
  $$('#moments .kill').forEach(r => r.classList.toggle('sel', S.sel.has(+r.dataset.k)));
  const n = S.sel.size; $('#selcount').textContent = n ? `${n} selected` : 'None selected';
  $('#k-add').disabled = !n; drawRadar();
}
// The browser's default image scaling is low quality (it aliases when a 1024 px radar is shrunk), which looks blocky.
// Shrink in halves with high-quality smoothing instead and keep the result until the size changes.
const radarCache = new Map();
function radarScaled(im, W, H) {
  const key = im.src + '|' + W + 'x' + H, hit = radarCache.get(key);
  if (hit) return hit;
  let cur = im, cw = im.naturalWidth, ch = im.naturalHeight;
  while (cw / 2 >= W && ch / 2 >= H) {
    const t = document.createElement('canvas'); t.width = cw = Math.ceil(cw / 2); t.height = ch = Math.ceil(ch / 2);
    const x = t.getContext('2d'); x.imageSmoothingEnabled = true; x.imageSmoothingQuality = 'high'; x.drawImage(cur, 0, 0, cw, ch); cur = t;
  }
  const out = document.createElement('canvas'); out.width = W; out.height = H;
  const x = out.getContext('2d'); x.imageSmoothingEnabled = true; x.imageSmoothingQuality = 'high'; x.drawImage(cur, 0, 0, W, H);
  if (radarCache.size > 12) radarCache.clear();
  radarCache.set(key, out);
  return out;
}
function drawRadar() {
  const cv = $('#rc'); if (!cv || !S.demo) return;
  const box = cv.parentElement, dpr = window.devicePixelRatio || 1, w = box.clientWidth, h = box.clientHeight;
  if (w < 2 || h < 2) return;                             // the radar is hidden (shrinking the picture to nothing would never end)
  cv.width = w * dpr; cv.height = h * dpr; const c = cv.getContext('2d'); c.scale(dpr, dpr);
  const rd = S.demo.radar; if (!rd) { c.fillStyle = '#888'; c.fillText('No radar data', 12, 20); return; }
  const levels = rd.levels || [], two = levels.length > 1, fl = two ? S.floor : 'upper';
  // lower floor first, upper floor on top; in "both" the upper one is a little see-through so both can be read
  for (const L of [...levels].sort((a, b) => (a.name === 'lower' ? -1 : 1) - (b.name === 'lower' ? -1 : 1))) {
    const im = S.radarImgs[L.name]; if (!im) continue;
    c.globalAlpha = !two ? 1 : fl === 'both' ? (L.name === 'lower' ? 1 : 0.72) : (fl === L.name ? 1 : 0);
    if (c.globalAlpha) c.drawImage(radarScaled(im, Math.round(w * dpr), Math.round(h * dpr)), 0, 0, w, h);
  }
  const [x0, x1, y0, y1] = rd.bounds, X = x => (x - x0) / (x1 - x0) * w, Y = y => (y1 - y) / (y1 - y0) * h;
  const lvl = z => (rd.z_split == null || z == null ? 'upper' : z <= rd.z_split ? 'lower' : 'upper');
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const col = t => (t === 2 ? css('--radar-t') : t === 3 ? css('--radar-ct') : '#aaa');
  const accent = css('--accent');
  const show = z => !two || fl === 'both' || lvl(z) === fl;
  for (const k of playerKills()) {
    if (k.ax == null) continue;
    const sel = S.sel.has(k.id), hov = S.hover === k.id, low = lvl(k.az) === 'lower';
    c.globalAlpha = !show(k.az) ? 0.1 : (sel || hov ? 1 : 0.7);
    if (hov || sel) {
      c.strokeStyle = '#fff'; c.lineWidth = hov ? 1.8 : 1.2; c.setLineDash([4, 3]);
      c.beginPath(); c.moveTo(X(k.ax), Y(k.ay)); c.lineTo(X(k.vx), Y(k.vy)); c.stroke(); c.setLineDash([]);
    }
    const r = hov ? 7 : 5;
    c.beginPath(); c.arc(X(k.ax), Y(k.ay), r, 0, 7);
    if (low) { c.fillStyle = '#17181b'; c.fill(); c.strokeStyle = sel ? '#fff' : col(k.attacker_team); c.lineWidth = 2.4; c.stroke(); }
    else { c.fillStyle = col(k.attacker_team); c.fill(); c.strokeStyle = sel ? '#fff' : '#000'; c.lineWidth = sel ? 2.5 : 1; c.stroke(); }
    if (k.vx != null) {
      c.globalAlpha = !show(k.vz) ? 0.1 : (sel || hov ? 1 : 0.7);
      c.strokeStyle = col(k.victim_team); c.lineWidth = 2; const vx = X(k.vx), vy = Y(k.vy), q = hov ? 5 : 3.5;
      c.beginPath(); c.moveTo(vx - q, vy - q); c.lineTo(vx + q, vy + q); c.moveTo(vx + q, vy - q); c.lineTo(vx - q, vy + q); c.stroke();
    }
  }
  c.globalAlpha = 1;
}

// ------------------------------------------------------------ sequence building
const cid = () => 'c' + Date.now().toString(36) + Math.floor(Math.random() * 1e4).toString(36);
async function suggest(opts) {
  const r = await api('/api/suggest', { demo: S.demo.id, steamid: S.player, pad: S.pad ?? 3, gap: S.gap ?? 12, ...opts });
  return r.clips.map(c => ({ ...c, id: cid() }));
}
function appendClips(list, prior) {
  const before = prior ?? JSON.stringify(S.clips);
  let added = 0;
  for (const c of list) {
    if (S.clips.some(x => x.steamid === c.steamid && x.round === c.round && x.first_tick === c.first_tick)) continue;
    S.clips.push(c); added++;
  }
  if (added || before !== JSON.stringify(S.clips)) { SEQ.undo.push({ s: before, d: `Added ${added} clip${added > 1 ? 's' : ''}` }); SEQ.redo = []; }
  persist(); return added;
}
async function addSelectedToSequence() {
  try {
    const clips = await suggest({ kill_ids: [...S.sel] });
    const n = appendClips(clips);
    S.sel.clear(); syncSel();
    if (S.tab === 'gen') renderGenerator();
    toast(n ? `Added ${n} clip${n > 1 ? 's' : ''} to the sequence` : 'Those clips are already in the sequence', n ? 'ok' : '', n ? { label: 'Open generator', fn: () => { S.tab = 'gen'; renderStudio(); } } : null);
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------ generator tab
const stretchNote = st => {
  const w = +st.width, h = +st.height, ev = x => Math.round(x) - (Math.round(x) % 2);
  if (!st.stretch43) return 'CS2 draws 4:3, the video is stretched to 16:9';
  const [rw, ow] = w / h > 1.4 ? [ev(h * 4 / 3), w] : [w, ev(h * 16 / 9)];
  return `CS2 draws ${rw}\u00d7${h}, video stretched to ${ow}\u00d7${h}`;
};
const RES = { '1080p': [1920, 1080], '1440p': [2560, 1440], '4K': [3840, 2160] };
const BLUR_OPTS = [[0, 'Off'], [300, '300 FPS'], [600, '600 FPS'], [900, '900 FPS']];
function renderGenerator() {
  const st = S.style, body = $('#tabbody');
  const mb = BLUR_OPTS.find(o => o[0] === st.motion_blur)?.[1] || 'Off';
  const gname = S.meta.grade_presets[st.grade.preset] || 'None', wname_ = S.meta.world_tints[st.grade.world] || 'Off';
  body.innerHTML = `
    <div class="toolbar">
      <button class="btn primary" id="g-create">${I('plus')} Create sequences</button>
      <button class="btn" id="g-edit">${I('sliders')} Edit sequence settings</button>
      <span class="right"></span>
      <span class="muted" id="seq-count">${S.clips.length} sequence${S.clips.length === 1 ? '' : 's'} \u00b7 about ${mmss(seqTotal())}</span>
      <button class="btn" id="g-clear" ${S.clips.length ? '' : 'disabled'}>${I('trash')} Clear</button>
      <button class="btn primary" id="g-queue" ${S.clips.length ? '' : 'disabled'}>${I('download')} Add to queue</button>
    </div>
    <div class="cards">
      <div class="card"><h3>Render preset</h3>
        <div class="map-banner" style="background-image:linear-gradient(transparent 20%,rgba(0,0,0,.72)),url('${mapUrl(S.demo)}')"><div><small>MAP</small>${esc(S.demo.map || '')}</div><button class="btn sm" id="g-map">${I('image', 'sm')} Change picture</button></div>
        <div class="kv">
          <label class="field">Width<input type="number" data-k="style.width" min="320" step="2"></label>
          <label class="field">Height<input type="number" data-k="style.height" min="240" step="2"></label>
          <label class="field">FPS<input type="number" data-k="style.fps" min="24" max="360"></label>
          <label class="field">Quality (CQ, lower = better)<input type="number" data-k="style.quality" min="0" max="51"></label>
        </div>
        <div class="row wrap" style="margin:10px 0 6px">${Object.keys(RES).map(k => `<button class="btn sm" data-res="${k}">${k}</button>`).join('')}<span class="muted">presets</span></div>
        <label class="check"><input type="checkbox" data-k="style.close_cs2"> Close CS2 after render</label>
        <label class="check"><input type="checkbox" data-live> Live-player HUD <span class="muted">(like a real player)</span></label>
        <label class="check"><input type="checkbox" data-k="style.concat"> Concatenate sequences into one video</label>
        <label class="check"><input type="checkbox" data-k="style.voices"> Player voices <span class="muted">(if the demo has them)</span></label>
        <label class="field" style="margin:-2px 0 6px 26px">Whose voices you hear <select data-k="style.voices_mode"><option value="all">Everyone (both teams)</option><option value="team">Only the watched player's team</option><option value="enemy">Only the enemy team</option><option value="player">Only the watched player</option></select></label>
        <label class="check" title="CS2 always renders at 4:3 and the video is stretched to 16:9, like a stretched-resolution player's screen."><input type="checkbox" data-k="style.stretch43"> Stretch 4:3 <span class="muted" id="stretch-note">(${stretchNote(st)})</span></label>
        <label class="check"><input type="checkbox" data-k="style.trueview"> TrueView <span class="pill warn" title="CS2 only applies TrueView when the demo was recorded on the same game version.">\u26a0</span></label>
      </div>
      <div class="card"><h3>Additional</h3><div class="col" style="gap:8px">
        <div class="linkrow" data-open="skin"><span>Skin changer (knife, gloves, agents ...)</span><span class="v">${esc(skinSummary(st))} ${I('chev', 'sm')}</span></div>
        <div class="linkrow" data-open="elements"><span>In-game elements</span><span class="v">${esc(elementsSummary(st))} ${I('chev', 'sm')}</span></div>
        <div class="linkrow" data-open="environment"><span>Environment (snow, rain, fog ...)</span><span class="v">${esc(environmentName(st.weather))} ${I('chev', 'sm')}</span></div>
        <div class="linkrow" data-open="elements"><span>X-Ray</span><span class="v">${st.xray.mode === 'outline' ? 'Whole video' : fxCount('xray') ? `At ${fxCount('xray')} place${fxCount('xray') > 1 ? 's' : ''}` : 'Off'} ${I('chev', 'sm')}</span></div>
        <div class="linkrow" data-open="color"><span>Color correction</span><span class="v">${esc(gname)} ${I('chev', 'sm')}</span></div>
        <div class="linkrow" data-open="visual"><span>World tint</span><span class="v">${esc(wname_)} ${I('chev', 'sm')}</span></div>
        <div class="linkrow" data-open="visual"><span>Motion blur</span><span class="v">${mb} ${I('chev', 'sm')}</span></div>
        <div class="linkrow" data-open="talking"><span>Who is talking (voice list)</span><span class="v">${st.talking?.on ? 'On' : 'Off'} ${I('chev', 'sm')}</span></div>
        <div class="linkrow" data-open="cine"><span>Cinematic camera shots</span><span class="v">${cineCount() ? cineCount() + ' of ' + S.clips.length + ' clips' : 'Off'} ${I(S.layout.cine === 'tab' ? 'chev' : 'down', 'sm')}</span></div>
        <div class="linkrow" data-open="camera"><span>Camera and weapon</span><span class="v">${st.camera.bob_on || st.camera.vm_on || !st.camera.recoil || st.camera.classic_scope || (st.camera.tracers || 'default') !== 'default' ? 'Custom' : 'Default'} ${I('chev', 'sm')}</span></div>
      </div></div>
      <div class="card"><h3>Input overlay</h3>
        <div class="row"><label class="check grow"><input type="checkbox" data-k="style.inputs.on"> Use input overlay</label><button class="btn sm" id="g-inputs">Configure</button></div>
        <div class="preview-box"><img id="inp-prev" alt="input overlay preview"></div></div>
    </div>
    <details class="adv"><summary>${I('chev', 'sm')} Advanced render settings <span class="muted" style="font-weight:400">You usually do not need to change these.</span></summary><div class="body">
      <div class="grid3">
        <label class="field">Encoder<select data-k="style.encoder">${Object.entries(S.meta.encoders).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
        <label class="field">Pre-roll (seconds before each clip)<input type="number" data-k="style.preroll_seconds" step="0.5" min="0.5"></label>
        <label class="field">Record audio<select data-k="style.record_audio" data-bool><option value="true">Yes</option><option value="false">No</option></select></label>
      </div></div></details>
    <div class="card flush" id="seqcard"></div>`;
  wire(body, k => { if (k === 'style.inputs.on') updateInputPreview(); if (/^style\.(stretch43|width|height)$/.test(k)) $('#stretch-note', body).textContent = `(${stretchNote(st)})`; persist(); });
  const live = $('[data-live]', body); live.checked = st.hud_style === 'live';
  live.onchange = () => { st.hud_style = live.checked ? 'live' : (st.hud_style === 'live' ? 'spectator' : st.hud_style); persist(); };
  $$('[data-res]', body).forEach(b => b.onclick = () => { [st.width, st.height] = RES[b.dataset.res]; persist(); renderGenerator(); });
  $$('[data-open]', body).forEach(b => b.onclick = () => ({ skin: skinDialog, color: colorDialog, camera: cameraDialog, sky: skyDialog, elements: elementsDialog, environment: environmentDialog, cine: () => { if (S.layout.cine === 'tab') { S.tab = 'cine'; renderStudio(); } else if (S.clips.length) $('.fxp', body)?.scrollIntoView({ behavior: 'smooth', block: 'center' }); else toast('Add clips first, then give them a shot in the sequence editor below'); }, talking: talkingDialog }[b.dataset.open] || (() => settingsDialog('visual')))());
  $('#g-edit').onclick = () => settingsDialog('interface');
  $('#g-inputs').onclick = inputsDialog;
  $('#g-create').onclick = e => createPopover(e.currentTarget);
  $('#g-clear').onclick = () => { seqEdit('Cleared all sequences', () => { S.clips = []; S.clipSel = null; }); renderGenerator(); };
  $('#g-queue').onclick = addToQueue;
  $('#g-map').onclick = () => mapPicker(mapUrl(S.demo), url => { S.mapPics[S.demo.id] = url; persist(); render(); });
  updateInputPreview();
  renderSequences();
}
async function updateInputPreview() {
  const img = $('#inp-prev'); if (!img) return;
  try { const b = await api('/api/preview/inputs', { inputs: S.style.inputs }); img.src = URL.createObjectURL(b); img.style.opacity = S.style.inputs.on ? 1 : .45; } catch { /* preview is optional */ }
}

function createPopover(anchor) {
  $('.popover')?.remove();
  const r = anchor.getBoundingClientRect(), p = document.createElement('div'); p.className = 'popover';
  p.style.left = Math.max(10, r.left) + 'px'; p.style.top = r.bottom + 8 + 'px'; p.style.position = 'fixed';
  const n = S.sel.size, pk = playerKills().length;
  p.innerHTML = `<div class="col"><label class="field">Make sequences from
      <select id="p-src"><option value="sel" ${n ? '' : 'disabled'}>Selected kills (${n})</option><option value="all">All kills of ${esc(playerOf(S.player).name)} (${pk})</option><option value="multi">Multi-kills only</option></select></label>
    <div class="grid2"><label class="field">Padding (s)<input type="number" id="p-pad" value="${S.pad ?? 3}" step="0.5" min="0"></label>
      <label class="field">Split gap (s)<input type="number" id="p-gap" value="${S.gap ?? 12}" step="1" min="1"></label></div>
    <label class="field">If sequences already exist<select id="p-mode"><option value="replace">Replace them</option><option value="append">Add to them</option></select></label>
    <div class="row"><button class="btn" id="p-cancel">Cancel</button><button class="btn primary right" id="p-go">Create</button></div></div>`;
  document.body.appendChild(p);
  $('#p-src', p).value = n ? 'sel' : 'all';
  const close = e => { if (!p.contains(e.target) && e.target !== anchor) { p.remove(); document.removeEventListener('mousedown', close); } };
  setTimeout(() => document.addEventListener('mousedown', close), 0);
  $('#p-cancel', p).onclick = () => p.remove();
  $('#p-go', p).onclick = async () => {
    S.pad = +$('#p-pad', p).value; S.gap = +$('#p-gap', p).value;
    const src = $('#p-src', p).value, mode = $('#p-mode', p).value; p.remove();
    try {
      const clips = await suggest({ kill_ids: src === 'sel' ? [...S.sel] : null, multi_only: src === 'multi' });
      const prior = JSON.stringify(S.clips);
      if (mode === 'replace') S.clips = [];
      const k = appendClips(clips, prior); S.clipSel = null;
      renderGenerator(); toast(k ? `${k} sequence${k > 1 ? 's' : ''} created` : 'Nothing new to add', k ? 'ok' : '');
    } catch (e) { fail(e); }
  };
}

function clipTitle(c) { const r = roundOf(c.round); return `${r ? roundName(r) : 'R' + c.round}`; }


// ------------------------------------------------------------ cinematic tab
// Every clip can get one camera shot (stored on the clip as c.cine = {shot, where, seconds}). The shots themselves are
// made in cinematic.py; this page only picks them. The little pictures are top-down sketches from /api/cinematic/preview.
const cineCount = () => S.clips.filter(c => c.cine?.shot).length;
const cineTweaked = cn => !!(cn.mirror || +cn.fov || +cn.height || +cn.tilt || +cn.angle || +cn.loose || cn.smooth === false || (cn.sway ?? 100) !== 100 || cn.turn != null);
const cineCamera = (cn, shot) => { const all = S.style.cinematic.camera; return cn.camera || (!shot.victim && S.meta.cinematic_camera[all] ? all : shot.camera); };   // the camera a clip's shot ends up with
function cineTweakDialog(i) {
  const c = S.clips[i], cn = c.cine, shot = S.meta.cinematic_shots.find(s => s.id === cn.shot);
  const model = shot && !shot.victim ? S.meta.cinematic_on_model[cineCamera(cn, shot)] : null, turnDef = model ? Math.round(model.turn * 100) : 0;
  const num = (k, label, min, max, unit, def = 0) => `<label class="field">${label}<div class="slider"><input type="range" data-t="${k}" min="${min}" max="${max}" value="${+(cn[k] ?? def)}"><output>${+(cn[k] ?? def)}</output></div><span class="muted" style="font-size:11px">${unit}</span></label>`;
  modal({
    title: `Tweak: ${shot?.name || 'shot'} \u00b7 clip ${i + 1}`,
    body: `<div class="col" style="gap:12px"><label class="check"><input type="checkbox" data-t="mirror" ${cn.mirror ? 'checked' : ''}> Mirror (swap left and right)</label>
      <label class="check"><input type="checkbox" data-t="smooth" ${cn.smooth === false ? '' : 'checked'}> Smooth start and end <span class="muted">(off = constant speed)</span></label>
      ${num('angle', 'Camera angle', -180, 180, 'degrees around him: 0 = as designed, 90 = from the side, 180 = from the other side (use it to avoid a wall or get a better background)')}${num('loose', 'Looseness', 0, 100, 'percent: 0 = glued to him, higher = the camera floats and he drifts in the picture')}
      ${num('fov', 'Lens (field of view)', -40, 40, 'negative = zoomed in, positive = wider')}${num('height', 'Camera height', -60, 200, 'game units up (+) or down (-)')}${num('tilt', 'Tilt (roll)', -30, 30, 'degrees, a constant slant ("dutch angle")')}${model ? num('sway', 'Head motion', 0, 300, 'percent: how strongly the camera copies his head (lean, recoil, peek). 100 = as designed, 0 = steady', 100) + num('turn', 'Turn with him', 0, 100, 'percent: 100 = the camera swings round when he aims somewhere else, 0 = it keeps its direction', turnDef)
        : shot?.sway ? num('sway', 'Sway strength', 0, 300, 'percent: 100 = normal, 200 = rocks twice as much, 0 = no rocking', 100) : ''}
      <label class="check"><input type="checkbox" id="tw-all"> Use these tweaks on every clip with a shot</label></div>`,
    actions: [{ label: 'Reset', fn: () => { ['mirror', 'fov', 'height', 'tilt', 'smooth', 'sway', 'turn', 'angle', 'loose'].forEach(k => delete cn[k]); persist(); renderStudio(); } }, { label: 'Done', primary: true, fn: () => {
      const m = $('#overlay-root .modal'), t = k => $(`[data-t="${k}"]`, m), all = $('#tw-all', m).checked;
      const v = { mirror: t('mirror').checked, smooth: t('smooth').checked, fov: +t('fov').value, height: +t('height').value, tilt: +t('tilt').value, angle: +t('angle').value, loose: +t('loose').value, ...(t('sway') ? { sway: +t('sway').value } : {}), ...(t('turn') && (cn.turn != null || +t('turn').value !== turnDef) ? { turn: +t('turn').value } : {}) };
      (all ? S.clips.filter(x => x.cine) : [c]).forEach(x => Object.assign(x.cine, v));
      persist(); renderStudio();
    } }],
    onOpen: m => $$('input[type=range]', m.el).forEach(r => r.oninput = () => { r.closest('.slider').querySelector('output').textContent = r.value; }),
  });
}
const CINE_SKETCH = {};                                   // shot id -> sketch data (cached per distance)
async function cineSketch(shot, distance, camera) {
  const key = `${shot}@${distance}@${camera}`;
  return CINE_SKETCH[key] ||= await api('/api/cinematic/preview', { shot, distance, camera });
}
function cineSvg(d, w = 150, h = 96) {                   // player path = grey dots, camera path = accent line, triangles = where the camera points
  const pts = [...d.player, ...d.cam.map(c => [c[0], c[1]])];
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  const pad = 14, sc = Math.min((w - 2 * pad) / Math.max(1, x1 - x0), (h - 2 * pad) / Math.max(1, y1 - y0));
  const X = x => pad + (x - x0) * sc + ((w - 2 * pad) - (x1 - x0) * sc) / 2, Y = y => h - pad - (y - y0) * sc - ((h - 2 * pad) - (y1 - y0) * sc) / 2;
  const tri = (c, col) => { const a = -c[2] * Math.PI / 180, x = X(c[0]), y = Y(c[1]); const f = (r, t) => `${(x + Math.cos(a + t) * r).toFixed(1)},${(y + Math.sin(a + t) * r).toFixed(1)}`; return `<polygon points="${f(7, 0)} ${f(5, 2.5)} ${f(5, -2.5)}" fill="${col}"/>`; };
  const line = (arr, col, dash) => `<polyline fill="none" stroke="${col}" stroke-width="1.6" ${dash ? 'stroke-dasharray="2 3"' : ''} points="${arr.map(p => X(p[0]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' ')}"/>`;
  const last = d.player[d.player.length - 1], first = d.player[0];
  return `<svg viewBox="0 0 ${w} ${h}" class="cine-svg">${line(d.player, 'var(--muted)', true)}${line(d.cam, 'var(--accent)')}
    <circle cx="${X(first[0])}" cy="${Y(first[1])}" r="3" fill="var(--muted)"/><circle cx="${X(last[0])}" cy="${Y(last[1])}" r="4" fill="var(--text)"/>
    ${tri(d.cam[0], 'var(--accent)')}${tri(d.cam[d.cam.length - 1], 'var(--accent)')}</svg>`;
}
function cineSettingsHtml() {                             // used by the Cinematic tab and by the sequence editor (web/moments.js)
  const cams = S.meta.cinematic_camera;
  return `<label class="field">How the camera moves <select data-k="style.cinematic.camera"><option value="auto">Best for each shot</option>${Object.entries(cams).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select><span class="muted" style="font-size:11px">Each clip can have its own in the list below.</span></label>
      <label class="field">Camera distance <div class="slider"><input type="range" data-k="style.cinematic.distance" min="0.5" max="2" step="0.05"><output></output></div><span class="muted" style="font-size:11px">1 = default, higher keeps the camera farther away (helps in narrow spots)</span></label>
      <div class="field"><label class="check" style="margin-top:22px"><input type="checkbox" data-k="style.cinematic.hide_hud"> Hide the HUD during shots</label></div>
      <label class="field">Camera command <span class="muted" style="font-size:11px">(switches CS2 to the third-person view)</span><input type="text" data-k="style.cinematic.view_command"></label>
      <label class="field">Motion blur for clips with a shot <select data-k="style.cinematic.blur"><option value="video">Same as the video</option><option value="0">Off</option><option value="300">Light (300 fps)</option><option value="600">Medium (600 fps)</option><option value="900">Strong (900 fps)</option></select><span class="muted" style="font-size:11px">Applies to the whole clip. Higher = smoother camera moves, longer recording.</span></label>
      <label class="field">Follow timing <div class="slider"><input type="range" data-k="style.cinematic.timing" min="-60" max="60" step="4"><output></output></div><span class="muted" style="font-size:11px">milliseconds. If he slips to one side of the picture whenever he starts or stops moving, try 16 or 32.</span></label>
      <div class="field"><label class="check" style="margin-top:22px"><input type="checkbox" data-k="cfg.cine_sync"> Sync camera to game clock</label><span class="muted" style="font-size:11px">Turn on if every shot looks like normal spectating. The job log tells you after each recording.</span></div>`;
}
function renderCinematic() {
  const body = $('#tabbody'), shots = S.meta.cinematic_shots, where = S.meta.cinematic_where, cs = S.style.cinematic, cams = S.meta.cinematic_camera;
  const opts = (sel) => `<option value="">No shot</option>` + shots.map(s => `<option value="${s.id}" ${sel === s.id ? 'selected' : ''}>${esc(s.name)}</option>`).join('');
  const rows = S.clips.map((c, i) => {
    const cn = c.cine || {}, def = shots.find(s => s.id === cn.shot);
    return `<tr data-i="${i}"><td class="n">${i + 1}</td><td><b>${esc(clipTitle(c).replace('Round ', 'R'))}</b> ${esc(c.player)}<div class="muted" style="font-size:11px">${esc(c.label || '')} \u00b7 ${secs(c.end_tick - c.start_tick).toFixed(1)}s</div></td>
      <td><select data-f="shot">${opts(cn.shot)}</select></td>
      <td><select data-f="camera" ${cn.shot ? '' : 'disabled'}><option value="">${def ? `Default (${esc(def.victim || !cams[cs.camera] ? def.camera_name : cams[cs.camera])})` : 'Default'}</option>${Object.entries(cams).map(([k, v]) => `<option value="${k}" ${cn.camera === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></td>
      <td><select data-f="where" ${cn.shot ? '' : 'disabled'}>${Object.entries(where).map(([k, v]) => `<option value="${k}" ${(cn.where || def?.where) === k ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></td>
      <td><input type="number" data-f="seconds" min="1" max="30" step="0.5" style="width:70px" value="${cn.seconds || def?.seconds || ''}" ${cn.shot ? '' : 'disabled'}> <span class="muted">s</span></td>
      <td><button class="btn sm" data-tw ${cn.shot ? '' : 'disabled'}>${cineTweaked(cn) ? 'Tweaked' : 'Tweak'}</button></td></tr>`;
  }).join('');
  body.innerHTML = `
    <div class="card cine-note"><b>Third-person camera shots.</b> <span class="muted">Pick a shot for a clip and the recorder films the player from outside for a few seconds (HLAE), then goes back to his eyes. <i>Bolted to his head</i> copies every lean, recoil and peek; <i>Floats with him</i> is calmer; the other cameras keep their own direction while he turns. The player's model is shown and the HUD can be hidden.</span>
      <div class="muted" style="margin-top:6px">${I('shield', 'sm')} Still CS2 with <code>-insecure</code>, offline demos only. The camera is not checked against walls.</div></div>
    <div class="cine-grid" id="cine-grid">${shots.map(s => `<div class="cine-card" data-shot="${s.id}"><div class="cine-pic" data-pic="${s.id}"></div><b>${esc(s.name)}</b><div class="muted">${esc(s.blurb)}</div>
      <div class="row" style="margin-top:8px"><button class="btn sm" data-all="${s.id}" ${S.clips.length ? '' : 'disabled'}>Use on all clips</button></div></div>`).join('')}</div>
    <div class="card" style="margin-top:14px"><h3>Settings for all shots</h3><div class="grid3">
      ${cineSettingsHtml()}</div></div>
    <div class="card flush" style="margin-top:14px"><div class="seq-h" style="padding:12px 16px 0"><b>Clips</b><span class="muted">${cineCount()} of ${S.clips.length} with a shot</span><span class="grow"></span><button class="btn sm" id="cine-none" ${cineCount() ? '' : 'disabled'}>Remove all shots</button></div>
      ${S.clips.length ? `<table class="seq cine-tbl"><thead><tr><th></th><th>Clip</th><th>Shot</th><th>Camera</th><th>When</th><th>Length</th><th>Tweaks</th></tr></thead><tbody>${rows}</tbody></table>`
        : `<div class="empty-small">No sequences yet. Add clips in the Video generator tab (Create sequences), then come back here.</div>`}</div>`;
  wire(body, k => (k === 'style.cinematic.camera' ? renderStudio() : $$('[data-pic]', body).forEach(drawPic)));
  const drawPic = async el => { try { el.innerHTML = cineSvg(await cineSketch(el.dataset.pic, S.style.cinematic.distance, shots.find(s => s.id === el.dataset.pic).victim ? null : cs.camera)); } catch { /* the sketch is optional */ } };
  $$('[data-pic]', body).forEach(drawPic);
  $$('[data-all]', body).forEach(b => b.onclick = () => { const s = shots.find(x => x.id === b.dataset.all); S.clips.forEach(c => { c.cine = { shot: s.id, where: s.where, seconds: s.seconds }; }); persist(); renderStudio(); toast(`${s.name} set on ${S.clips.length} clip${S.clips.length > 1 ? 's' : ''}`, 'ok'); });
  $('#cine-none', body) && ($('#cine-none', body).onclick = () => { S.clips.forEach(c => { delete c.cine; }); persist(); renderStudio(); });
  $$('tr[data-i] [data-tw]', body).forEach(b => b.onclick = () => cineTweakDialog(+b.closest('tr').dataset.i));
  $$('tr[data-i] [data-f]', body).forEach(el => el.onchange = () => {
    const c = S.clips[+el.closest('tr').dataset.i], f = el.dataset.f;
    if (f === 'shot') { const s = shots.find(x => x.id === el.value); if (s) c.cine = { shot: s.id, where: s.where, seconds: s.seconds }; else delete c.cine; }
    else if (c.cine && f === 'camera') { if (el.value) c.cine.camera = el.value; else delete c.cine.camera; }
    else if (c.cine) c.cine[f] = f === 'seconds' ? Math.min(30, Math.max(1, +el.value || 3)) : el.value;
    persist(); renderStudio();
  });
}

// ------------------------------------------------------------ sequence editor
// One timeline per round (drag a clip to move it, drag its edges to trim it), a strip with the order of
// the final video, and a panel for the selected clip with exact times and a list of that player's kills.
// Every change applies at once, is confirmed at the top of the editor and can be undone (Ctrl+Z).
const SEQ = { whole: false, win: null, zoom: 1, undo: [], redo: [], note: null, noteTimer: 0, round: null, scroll: 0, dragFrom: null };
const MIN_CLIP = TICK;                                   // a clip is at least 1 second
const LEAD = 2 * TICK, TAIL = Math.round(1.5 * TICK);    // footage added before / after a kill that is pulled into a clip
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const secs = t => t / TICK;
const fmtT = s => `${Math.floor(Math.max(0, s) / 60)}:${(Math.max(0, s) % 60).toFixed(1).padStart(4, '0')}`;
const fmtD = s => `${s >= 0 ? '+' : '\u2212'}${Math.abs(s).toFixed(1)}s`;
const fadeOn = () => S.style.transition === 'fade';
const fadeLen = () => (fadeOn() ? Math.max(0, +S.style.transition_seconds || 0) : 0);
// the side (2 = T, 3 = CT) the clip's player was on in that round: the killfeed colours need it
const clipTeam = c => c.team ?? S.demo.kills.find(k => k.attacker_steamid === c.steamid && k.round === c.round)?.attacker_team ?? S.demo.kills.find(k => k.victim_steamid === c.steamid && k.round === c.round)?.victim_team ?? null;
const clipsKills = c => S.demo.kills.filter(k => k.attacker_steamid === c.steamid && k.round === c.round).sort((a, b) => a.tick - b.tick);
const clipsDeaths = c => S.demo.kills.filter(k => k.victim_steamid === c.steamid && k.round === c.round);
const FLAG_SHORT = { headshot: 'HS', wallbang: 'WB', thru_smoke: 'Smoke', blind: 'Blind', noscope: 'No-scope', airborne: 'Air', assisted_flash: 'Flash' };
function seqTotal() {            // length of the finished video (crossfades record a little extra, see recorder.fade_pad_seconds)
  const n = S.clips.length, t = fadeLen();
  return S.clips.reduce((a, c) => a + secs(c.end_tick - c.start_tick) + slowExtra(c), 0) + (n && t ? (n + 1) * t : 0);
}
function seqHeader() {
  const n = S.clips.length, el = $('#seq-count');
  if (el) el.textContent = `${n} sequence${n === 1 ? '' : 's'} \u00b7 about ${mmss(seqTotal())}`;
  for (const id of ['#g-clear', '#g-queue']) { const b = $(id); if (b) b.disabled = !n; }
}
function seqRefresh() { const sc = $('.tl-scroll'); if (sc) SEQ.scroll = sc.scrollLeft; renderSequences(); seqHeader(); }

// --- history + confirmation
function seqNote(text, undoable = true, kind = 'ok') {
  SEQ.note = { text, undoable, kind };
  clearTimeout(SEQ.noteTimer);
  SEQ.noteTimer = setTimeout(() => { SEQ.note = null; const el = $('#seq-note'); if (el) el.innerHTML = ''; }, 7000);
}
function noteHtml() {
  const n = SEQ.note; if (!n) return '';
  return `<span class="note-chip ${n.kind}">${I('check', 'sm')} ${esc(n.text)}${n.undoable ? ' <a href="#" data-act="undo">Undo</a>' : ''}</span>`;
}
function seqEdit(desc, fn) {
  const before = JSON.stringify(S.clips);
  fn();
  if (JSON.stringify(S.clips) === before) return false;
  SEQ.undo.push({ s: before, d: desc }); if (SEQ.undo.length > 100) SEQ.undo.shift();
  SEQ.redo = [];
  persist(); seqNote(desc); seqRefresh(); flashClip(S.clipSel);
  return true;
}
function seqUndo(redo) {
  const from = redo ? SEQ.redo : SEQ.undo, to = redo ? SEQ.undo : SEQ.redo, h = from.pop();
  if (!h) return;
  to.push({ s: JSON.stringify(S.clips), d: h.d });
  S.clips = JSON.parse(h.s);
  if (!S.clips.some(c => c.id === S.clipSel)) S.clipSel = S.clips[0]?.id || null;
  persist(); seqNote(`${redo ? 'Redone' : 'Undone'}: ${h.d}`, false, 'info'); seqRefresh(); flashClip(S.clipSel);
}
function flashClip(id) { requestAnimationFrame(() => $$(`[data-id="${id}"]`).forEach(el => { el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash'); })); }
if (!window._seqKeys) {
  window._seqKeys = true;
  document.addEventListener('keydown', e => {
    if (S.screen !== 'studio' || S.tab !== 'gen' || !$('#seqcard') || $('#overlay-root .scrim')) return;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || !(e.ctrlKey || e.metaKey)) return;
    const k = e.key.toLowerCase();
    if (k === 'z' && !e.shiftKey) { e.preventDefault(); seqUndo(false); }
    else if (k === 'y' || (k === 'z' && e.shiftKey)) { e.preventDefault(); seqUndo(true); }
  });
}

// --- changing a clip
function fitRange(c, s, e, keep) {          // keep = which side the user is moving ('s' | 'e'), the other side stays put
  const r = roundOf(c.round), lo = r.live_tick, hi = Math.max(r.end_tick + 3 * TICK, c.end_tick);   // a clip may run a little past the round end (the round_end event fires on the last kill)
  s = Math.round(s); e = Math.round(e);
  if (keep === 's') { s = clamp(s, lo, hi - MIN_CLIP); e = clamp(e, s + MIN_CLIP, hi); }
  else { e = clamp(e, lo + MIN_CLIP, hi); s = clamp(s, lo, e - MIN_CLIP); }
  return [s, e];
}
function setRange(c, s, e, keep = 's') {
  c.auto ||= [c.start_tick, c.end_tick];
  [c.start_tick, c.end_tick] = fitRange(c, s, e, keep);
}
const seqIndex = id => S.clips.findIndex(c => c.id === id);
function adjustClip(id, side, deltaSec) {
  const c = S.clips.find(x => x.id === id), i = seqIndex(id), s0 = c.start_tick, e0 = c.end_tick;
  const d = Math.round(deltaSec * TICK);
  const r = side === 's' ? fitRange(c, s0 + d, e0, 's') : fitRange(c, s0, e0 + d, 'e');
  if (r[0] === s0 && r[1] === e0) { seqNote('Already at the edge of the round, nothing changed', false, 'warn'); seqRefresh(); return; }
  seqEdit(describeRangeAfter(c, i, r, s0, e0), () => setRange(c, r[0], r[1], side));
}
function describeRangeAfter(c, i, r, s0, e0) {
  const parts = [];
  if (r[0] !== s0) parts.push(`start ${fmtD(secs(r[0] - s0))}`);
  if (r[1] !== e0) parts.push(`end ${fmtD(secs(r[1] - e0))}`);
  return `Clip ${i + 1}: ${parts.join(', ')} (now ${secs(r[1] - r[0]).toFixed(1)}s)`;
}
function includeKills(c, ticks) {          // widen the clip so every tick in `ticks` is inside, with some footage around it
  let s = c.start_tick, e = c.end_tick;
  for (const t of ticks) { if (t - LEAD < s) s = t - LEAD; if (t + TAIL > e) e = t + TAIL; }
  const r = fitRange(c, s, e, 's'), i = seqIndex(c.id), n = ticks.filter(t => t < c.start_tick || t > c.end_tick).length;
  seqEdit(`Clip ${i + 1}: ${n ? `now includes ${n === 1 ? 'the kill' : n + ' more kills'}` : 'margin added around the kill'} (${secs(r[1] - r[0]).toFixed(1)}s)`, () => setRange(c, r[0], r[1], 's'));
}

function renderSequences() {
  const card = $('#seqcard'); if (!card) return;
  if (!S.clips.length) {
    card.innerHTML = `<div class="empty-small" style="padding:46px 10px"><b style="color:var(--text);font-size:15px">No sequences yet</b><br>Select kills on the Players tab and press <b>Add to sequence</b>, or press <b>Create sequences</b> above.</div>`;
    return;
  }
  if (!S.clips.some(c => c.id === S.clipSel)) S.clipSel = S.clips[0].id;
  const sel = S.clips.find(c => c.id === S.clipSel), si = seqIndex(sel.id);
  if (SEQ.round == null || !roundOf(SEQ.round)) SEQ.round = sel.round;
  const rd = roundOf(SEQ.round) || roundOf(sel.round);
  const roundsWith = new Set(S.clips.map(c => c.round));
  const t = fadeLen();

  // ---- overview of the whole match
  const ov = S.demo.rounds.map(r => {
    const n = S.clips.filter(c => c.round === r.round).length, span = Math.max(1, r.end_tick - r.live_tick);
    return `<button class="ov-r ${r.round === SEQ.round ? 'on' : ''} ${n ? 'has' : ''}" data-ovr="${r.round}" style="flex:${span}" title="${esc(roundName(r))}${n ? ` \u00b7 ${n} clip${n > 1 ? 's' : ''}` : ''}">${r.knife ? 'K' : r.game_round}${n ? `<i>${n}</i>` : ''}</button>`;
  }).join('');

  // ---- strip: the order of the final video
  const strip = S.clips.map((c, i) => `${i && fadeOn() ? `<span class="xf" title="Crossfade ${t}s">\u29d6</span>` : ''}<div class="si ${c.id === S.clipSel ? 'on' : ''}" draggable="true" data-id="${c.id}" data-si="${i}" style="flex:${Math.max(1, secs(c.end_tick - c.start_tick))} 1 ${96}px" title="${esc(c.label)} \u2014 drag to reorder">
      <span class="n">${i + 1}</span><span class="tt"><b>${esc(clipTitle(c).replace('Round ', 'R'))}</b> ${esc(c.player)}</span><span class="mm">${c.kills}K \u00b7 ${secs(c.end_tick - c.start_tick).toFixed(1)}s</span></div>`).join('');

  // ---- the round timeline
  const here = S.clips.map((c, i) => ({ c, i })).filter(x => x.c.round === rd.round);
  // the visible window: the whole round, or (default) just the clips with 10 s around them so they are big enough to grab
  let T0 = rd.live_tick, T1 = rd.end_tick;
  const lo0 = Math.min(...here.map(x => x.c.start_tick), T1), hi0 = Math.max(...here.map(x => x.c.end_tick), T0);
  for (const { c } of here) { T0 = Math.min(T0, c.start_tick); T1 = Math.max(T1, c.end_tick); }
  const W = SEQ.win;
  if (SEQ.whole) { SEQ.win = null; }
  else {
    if (!W || W.round !== rd.round || lo0 < W.t0 || hi0 > W.t1) SEQ.win = { round: rd.round, t0: Math.max(T0, lo0 - 10 * TICK), t1: Math.min(T1, hi0 + 10 * TICK) };
    T0 = SEQ.win.t0; T1 = SEQ.win.t1;
  }
  const span = Math.max(1, T1 - T0), pct = tk => ((tk - T0) / span * 100).toFixed(3);
  const total = span / TICK;
  const step = [1, 2, 5, 10, 15, 30, 60].find(s => total / s <= 12 * SEQ.zoom) || 60;
  let ruler = '';
  for (let s = Math.ceil((T0 - rd.live_tick) / TICK / step) * step; rd.live_tick + s * TICK <= T1; s += step) {
    ruler += `<div class="rt" style="left:${pct(rd.live_tick + s * TICK)}%"><span>${mmss(Math.max(0, s))}</span></div>`;
  }
  const laneH = {};                                       // lanes with effects are taller
  const lanes = here.map(({ c, i }) => {
    const kills = clipsKills(c), deaths = clipsDeaths(c), isSel = c.id === S.clipSel;
    const marks = kills.map((k, j) => {
      const inside = k.tick >= c.start_tick && k.tick <= c.end_tick;
      const near = inside && ((k.tick - c.start_tick) / TICK + t < 0.5 || (c.end_tick - k.tick) / TICK + t < 1.0);
      return `<span class="km ${inside ? (near ? 'near' : 'in') : 'out'}" style="left:${pct(k.tick)}%" title="Kill ${j + 1} \u00b7 ${fmtT(secs(k.tick - rd.live_tick))} \u00b7 ${esc(wname(k.weapon))} \u2192 ${esc(k.victim)}${inside ? (near ? ' \u00b7 very close to the edge of the clip' : '') : ' \u00b7 NOT in this clip'}">${j + 1}</span>`;
    }).join('') + deaths.map(k => `<span class="dm" style="left:${pct(k.tick)}%" title="${esc(c.player)} dies \u00b7 ${fmtT(secs(k.tick - rd.live_tick))}">\u00d7</span>`).join('');
    const bars = fxBars(c, pct);
    laneH[c.id] = 58 + bars.rows * 17;
    const padPct = (t / Math.max(0.1, secs(c.end_tick - c.start_tick)) * 100).toFixed(2);
    return `<div class="lane ${isSel ? 'on' : ''}" style="height:${laneH[c.id]}px">${marks}${bars.html}
      <div class="blk ${isSel ? 'on' : ''}" data-id="${c.id}" style="left:${pct(c.start_tick)}%;width:${((c.end_tick - c.start_tick) / span * 100).toFixed(3)}%">
        ${t ? `<i class="pad l" style="width:${padPct}%" title="Extra ${t}s recorded for the crossfade"></i><i class="pad r" style="width:${padPct}%" title="Extra ${t}s recorded for the crossfade"></i>` : ''}
        <b class="h hl" data-h="l"></b><span class="bl"><em>${i + 1}</em> ${esc(c.label)}</span><span class="bt"></span><b class="h hr" data-h="r"></b></div></div>`;
  }).join('');
  const labels = here.map(({ c, i }) => `<div class="ll ${c.id === S.clipSel ? 'on' : ''}" style="height:${laneH[c.id]}px" data-id="${c.id}" data-pick="${c.id}"><em>${i + 1}</em><span>${esc(c.player)}<small>${c.kills}K \u00b7 ${secs(c.end_tick - c.start_tick).toFixed(1)}s</small></span></div>`).join('');
  const neighbours = [...roundsWith].map(r => roundOf(r)).filter(Boolean).sort((a, b) => a.round - b.round);
  const ni = neighbours.findIndex(r => r.round === rd.round);

  // ---- the selected clip
  const kills = clipsKills(sel), r0 = rd.live_tick;
  const inC = k => k.tick >= sel.start_tick && k.tick <= sel.end_tick;
  const out = kills.filter(k => !inC(k));
  const rows = kills.map((k, j) => {
    const inside = inC(k), near = inside && ((k.tick - sel.start_tick) / TICK + t < 0.5 || (sel.end_tick - k.tick) / TICK + t < 1.0);
    const st = !inside ? '<span class="chip bad">Not in clip</span>' : near ? '<span class="chip warn">Very close to the edge</span>' : '<span class="chip ok">In clip</span>';
    return `<tr class="${inside ? '' : 'dim'}"><td>${j + 1}</td><td class="mono">${fmtT(secs(k.tick - r0))}</td><td>${wsvg(k.weapon, k.attacker_team)}</td><td>${esc(k.victim)}</td>
      <td class="muted">${(k.flags || []).map(f => FLAG_SHORT[f] || f).join(' \u00b7 ')}</td><td>${st}</td><td>${fxKillCell(sel, k.tick, inside)}</td>
      <td style="text-align:right">${inside && !near ? '' : `<button class="btn sm" data-inc="${k.tick}">${inside ? 'Add margin' : 'Include'}</button>`}</td></tr>`;
  }).join('');
  const stepper = (side, label, val) => `<div class="stp"><span class="lb">${label}</span>
      <div class="sb"><button data-adj="${side}:-1" title="1 second earlier">\u22121s</button><button data-adj="${side}:-0.1" title="0.1 second earlier">\u22120.1</button>
      <input type="number" step="0.1" data-set="${side}" value="${val.toFixed(1)}" title="seconds into the round">
      <button data-adj="${side}:0.1" title="0.1 second later">+0.1</button><button data-adj="${side}:1" title="1 second later">+1s</button></div></div>`;
  const changed = sel.auto && (sel.auto[0] !== sel.start_tick || sel.auto[1] !== sel.end_tick);
  card.innerHTML = `
    <div class="seq-bar">
      <button class="btn sm" data-act="undo" ${SEQ.undo.length ? '' : 'disabled'} title="Ctrl+Z">\u21b6 Undo</button><button class="btn sm" data-act="redo" ${SEQ.redo.length ? '' : 'disabled'} title="Ctrl+Y">\u21b7 Redo</button>
      <span id="seq-note" class="grow">${noteHtml()}</span>
      ${t ? `<span class="muted" style="font-size:11px">Crossfade ${t}s: each clip is recorded ${t}s longer on both sides so no kill is lost in the blend</span>` : ''}
    </div>
    <div class="seq-sec"><div class="ov">${ov}</div><div class="muted ov-h">Match overview \u00b7 click a round to open it. Numbers show how many clips it has.</div></div>
    <div class="seq-sec"><div class="seq-h"><b>Order in the video</b><span class="muted">drag to reorder</span></div><div class="strip">${strip}</div></div>
    <div class="seq-sec"><div class="seq-h"><b>${esc(roundName(rd))}</b><span class="muted">${mmss(rd.end_tick / TICK - rd.live_tick / TICK)} long</span><span class="grow"></span>
      <button class="btn sm ${SEQ.whole ? 'primary' : ''}" data-act="whole" title="Show the entire round instead of just the area around the clips">Whole round</button><button class="btn sm ghost" data-act="rprev" ${ni > 0 ? '' : 'disabled'} title="Previous round with clips">\u25c0</button><button class="btn sm ghost" data-act="rnext" ${ni >= 0 && ni < neighbours.length - 1 ? '' : 'disabled'} title="Next round with clips">\u25b6</button>
      <span class="muted">Zoom</span><button class="btn sm" data-act="zout">\u2212</button><span class="muted" style="min-width:28px;text-align:center">${SEQ.zoom}\u00d7</span><button class="btn sm" data-act="zin">+</button></div>
      ${here.length ? `<div class="tl-grid"><div class="tl-labels"><div class="tl-corner"></div>${labels}</div>
        <div class="tl-scroll"><div class="tl-inner" style="width:${SEQ.zoom * 100}%" data-t0="${T0}" data-span="${span}"><div class="tl-ruler">${ruler}</div>${lanes}</div></div></div>
        <div class="muted" style="font-size:11px;padding:6px 2px 0">Drag a block to move it \u00b7 drag its edges to trim \u00b7 hold Alt for free movement \u00b7 the thin bars are effects and shots: click to change, drag their ends</div><div class="legend"><span><i class="km in">1</i> kill inside the clip</span><span><i class="km near">2</i> kill very close to the clip edge</span><span><i class="km out">3</i> kill NOT in the clip</span><span><i class="dm">\u00d7</i> player dies</span></div>`
        : `<div class="empty-small" style="padding:26px">No clips in this round yet. Pick a round that has a number on the overview.</div>`}</div>
    <div class="seq-sec detail"><div class="seq-h"><b>Clip ${si + 1} of ${S.clips.length}</b><input type="text" id="cl-name" value="${esc(sel.label)}" style="height:28px;max-width:230px"><span class="muted">${esc(sel.player)} \u00b7 ${esc(clipTitle(sel))}</span><span class="grow"></span>
        <button class="btn sm" data-act="earlier" ${si > 0 ? '' : 'disabled'}>\u25c0 Earlier in video</button><button class="btn sm" data-act="later" ${si < S.clips.length - 1 ? '' : 'disabled'}>Later in video \u25b6</button><button class="btn sm" data-act="dup">Duplicate</button><button class="btn sm" data-act="remove">${I('trash', 'sm')} Remove</button></div>
      <div class="stp-row">${stepper('s', 'Starts at', secs(sel.start_tick - r0))}${stepper('e', 'Ends at', secs(sel.end_tick - r0))}
        <div class="stp"><span class="lb">Length</span><div class="len">${secs(sel.end_tick - sel.start_tick).toFixed(1)}s${changed ? `<small>automatic was ${secs(sel.auto[1] - sel.auto[0]).toFixed(1)}s</small>` : ''}</div>${changed ? '<button class="btn sm" data-act="reset" style="margin-top:6px">Reset to automatic</button>' : ''}</div></div>
      <div class="muted" style="font-size:11px;margin:4px 0 10px">Times are seconds into the round. Changes apply immediately, the block above moves and you get a confirmation at the top.</div>
      <div class="seq-h"><b>Kills in this round</b><span class="muted">${kills.length - out.length} of ${kills.length} in this clip</span><span class="grow"></span>
        ${out.length ? `<button class="btn sm primary" data-act="incall">Include all ${kills.length} kills</button>` : '<span class="chip ok">All kills are in the clip</span>'}</div>
      <table class="seq kt"><tbody>${rows || '<tr><td class="muted">No kills by this player in the round.</td></tr>'}</tbody></table>${fxPanel(sel)}</div>`;

  // ---- wiring
  const sc = $('.tl-scroll', card); if (sc) sc.scrollLeft = SEQ.scroll;
  const act = (a, e) => {
    e && e.preventDefault();
    const c = sel, i = si;
    if (a === 'undo') seqUndo(false); else if (a === 'redo') seqUndo(true);
    else if (a === 'whole') { SEQ.whole = !SEQ.whole; SEQ.scroll = 0; seqRefresh(); }
    else if (a === 'zin') { SEQ.zoom = Math.min(16, SEQ.zoom * 2); seqRefresh(); } else if (a === 'zout') { SEQ.zoom = Math.max(1, SEQ.zoom / 2); seqRefresh(); }
    else if (a === 'rprev' || a === 'rnext') { const n = neighbours[ni + (a === 'rnext' ? 1 : -1)]; if (n) { SEQ.round = n.round; S.clipSel = S.clips.find(x => x.round === n.round).id; SEQ.scroll = 0; seqRefresh(); } }
    else if (a === 'earlier' || a === 'later') {
      const j = i + (a === 'later' ? 1 : -1); if (j < 0 || j >= S.clips.length) return;
      seqEdit(`Clip ${i + 1} moved ${a === 'later' ? 'later' : 'earlier'} in the video (now #${j + 1})`, () => { [S.clips[i], S.clips[j]] = [S.clips[j], S.clips[i]]; });
    }
    else if (a === 'remove') seqEdit(`Removed clip ${i + 1} (${c.label})`, () => { S.clips.splice(i, 1); S.clipSel = (S.clips[i] || S.clips[i - 1])?.id || null; });
    else if (a === 'dup') seqEdit(`Duplicated clip ${i + 1}`, () => { const d = { ...JSON.parse(JSON.stringify(c)), id: cid() }; S.clips.splice(i + 1, 0, d); S.clipSel = d.id; });
    else if (a === 'reset') seqEdit(`Clip ${i + 1} reset to the automatic length`, () => { [c.start_tick, c.end_tick] = c.auto; delete c.auto; });
    else if (a === 'incall') includeKills(c, kills.map(k => k.tick));
  };
  $$('[data-act]', card).forEach(b => b.onclick = e => act(b.dataset.act, e));
  $$('[data-ovr]', card).forEach(b => b.onclick = () => { SEQ.round = +b.dataset.ovr; const c = S.clips.find(x => x.round === SEQ.round); if (c) S.clipSel = c.id; SEQ.scroll = 0; seqRefresh(); });
  $$('[data-pick]', card).forEach(b => b.onclick = () => { S.clipSel = b.dataset.pick; seqRefresh(); });
  $$('[data-adj]', card).forEach(b => b.onclick = () => { const [sd, d] = b.dataset.adj.split(':'); adjustClip(sel.id, sd, +d); });
  $$('[data-set]', card).forEach(inp => inp.onchange = () => {
    const sd = inp.dataset.set, tk = r0 + Math.round(+inp.value * TICK), s0 = sel.start_tick, e0 = sel.end_tick;
    const r = sd === 's' ? fitRange(sel, tk, e0, 's') : fitRange(sel, s0, tk, 'e');
    if (r[0] === s0 && r[1] === e0) { seqNote('That time is outside the round or too short, nothing changed', false, 'warn'); seqRefresh(); return; }
    seqEdit(describeRangeAfter(sel, si, r, s0, e0), () => setRange(sel, r[0], r[1], sd));
  });
  $$('[data-inc]', card).forEach(b => b.onclick = () => includeKills(sel, [+b.dataset.inc]));
  wireFx(card, sel, si);
  const nm = $('#cl-name', card); if (nm) nm.oninput = () => { sel.label = nm.value; persist(); };

  // strip: select + reorder by dragging
  $$('.si', card).forEach(el => {
    el.onclick = () => { S.clipSel = el.dataset.id; SEQ.round = S.clips[+el.dataset.si].round; SEQ.scroll = 0; seqRefresh(); };
    el.ondragstart = e => { SEQ.dragFrom = +el.dataset.si; e.dataTransfer.effectAllowed = 'move'; try { e.dataTransfer.setData('text/plain', el.dataset.si); } catch { /* ok */ } };
    el.ondragover = e => { e.preventDefault(); el.classList.add('over'); };
    el.ondragleave = () => el.classList.remove('over');
    el.ondrop = e => {
      e.preventDefault(); el.classList.remove('over');
      const from = SEQ.dragFrom, to = +el.dataset.si; SEQ.dragFrom = null;
      if (from == null || from === to) return;
      seqEdit(`Clip ${from + 1} moved to position ${to + 1}`, () => { const [m] = S.clips.splice(from, 1); S.clips.splice(to, 0, m); });
    };
  });

  // timeline: drag a block to move it, drag an edge to trim
  const inner = $('.tl-inner', card);
  if (inner) inner.onpointerdown = e => {
    const bar = e.target.closest('.fxb'); if (bar && e.button === 0) { dragFx(e, bar, inner, span); return; }
    const blk = e.target.closest('.blk'); if (!blk || e.button !== 0) return;
    const c = S.clips.find(x => x.id === blk.dataset.id), i = seqIndex(c.id);
    const mode = e.target.dataset.h || 'move', ppt = inner.getBoundingClientRect().width / span;
    const s0 = c.start_tick, e0 = c.end_tick, x0 = e.clientX, lo = Math.max(rd.live_tick, T0), hi = Math.min(Math.max(rd.end_tick, e0), T1);
    let a = s0, b = e0, moved = false;
    const free = ev => ev.altKey;
    const snap = (v, ev) => (free(ev) ? Math.round(v) : Math.round(Math.round(v / (TICK / 10)) * (TICK / 10)));
    const label = $('.bt', blk);
    blk.setPointerCapture(e.pointerId); blk.classList.add('drag'); e.preventDefault();
    blk.onpointermove = ev => {
      const dx = ev.clientX - x0; if (Math.abs(dx) > 3) moved = true; if (!moved) return;
      const dt = dx / ppt;
      if (mode === 'move') { const len = e0 - s0; a = clamp(snap(s0 + dt, ev), lo, hi - len); b = a + len; }
      else if (mode === 'l') { a = clamp(snap(s0 + dt, ev), lo, e0 - MIN_CLIP); b = e0; }
      else { b = clamp(snap(e0 + dt, ev), s0 + MIN_CLIP, hi); a = s0; }
      blk.style.left = `${(a - T0) / span * 100}%`; blk.style.width = `${(b - a) / span * 100}%`;
      label.textContent = `${fmtT(secs(a - lo))} \u2013 ${fmtT(secs(b - lo))} \u00b7 ${secs(b - a).toFixed(1)}s`;
    };
    blk.onpointerup = blk.onpointercancel = ev => {
      blk.onpointermove = blk.onpointerup = blk.onpointercancel = null; blk.classList.remove('drag');
      if (!moved) { S.clipSel = c.id; seqRefresh(); return; }
      S.clipSel = c.id;
      if (a === s0 && b === e0) { seqRefresh(); return; }
      const what = mode === 'move' ? `moved ${fmtD(secs(a - s0))}` : null;
      seqEdit(what ? `Clip ${i + 1} ${what} (now ${fmtT(secs(a - lo))} \u2013 ${fmtT(secs(b - lo))})` : describeRangeAfter(c, i, [a, b], s0, e0), () => setRange(c, a, b, mode === 'r' ? 'e' : 's'));
    };
  };
}

async function addToQueue() {
  try {
    const name = `${S.demo.file_name.replace(/\.(dem|zst|bz2)/g, '')} \u00b7 ${playerOf(S.clips[0].steamid)?.name || ''}`;
    await api('/api/queue/add', { demo: S.demo.id, name, clips: S.clips.map(c => ({ ...c, team: clipTeam(c) })), sequence: S.clips.map(c => c.id), style: S.style, map_pic: S.mapPics[S.demo.id] || null });
    await refreshQueue();
    toast('Added to the render queue', 'ok'); go('queue');
  } catch (e) { fail(e); }
}

// ============================================================ generic bindings + modal
// ---- live previews: run at once, and again right after if something changed meanwhile (so a drag feels real-time)
const liveTrigger = fn => {
  let busy = false, again = false;
  const go = async () => { busy = true; try { await fn(); } finally { busy = false; if (again) { again = false; go(); } } };
  return () => { if (busy) again = true; else go(); };
};
function setBlobSrc(img, blob) { const old = img.src; img.src = URL.createObjectURL(blob); if (old && old.startsWith('blob:')) URL.revokeObjectURL(old); }
// a colour swatch opens its picker only when the swatch itself is clicked, not the empty space of the label around it
document.addEventListener('click', e => {
  const lb = e.target.closest && e.target.closest('label');
  if (lb && e.target.type !== 'color' && lb.querySelector('input[type=color]') && !lb.querySelector('input:not([type=color]), select, textarea') && !e.target.closest('button')) e.preventDefault();
}, true);

// the <output> next to a slider becomes a small number box: it shows the value and can be typed into
function sliderNum(el) {
  if (el._num) return el._num;
  const out = el.closest('.slider, .s')?.querySelector('output') || el.parentElement.querySelector('output');
  if (!out) return null;
  const n = document.createElement('input');
  n.type = 'number'; n.className = 'snum'; n.min = el.min; n.max = el.max; n.step = el.step && el.step !== 'any' ? el.step : '1'; n.value = el.value;
  n.title = 'Click to type an exact value';
  out.replaceWith(n); el._num = n;
  const free = 'free' in el.dataset;       // free sliders take any number: the slider range grows to fit it
  if (free) { n.removeAttribute('min'); n.removeAttribute('max'); }
  n.onchange = () => {
    let v = parseFloat(n.value);
    if (Number.isNaN(v)) { n.value = el.value; return; }
    if (free) { if (v > +el.max) el.max = v; if (v < +el.min) el.min = v; } else v = Math.min(+el.max, Math.max(+el.min, v));
    el.value = v; el.dispatchEvent(new Event('input', { bubbles: true }));
    n.value = free ? v : el.value;
  };
  n.onkeydown = e => { if (e.key === 'Enter') { n.onchange(); n.blur(); } e.stopPropagation(); };
  return n;
}
const showVal = (el, v) => { if ('free' in el.dataset && el.type === 'range') { if (+v > +el.max) el.max = v; if (+v < +el.min) el.min = v; el.value = v; } const n = el.type === 'range' ? sliderNum(el) : null; if (n) { n.value = v; return; } const o = el.closest('.slider')?.querySelector('output'); if (o) o.textContent = v; };
function wire(root, onChange) {
  $$('[data-k]', root).forEach(el => {
    const k = el.dataset.k, v = get(S, k);
    if ('free' in el.dataset && el.type === 'range' && v != null && v !== '') { if (+v > +el.max) el.max = v; if (+v < +el.min) el.min = v; }
    if (el.type === 'checkbox') el.checked = !!v;
    else if (el.type === 'radio') el.checked = String(v) === el.value;
    else el.value = v ?? '';
    const ranged = el.type === 'range' ? sliderNum(el) : null;
    const out = ranged || el.closest('.slider')?.querySelector('output') || el.parentElement.querySelector('output');
    const show = x => { if (!out) return; if (out.tagName === 'INPUT') { if (document.activeElement !== out) out.value = x; } else out.textContent = x; };
    show(v);
    const ev = ['range', 'text', 'number', 'search', 'color'].includes(el.type) || el.tagName === 'TEXTAREA' ? 'input' : 'change';   // colour: live while dragging in the picker
    el.addEventListener(ev, () => {
      let nv;
      if (el.type === 'checkbox') nv = el.checked;
      else if (el.type === 'radio') { if (!el.checked) return; nv = el.value; }
      else if (el.type === 'number' || el.type === 'range' || 'num' in el.dataset) nv = el.value === '' ? 0 : Number(el.value);
      else if ('bool' in el.dataset) nv = el.value === 'true';
      else nv = el.value;
      set(S, k, nv); show(nv);
      k.startsWith('cfg.') ? persistCfg(k.slice(4)) : persist();
      onChange && onChange(k, nv);
    });
  });
}
function modal({ title, body, wide, actions = [], onOpen, onClose }) {
  const sc = document.createElement('div'); sc.className = 'scrim';
  sc.innerHTML = `<div class="modal ${wide ? 'wide' : ''}"><header><h2>${esc(title)}</h2><button class="btn ghost icon-btn right" data-x>${I('x')}</button></header><div class="body">${body}</div><footer></footer></div>`;
  $('#overlay-root').appendChild(sc);
  let closed = false;
  const close = () => { if (closed) return; closed = true; sc.remove(); document.removeEventListener('keydown', esc_); onClose && onClose(); };
  const esc_ = e => { if (e.key === 'Escape' && $('#overlay-root').lastElementChild === sc) close(); };   // only the top dialog
  document.addEventListener('keydown', esc_);
  sc.onmousedown = e => { if (e.target === sc) close(); };
  $('[data-x]', sc).onclick = close;
  const f = $('footer', sc);
  if (!actions.length) f.remove();
  actions.forEach(a => { const b = document.createElement('button'); b.className = 'btn' + (a.primary ? ' primary' : ''); b.textContent = a.label; b.onclick = () => { const r = a.fn && a.fn(); if (r !== false) close(); }; f.appendChild(b); });
  const m = { el: sc, close, body: $('.body', sc) };
  onOpen && onOpen(m);
  return m;
}

// ============================================================ dialogs
const HUDS = [['live', 'Live-player HUD', 'Health, ammo, money and radar like the player had'], ['spectator', 'Spectator HUD', "CS2's normal spectator overlay"], ['killfeed', 'Kill feed only', 'Crosshair and kill feed'], ['none', 'No HUD', 'Just the picture']];
function settingsDialog(tab = 'interface') {
  let cur = tab, root;
  modal({
    title: 'Edit sequence settings', wide: true,
    body: `<p class="muted" style="margin-top:0">These settings apply to the whole video.</p><div class="tabs" id="mt"><button data-t="interface">Interface</button><button data-t="recording">Recording</button><button data-t="visual">Visual</button></div><div id="mb"></div>`,
    actions: [{ label: 'Done', primary: true }], onClose: () => renderStudio(),
    onOpen: mm => { root = mm.el; $$('#mt button', root).forEach(b => b.onclick = () => { cur = b.dataset.t; show(); }); show(); },
  });
  function show() {
    $$('#mt button', root).forEach(b => b.classList.toggle('on', b.dataset.t === cur));
    const mb = $('#mb', root);
    const st = S.style;
    if (cur === 'interface') {
      mb.innerHTML = `<div class="section-title">HUD</div><div class="hud-opts">${HUDS.map(([v, t, d]) => `<label class="opt ${st.hud_style === v ? 'on' : ''}"><input type="radio" name="hud" data-k="style.hud_style" value="${v}"><b>${t}</b><span>${d}</span></label>`).join('')}</div>
        ${st.hud_style === 'live' ? `<div class="note" style="margin-top:10px">Uses HLAE's <b>mirv_pov</b>. If it does not look right, press <b>Run HUD test</b> in Settings. Needs HLAE ${'2.194.0'} or newer.</div>` : ''}
        <div class="section-title" style="margin-top:18px">Clean up the picture</div>
        <div class="col" style="gap:2px"><label class="check"><input type="checkbox" data-k="style.hide_demo_ui"> Hide the demo playback bar</label>
        <label class="check"><input type="checkbox" data-k="style.hide_build_info"> Hide the build date text (bottom left)</label>
        <label class="check"><input type="checkbox" data-k="style.hide_spec_clutter"> Hide spectator key hints and the TrueView status text</label></div>`;
      wire(mb, k => { if (k === 'style.hud_style') show(); });
    } else if (cur === 'recording') {
      mb.innerHTML = `<div class="grid2"><label class="field">Transition between clips<select data-k="style.transition"><option value="cut">Hard cut</option><option value="fade">Cross-fade</option></select></label>
        <label class="field">Fade length (s)<input type="number" data-k="style.transition_seconds" step="0.1" min="0.1" max="3"></label></div>
        <div class="section-title" style="margin-top:16px">Background music</div>
        <div class="grid2"><label class="field">Music file (mp3, wav, ...)<div class="row"><input type="text" data-k="style.music_path" placeholder="optional"><button class="btn" id="mu-b">Browse</button></div></label>
        <label class="field">Music volume<div class="slider"><input type="range" data-k="style.music_volume" min="0" max="1" step="0.05"><output></output></div></label></div>
        <div class="note info" style="margin-top:16px">Resolution, FPS, quality and encoder are on the Video generator tab.</div>`;
      wire(mb); $('#mu-b', mb).onclick = async () => { const p = await pickFile('file', 'Choose music', [['Audio', '*.mp3 *.wav *.ogg *.flac *.m4a']]); if (p) { S.style.music_path = p; persist(); show(); } };
    } else {
      const g = st.grade, mbl = st.motion_blur, d = st.dof;
      mb.innerHTML = `<div class="section-title">Effects</div>
        <div class="grid2">
          <label class="field">Motion blur<select data-k="style.motion_blur" data-num>${BLUR_OPTS.map(o => `<option value="${o[0]}">${o[1]}</option>`).join('')}</select><span class="hint">Records at a higher frame rate and blends down. Bigger files, slower render.</span></label>
          <div class="field">Depth of field (edge blur)<label class="check" style="color:var(--text)"><input type="checkbox" data-k="style.dof.on"> Enable</label>
            <span class="hint">Blur strength</span><div class="slider"><input type="range" data-k="style.dof.strength" min="5" max="100"><output></output></div>
            <span class="hint">Sharp area size</span><div class="slider"><input type="range" data-k="style.dof.focus" min="0" max="100"><output></output></div></div>
          <div class="field">Color correction<div class="linkrow" id="v-color"><span>${esc(S.meta.grade_presets[g.preset])}</span><span class="v">Edit ${I('chev', 'sm')}</span></div></div>
          <label class="field">Environment (world tint)<select data-k="style.grade.world">${Object.entries(S.meta.world_tints).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select>
            <span class="hint">Tint strength</span><div class="slider"><input type="range" data-k="style.grade.world_strength" min="0" max="100"><output></output></div></label>
          <div class="field">ReShade<label class="check" style="color:var(--text)"><input type="checkbox" data-k="style.reshade.on"> Use my ReShade preset</label><span class="hint">Needs ReShade installed for cs2.exe and a preset chosen in Settings &gt; Tools. Experimental.</span></div>
          <div class="field">Camera and weapon<div class="linkrow" id="v-cam"><span>Bob, recoil, viewmodel</span><span class="v">Edit ${I('chev', 'sm')}</span></div></div>
        </div>
        <div class="section-title" style="margin-top:18px">Skybox, smoke and other in-game colors</div>
        <label class="field">Extra console commands, run once before the first clip (one per line)<textarea rows="3" data-k="style.extra_cmds" placeholder="e.g. a mirv_sky or cvar line you want"></textarea>
          <span class="hint">Skybox and smoke colors are done with HLAE commands (mirv_sky, mirv_colors). Paste the exact lines here once you know them.</span></label>
        <div class="note info" style="margin-top:12px">Color correction, tint, motion blur and edge blur are applied to the finished picture, so the HUD is tinted too.</div>`;
      wire(mb, k => { if (k === 'style.dof.on' || k === 'style.grade.world') {} });
      $('#v-color', mb).onclick = () => colorDialog(); $('#v-cam', mb).onclick = () => cameraDialog();
    }
  }
}

function colorDialog() {
  let root, maps = [], view = null, loaded = null, turnNo = 0, settle;
  const m = modal({
    title: 'Color correction', wide: true, onClose: () => { persist(); S.tab === 'gen' && renderGenerator(); },
    body: `<div class="color-grid"><div><div class="pic"><img id="cc-img" alt="preview"><canvas id="cc-live" class="off"></canvas></div>
        <div class="muted" style="margin-top:8px;font-size:11px">Follows the sliders while you drag. When you let go, it is drawn with the same FFmpeg filters as your video.</div>
        <label class="field" style="margin-top:8px">Preview map<select id="cc-map"><option value="">Loading...</option></select></label>
        <div class="row" style="margin-top:8px"><button class="btn sm" id="cc-pic">Use my screenshot...</button></div></div>
      <div><label class="field">Preset<select data-k="style.grade.preset">${Object.entries(S.meta.grade_presets).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
        <div class="row" style="margin:10px 0"><button class="btn sm" id="cc-reset">Reset all</button></div>
        <div class="sliders">${[['strength', 'Preset strength', 0, 100], ['brightness', 'Brightness', -100, 100], ['contrast', 'Contrast', -100, 100], ['saturation', 'Saturation', -100, 100], ['gamma', 'Gamma', -100, 100], ['temperature', 'Temperature', -100, 100], ['tint', 'Tint', -100, 100], ['sharpness', 'Sharpness', 0, 100], ['vignette', 'Vignette', 0, 100], ['grain', 'Film grain', 0, 100]]
          .map(([k, l, a, b]) => `<div class="s"><span>${l}</span><input type="range" data-k="style.grade.${k}" min="${a}" max="${b}"><output></output></div>`).join('')}</div></div></div>`,
    actions: [{ label: 'Confirm', primary: true }],
    onOpen: mm => { root = mm.el; try { view = gradeView($('#cc-live', root)); } catch { view = null; } wire(mm.body, () => schedule()); loadMaps(); },
  });
  async function loadMaps() {
    try { maps = (await api('/api/maps')).maps; } catch { maps = []; }
    // start on the open demo's picture the first time, so the preview shows the map you are about to record
    if (S.previewSrc === undefined || S.previewSrc === null) S.previewSrc = (S.demo && mapUrl(S.demo)) || (maps[0] && maps[0].url) || '';
    const sel = $('#cc-map', root), cur = S.previewSrc;
    const custom = cur && !cur.startsWith('/') && !maps.some(x => x.url === cur);
    sel.innerHTML = maps.map(x => `<option value="${esc(x.url)}">${esc(x.name.replace(/^(de|cs)_/, '').replace(/_/g, ' '))}${x.mine ? ' (yours)' : ''}</option>`).join('')
      + (custom ? `<option value="${esc(cur)}">My screenshot</option>` : '') + '<option value="">Sample scene (drawn)</option>';
    sel.value = [...sel.options].some(o => o.value === cur) ? cur : '';
    sel.onchange = () => { S.previewSrc = sel.value; schedule(); };
    schedule();
  }
  // While a slider moves, web/grade.js draws the picture here at once. A moment after the last change FFmpeg draws the real one.
  function schedule() {
    const no = ++turnNo, live = view && loaded === (S.previewSrc || '');
    if (live && view.draw(gradeNumbers(S.style.grade, S.meta), S.style.dof)) $('#cc-live', root).classList.remove('off');
    clearTimeout(settle);
    if (!live) { loadPlain(); (schedule.t ||= liveTrigger(refresh))(); return; }
    settle = setTimeout(() => refresh(no), 220);
  }
  async function refresh(no = turnNo) {
    try {
      const b = await api('/api/preview/grade', { style: S.style, source: S.previewSrc || null }), img = $('#cc-img', root);
      if (no !== turnNo && view && loaded !== null) return;                         // the slider moved on: keep the live picture
      setBlobSrc(img, b); await img.decode().catch(() => {});
      if (no !== turnNo) return;
      if (view && loaded === (S.previewSrc || '')) { view.show(img); $('#cc-live', root).classList.remove('off'); } else $('#cc-live', root).classList.add('off');
    } catch (e) { fail(e); }
  }
  async function loadPlain() {                                                       // the untouched picture the live preview works on
    const src = S.previewSrc || '';
    if (!view || loadPlain.busy === src) return;
    loadPlain.busy = src;
    try {
      const url = URL.createObjectURL(await api('/api/preview/grade', { style: { ...S.style, grade: clone(S.meta.defaults.grade), dof: { ...S.style.dof, on: false } }, source: src || null }));
      await view.load(url); URL.revokeObjectURL(url);
      loaded = src;
    } catch { /* the FFmpeg picture still comes */ } finally { loadPlain.busy = null; }
    if (loaded === src && src === (S.previewSrc || '')) schedule();
  }
  $('#cc-reset', m.el).onclick = () => { S.style.grade = clone(S.meta.defaults.grade); persist(); m.close(); colorDialog(); };
  $('#cc-pic', m.el).onclick = async () => { const p = await pickFile('file', 'Choose a screenshot', [['Images', '*.png *.jpg *.jpeg *.bmp']]); if (p) { S.previewSrc = p; loadMaps(); } };
}

// viewmodel presets: they only fill the four numbers below (the game gets the numbers, not the preset command)
const VM_PRESETS = { desktop: ['1 \u00b7 Desktop', 60, 1, 1, -1], couch: ['2 \u00b7 Couch', 68, 2, 2, -2], classic: ['3 \u00b7 Classic', 68, 2.5, 0, -1.5] };
const VM_DEFAULT = [68, 2.5, 0, -1.5];

function cameraDialog() {
  const cam = S.style.camera;
  if (!cam.vm_hand) cam.vm_hand = 'default';
  // the sliders only start at a sensible range: typing a number outside it is allowed and widens the slider (HLAE does not cap these)
  const vsl = (k, label, hint, a, b, step) => `<div class="vmrow"><div class="vmh"><code>${label}</code><span>${hint}</span></div><div class="slider"><input type="range" data-free data-k="style.camera.${k}" min="${a}" max="${b}" step="${step}"><output></output></div></div>`;
  modal({
    title: 'Camera and weapon', onClose: () => { persist(); S.tab === 'gen' && renderGenerator(); },
    body: `<div class="note info" style="margin-bottom:14px">These set CS2 console variables before the first clip. If a value has no effect, the game may clamp it.</div>
      <label class="check"><input type="checkbox" data-k="style.camera.bob_on"><b>Weapon bob</b></label>
      <div class="grid2" style="margin:6px 0 14px 25px">
        <label class="field">Strength (%)<div class="slider"><input type="range" data-k="style.camera.bob_strength" min="0" max="200"><output></output></div></label>
        <label class="field">Bob cycle<input type="number" data-k="style.camera.bob_cycle" step="0.02" min="0.2" max="3"></label>
        <label class="field">Lowering while running<input type="number" data-k="style.camera.bob_lower" step="1" min="0" max="40"></label>
        <label class="check" style="margin-top:20px"><input type="checkbox" data-k="style.camera.new_bob"> New bob animation</label></div>
      <label class="check"><input type="checkbox" data-k="style.camera.recoil"><b>Weapon recoil</b> <span class="muted">(visual kick of the weapon model)</span></label>
      <label class="check" style="margin-top:10px"><input type="checkbox" data-k="style.camera.classic_scope"><b>Classic AWP / scout scope</b> <span class="muted">(old plain scope, without the newer inaccuracy lines)</span></label>
      <div class="muted" style="font-size:11.5px;margin:2px 0 0 25px"><span class="mono">cl_sniper_show_inaccuracy 0</span> &mdash; the same as Settings &gt; Game &gt; Sniper Sights &gt; Show Scoped Sniper Rifle Inaccuracy &gt; No.</div>
      <label class="field" style="margin-top:12px;max-width:330px">First-person bullet tracers <span class="muted"><span class="mono">r_drawtracers_firstperson</span></span><select data-k="style.camera.tracers"><option value="default">Leave as is</option><option value="on">Show (true)</option><option value="off">Hide (false)</option></select></label>
      <label class="check" style="margin-top:14px"><input type="checkbox" data-k="style.camera.vm_on"><b>Custom viewmodel</b></label>
      <div class="vm" id="vm-box">
        <div class="vm-right">
          <div class="vmlabel">Presets</div><div class="vm-btns" id="vm-presets">${Object.entries(VM_PRESETS).map(([k, v]) => `<button class="btn sm" data-p="${k}">${v[0]}</button>`).join('')}<span class="muted" id="vm-custom">Custom</span></div>
          <div class="vmlabel">Hand <code>cl_prefer_lefthanded</code></div><div class="vm-btns" id="vm-hand"><button class="btn sm" data-h="default">Leave as is</button><button class="btn sm" data-h="right">Right</button><button class="btn sm" data-h="left">Left</button></div>
          ${vsl('vm_fov', 'viewmodel_fov', 'higher = gun smaller, more screen', 30, 140, 1)}
          ${vsl('vm_x', 'viewmodel_offset_x', '+ right / \u2212 left', -10, 10, 0.1)}
          ${vsl('vm_y', 'viewmodel_offset_y', '+ away / \u2212 closer', -10, 10, 0.1)}
          ${vsl('vm_z', 'viewmodel_offset_z', '+ up / \u2212 down', -10, 10, 0.1)}
          <button class="btn sm" id="vm-reset">Reset to CS2 default</button></div></div>`,
    actions: [{ label: 'Confirm', primary: true }],
    onOpen: mm => {
      const root = mm.body;
      const sync = () => { $$('#vm-hand [data-h]', root).forEach(b => b.classList.toggle('on', b.dataset.h === cam.vm_hand));
        const hit = Object.entries(VM_PRESETS).find(([, v]) => v[1] === +cam.vm_fov && v[2] === +cam.vm_x && v[3] === +cam.vm_y && v[4] === +cam.vm_z);
        $$('#vm-presets [data-p]', root).forEach(b => b.classList.toggle('on', !!hit && hit[0] === b.dataset.p)); $('#vm-custom', root).classList.toggle('on', !hit); $('#vm-box', root).classList.toggle('off', !cam.vm_on); };
      const fill = vals => { [cam.vm_fov, cam.vm_x, cam.vm_y, cam.vm_z] = vals; cam.vm_on = true; $('[data-k="style.camera.vm_on"]', root).checked = true; ['vm_fov', 'vm_x', 'vm_y', 'vm_z'].forEach(k => { const el = $(`[data-k="style.camera.${k}"]`, root); el.value = cam[k]; showVal(el, cam[k]); }); persist(); sync(); };
      wire(root, k => { if (k.startsWith('style.camera.vm_')) sync(); });
      $$('#vm-presets [data-p]', root).forEach(b => b.onclick = () => fill(VM_PRESETS[b.dataset.p].slice(1)));
      $$('#vm-hand [data-h]', root).forEach(b => b.onclick = () => { cam.vm_hand = b.dataset.h; if (b.dataset.h !== 'default') { cam.vm_on = true; $('[data-k="style.camera.vm_on"]', root).checked = true; } persist(); sync(); });
      $('#vm-reset', root).onclick = () => fill(VM_DEFAULT);
      sync();
    },
  });
}

const OVERLAY_PRESETS = {
  rigid: { label: 'Rigid (red)', v: { color: '#e5383b', key_color: '#0d0d12', key_opacity: 70, border_color: '#ffffff', border_pressed: '#ffffff', border_width: 2, radius: 8, text_color: '#ffffff', mouse_shape: 'capsule' } },
  sharp: { label: 'Sharp square', v: { color: '#e5383b', key_color: '#101010', key_opacity: 85, border_color: '#d0d0d0', border_pressed: '#ff6a6d', border_width: 3, radius: 0, text_color: '#ffffff', mouse_shape: 'block' } },
  soft: { label: 'Soft (pink)', v: { color: '#e8467c', key_color: '#0e0e14', key_opacity: 62, border_color: '#ffffff', border_pressed: '#ffffff', border_width: 2, radius: 17, text_color: '#ffffff', mouse_shape: 'gaming' } },
};

// where the overlay sits: 3x3 grid + a few extra spots (percent across the free room inside the video margin)
const IO_GRID = [[0, 0], [50, 0], [100, 0], [0, 50], [50, 50], [100, 50], [0, 100], [50, 100], [100, 100]];
const IO_SPOTS = [['Under crosshair', 50, 62], ['Above HUD, left', 0, 82], ['Above HUD, right', 100, 82]];
const IO_CORNERS = { 'top-left': [0, 0], 'top-right': [100, 0], 'bottom-left': [0, 100], 'bottom-right': [100, 100] };
const IO_MARGIN = 0.028;                      // same gap to the video edge as input_overlay.MARGIN

// "who is talking" list (talking.py): drawn over each clip from the voice data stored in the demo
function talkingDialog() {
  const slider = (k, label, min, max) => `<label class="field">${label}<div class="slider"><input type="range" data-k="style.talking.${k}" min="${min}" max="${max}"><output></output></div></label>`;
  modal({
    title: 'Who is talking', wide: true, onClose: () => { persist(); S.tab === 'gen' && renderGenerator(); },
    body: `<div class="io"><div class="io-left"><div class="io-zoomview map" style="min-height:200px"><img id="tk-img" alt="preview" style="max-height:260px"></div>
        <div class="muted" style="margin-top:10px;font-size:12px">Like in CS2, a small list shows who is talking right now. The names come from the voice data inside the demo, so it only works with demos that contain voice (some FACEIT demos; Valve matchmaking demos have none). It is drawn over the finished video, after the 4:3 stretch.</div></div>
      <div class="io-right"><label class="check"><input type="checkbox" data-k="style.talking.on"> Show who is talking</label>
        <label class="field" style="margin-top:12px">Position<select data-k="style.talking.position">${Object.entries(S.meta.talking_positions).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
        <div class="col" style="gap:8px;margin-top:10px">${slider('scale', 'Size (%)', 50, 250)}${slider('opacity', 'Opacity (%)', 20, 100)}${slider('rows', 'Most names at once', 1, 10)}</div>
        <label class="check" style="margin-top:12px"><input type="checkbox" data-k="style.talking.team_colors"> Colour the strip by side <span class="muted">(T orange, CT blue)</span></label>
        <label class="check"><input type="checkbox" data-k="style.talking.only_audible"> Only list players whose voice is played <span class="muted">(follows "Whose voices you hear")</span></label>
        <div class="muted" style="margin-top:10px;font-size:12px">Needs FFmpeg. Not tested in a real render yet.</div></div></div>`,
    actions: [{ label: 'Done', primary: true }],
    onOpen: m => {
      const prev = liveTrigger(async () => { try { setBlobSrc($('#tk-img', m.el), await api('/api/preview/talking', { talking: S.style.talking })); } catch { /* optional */ } });
      wire(m.body, () => prev());
      prev();
    },
  });
}
const IO_KEYSETS = [['Idle', []], ['W', ['W']], ['W + A', ['W', 'A']], ['W + D + click', ['W', 'D', 'M1']], ['Jump + crouch', ['SPACE', 'CTRL', 'W']], ['Scope + shift', ['M2', 'SHIFT', 'S']], ['All', ['W', 'A', 'S', 'D', 'SPACE', 'CTRL', 'SHIFT', 'M1', 'M2']]];
function inputsDialog() {
  const io = S.style.inputs;
  if (io.pos_x == null || io.pos_y == null) [io.pos_x, io.pos_y] = IO_CORNERS[io.corner] || IO_CORNERS['bottom-left'];
  const st = S.style, wv = +st.width || 1920, hv = +st.height || 1080;
  const finalAspect = st.stretch43 ? (wv / hv > 1.4 ? wv / hv : 16 / 9) : wv / hv;     // size of the finished video
  S.ioAspect = S.ioAspect || (finalAspect < 1.5 ? '4:3' : '16:9');
  let root, nat = { w: 0, h: 0 };
  const slider = (k, label, min, max) => `<label class="field">${label}<div class="slider"><input type="range" data-k="style.inputs.${k}" min="${min}" max="${max}"><output></output></div></label>`;
  const color = (k, label) => `<label class="field">${label}<input type="color" data-k="style.inputs.${k}"></label>`;
  modal({
    title: 'Input overlay', wide: true, onClose: () => { persist(); updateInputPreview(); },
    body: `<div class="io">
      <div class="io-left">
        <div class="io-bar">
          <div class="io-tabs" id="io-aspect"><button class="btn sm" data-a="16:9">16:9</button><button class="btn sm" data-a="4:3">4:3</button></div>
          <label class="check"><input type="checkbox" id="io-hud" checked> HUD guide</label>
        </div>
        <div class="io-frame" id="io-frame"><div class="io-hudg"><i class="radar"></i><i class="kills"></i><i class="hp"></i><i class="ammo"></i><i class="money"></i></div><i class="io-cross"></i>
          <i class="io-snap v" id="io-sv"></i><i class="io-snap h" id="io-sh"></i><img id="io-img" alt="overlay" draggable="false"></div>
        <div class="muted io-info" id="io-info"></div>
        <label class="check" style="margin-top:12px"><input type="checkbox" data-k="style.inputs.on"> Show the overlay in the video</label>
        <div class="io-zoom"><div class="seq-h" style="margin:0 0 6px"><b>Close-up</b><span class="muted">drawn at 4K and shown larger</span><span class="grow"></span>
          <div class="io-tabs" id="io-bg"><button class="btn sm" data-bg="dark">Dark</button><button class="btn sm" data-bg="light">Light</button><button class="btn sm" data-bg="map">Scene</button></div></div>
          <div class="io-zoomview dark" id="io-zoom"><img id="io-zimg" alt="close-up of the overlay"></div>
          <div class="row wrap" style="gap:6px;margin-top:8px" id="io-keys"><span class="muted">Keys pressed</span>${IO_KEYSETS.map(([n]) => `<button class="btn sm" data-keys="${n}">${n}</button>`).join('')}</div></div>
        <div class="muted" style="margin-top:10px;font-size:11px">Drag the overlay anywhere (it snaps to the edges and the middle, hold Alt to move freely). The key presses come from the demo itself, tick by tick. The overlay is added after the 4:3 stretch, so keys stay square either way. The HUD sketch is only a rough guide.</div>
      </div>
      <div class="io-right">
        <div class="section-title" style="margin-top:0">Position</div>
        <div class="io-pos"><div class="io-grid" id="io-grid">${IO_GRID.map(([x, y]) => `<button class="btn" data-pos="${x},${y}" title="${x}% across, ${y}% down"><i></i></button>`).join('')}</div>
          <div class="io-spots" id="io-spots">${IO_SPOTS.map(([n, x, y]) => `<button class="btn sm" data-pos="${x},${y}">${n}</button>`).join('')}</div></div>
        <div class="col" style="gap:8px;margin-top:10px">${slider('pos_x', 'Across (%)', 0, 100)}${slider('pos_y', 'Down (%)', 0, 100)}${slider('scale', 'Size (%)', 50, 220)}${slider('opacity', 'Overall opacity (%)', 20, 100)}</div>
        <div class="row wrap" style="gap:18px;margin-top:10px"><label class="check"><input type="checkbox" data-k="style.inputs.show_mouse"> Mouse buttons</label><label class="check"><input type="checkbox" data-k="style.inputs.show_extra"> Shift / crouch / jump row</label></div>
        <div class="section-title" style="margin-top:18px">Look</div>
        <div class="row wrap" id="io-presets">${Object.entries(OVERLAY_PRESETS).map(([id, p]) => `<button class="btn sm" data-preset="${id}">${p.label}</button>`).join('')}</div>
        <div class="grid2" style="margin-top:12px">
          ${color('color', 'Pressed key fill')}${color('key_color', 'Idle key fill')}
          ${color('border_color', 'Border')}${color('border_pressed', 'Border (pressed)')}
          ${color('text_color', 'Letter colour')}
          <label class="field">Mouse shape<select data-k="style.inputs.mouse_shape"><option value="capsule">Capsule</option><option value="block">Block</option><option value="gaming">Gaming mouse</option><option value="slim">Slim (long, straight)</option></select></label></div>
        <div class="col" style="gap:8px;margin-top:10px">${slider('border_width', 'Border thickness (px, 0 = none)', 0, 8)}${slider('radius', 'Corner rounding (%)', 0, 50)}${slider('key_opacity', 'Idle key fill (%)', 0, 100)}${slider('label_size', 'Letter size (%)', 60, 150)}</div>
      </div></div>`,
    actions: [{ label: 'Confirm', primary: true }],
    onOpen: mm => {
      root = mm.el;
      const body = mm.body, frame = $('#io-frame', body), img = $('#io-img', body);
      const refresh = liveTrigger(() => prev());
      const setPos = (x, y, save = true) => {
        io.pos_x = Math.round(Math.min(100, Math.max(0, x)) * 10) / 10; io.pos_y = Math.round(Math.min(100, Math.max(0, y)) * 10) / 10;
        for (const k of ['pos_x', 'pos_y']) { const el = $(`[data-k="style.inputs.${k}"]`, body); el.value = io[k]; showVal(el, io[k]); }
        place(); if (save) persist();
      };
      // the overlay image is drawn for a 1080-high video: everything below is in those units, shown as percentages of the frame
      function place() {
        const ar = S.ioAspect === '4:3' ? 4 / 3 : 16 / 9, W = 1080 * ar, H = 1080, m = IO_MARGIN * H;
        frame.style.setProperty('--ar', ar);
        $$('#io-aspect [data-a]', body).forEach(b => b.classList.toggle('on', b.dataset.a === S.ioAspect));
        $$('[data-pos]', body).forEach(b => { const [x, y] = b.dataset.pos.split(',').map(Number); b.classList.toggle('on', x === +io.pos_x && y === +io.pos_y); });
        if (!nat.w) return;
        const x = m + io.pos_x / 100 * Math.max(0, W - nat.w - 2 * m), y = m + io.pos_y / 100 * Math.max(0, H - nat.h - 2 * m);
        img.style.cssText = `left:${x / W * 100}%;top:${y / H * 100}%;width:${nat.w / W * 100}%`;
        $('#io-info', body).textContent = `Overlay is ${Math.round(nat.w / W * 100)}% of the width and ${Math.round(nat.h / H * 100)}% of the height of a ${S.ioAspect} picture (${Math.round(nat.w)} \u00d7 ${Math.round(nat.h)} px at 1080 high).`;
      }
      img.onload = () => { nat = { w: img.naturalWidth, h: img.naturalHeight }; place(); };
      wire(body, k => { if (k === 'style.inputs.pos_x' || k === 'style.inputs.pos_y') place(); else refresh(); });
      $$('#io-aspect [data-a]', body).forEach(b => b.onclick = () => { S.ioAspect = b.dataset.a; place(); });
      $('#io-hud', body).onchange = e => frame.classList.toggle('nohud', !e.target.checked);
      $$('[data-pos]', body).forEach(b => b.onclick = () => setPos(...b.dataset.pos.split(',').map(Number)));
      $$('#io-presets [data-preset]', body).forEach(btn => btn.onclick = () => {
        Object.assign(io, OVERLAY_PRESETS[btn.dataset.preset].v);
        $$('[data-k^="style.inputs."]', body).forEach(el => {     // show the new values in the controls
          const v = get(S, el.dataset.k);
          if (el.type === 'checkbox') el.checked = !!v; else if (el.type !== 'radio') el.value = v ?? '';
          showVal(el, v);
        });
        persist(); refresh(); toast && toast(`Look: ${OVERLAY_PRESETS[btn.dataset.preset].label}`);
      });
      // drag the overlay itself
      let drag = null;
      img.onpointerdown = e => { const r = img.getBoundingClientRect(); drag = { gx: e.clientX - r.left, gy: e.clientY - r.top }; img.setPointerCapture(e.pointerId); img.classList.add('drag'); e.preventDefault(); };
      img.onpointermove = e => {
        if (!drag) return;
        const fr = frame.getBoundingClientRect(), sc = fr.height / 1080, W = 1080 * fr.width / fr.height, m = IO_MARGIN * 1080;
        const room = (a, n) => Math.max(1, a - n - 2 * m);
        let px = ((e.clientX - drag.gx - fr.left) / sc - m) / room(W, nat.w) * 100, py = ((e.clientY - drag.gy - fr.top) / sc - m) / room(1080, nat.h) * 100;
        px = Math.min(100, Math.max(0, px)); py = Math.min(100, Math.max(0, py));
        let sx = false, sy = false;
        if (!e.altKey) for (const g of [0, 50, 100]) { if (Math.abs(px - g) < 2.5) { px = g; sx = true; } if (Math.abs(py - g) < 2.5) { py = g; sy = true; } }
        const sv = $('#io-sv', body), sh = $('#io-sh', body);
        sv.style.display = sx ? 'block' : 'none'; sv.style.left = (m + px / 100 * room(W, nat.w) + nat.w / 2) / W * 100 + '%';
        sh.style.display = sy ? 'block' : 'none'; sh.style.top = (m + py / 100 * room(1080, nat.h) + nat.h / 2) / 1080 * 100 + '%';
        setPos(px, py, false);
      };
      const end = () => { if (!drag) return; drag = null; img.classList.remove('drag'); $('#io-sv', body).style.display = $('#io-sh', body).style.display = 'none'; persist(); };
      img.onpointerup = end; img.onpointercancel = end;
      $$('#io-bg [data-bg]', body).forEach(b => b.onclick = () => { S.ioBg = b.dataset.bg; showBg(); });
      const showBg = () => { const z = $('#io-zoom', body); z.className = 'io-zoomview ' + (S.ioBg || 'dark'); $$('#io-bg [data-bg]', body).forEach(b => b.classList.toggle('on', b.dataset.bg === (S.ioBg || 'dark'))); };
      $$('#io-keys [data-keys]', body).forEach(b => b.onclick = () => { S.ioKeys = b.dataset.keys; showKeys(); refresh(); });
      const showKeys = () => $$('#io-keys [data-keys]', body).forEach(b => b.classList.toggle('on', b.dataset.keys === (S.ioKeys || 'W + A')));
      showBg(); showKeys();
      place(); prev();
    },
  });
  async function prev() {
    const keys = (IO_KEYSETS.find(k => k[0] === (S.ioKeys || 'W + A')) || IO_KEYSETS[2])[1];
    try {
      setBlobSrc($('#io-img', root), await api('/api/preview/inputs', { inputs: S.style.inputs, pressed: keys }));
      setBlobSrc($('#io-zimg', root), await api('/api/preview/inputs', { inputs: S.style.inputs, pressed: keys, height: 2160 }));
    } catch { /* optional */ }
  }
}

const skyName = sk => {
  if (!sk || !sk.on) return 'Default';
  const p = (S.meta.sky_presets || []).find(x => x.material === sk.material);
  const bits = [sk.material ? (p ? p.name : 'Custom sky') : null, sk.clouds && sk.clouds !== 'default' ? 'clouds ' + sk.clouds : null].filter(Boolean);
  return bits.length ? bits.join(', ') : 'Default';
};
function elementsSummary(st) {
  const e = st.elements, n = [st.sky.on || st.sky.tint, e.killfeed.on || e.killfeed.look_on, e.smoke.on, e.trails.on, e.teamid.on, e.flash.on, st.xray.color_on].filter(Boolean).length;
  return n ? `${n} changed` : 'Default';
}

// the colours / effects of things inside the game, like the reference picture: tick a row, then pick its colours
function elementsDialog() {
  const cp = (k, label) => `<label class="cp"><span>${label}</span><input type="color" data-k="${k}"></label>`;
  const tc = base => cp(base + '.t', 'T') + cp(base + '.ct', 'CT');
  const row = (on, title, pickers, hint = '') => `<div class="crow" data-en="${on}"><label class="check"><input type="checkbox" data-k="${on}"> ${title}</label><div class="cps">${pickers}</div>${hint ? `<small class="muted">${hint}</small>` : ''}</div>`;
  const E = 'style.elements.';
  const sk = S.style.sky; if (!sk.color) sk.color = '#7aa7ff'; if (!sk.cloud_color) sk.cloud_color = '#ffffff';
  modal({
    title: 'In-game elements', wide: true, onClose: () => { persist(); S.tab === 'gen' && renderGenerator(); },
    body: `<div class="note info" style="margin-bottom:14px">These change how things look <b>inside the recording</b> (HLAE and CS2 console commands). Nothing here touches CS2 itself or other players. Tick a row to switch it on.</div>
      <div class="section-title">In-game colors</div>
      <div class="cgrid"><div class="crows">
        ${row('style.sky.tint', 'Change sky color', cp('style.sky.color', 'Sky') + cp('style.sky.cloud_color', 'Clouds'))}
        ${row(E + 'killfeed.on', 'Override killfeed colors', `<span class="by-team">${tc(E + 'killfeed')}</span><span class="by-rel">${cp(E + 'killfeed.mine', 'Watched')}${cp(E + 'killfeed.enemy', 'Enemy')}</span>`,
          `<label class="field kf-mode">Colour by<select data-k="${E}killfeed.mode"><option value="team">Team (T and CT)</option><option value="highlight">Watched player's kills only (colored box)</option><option value="solo">Watched player's kills only (hide the others)</option><option value="relative">Watched player's team vs the enemy team</option></select></label><span class="kf-hint"></span>`)}
        ${row(E + 'smoke.on', 'Change smoke color', tc(E + 'smoke'), 'Applies to smokes thrown after the clip starts.')}
        ${row(E + 'trails.on', 'Change grenade trail color', tc(E + 'trails'))}
        ${row(E + 'teamid.on', 'Change team marker color', tc(E + 'teamid'), 'The coloured mark above players.')}
        ${row('style.xray.color_on', 'Change X-Ray color', tc('style.xray'), 'For X-Ray below and for X-ray effects.')}
      </div><div class="cside">
        <div class="cbox"><span class="lb">Custom sky</span><button class="btn" id="el-sky"></button></div>
        <div class="cbox"><span class="lb">Killfeed appearance</span><button class="btn" id="el-kf"></button></div>
      </div></div>
      <div class="section-title" style="margin-top:18px">X-Ray</div>
      <div class="grid2"><label class="field">Mode<select data-k="style.xray.mode"><option value="off">Off, or only at the kills you choose</option><option value="outline">Outline through walls, whole video</option></select></label>
        <div class="col" style="gap:2px;margin-top:22px"><label class="check"><input type="checkbox" data-k="style.xray.hide_smoke"> Do not outline smoke grenades</label></div></div>
      <div class="muted" style="font-size:11.5px;margin:8px 0">For X-ray at one kill only: sequence editor, <b>+ Effect</b> next to the kill.</div>${xrayOptions()}
      <div class="muted" style="font-size:11.5px;margin-top:6px">CS2 has one X-ray style: the spectator outline (<span class="mono">spec_show_xray</span>). HLAE can recolour it, but neither of them has a solid-fill or skeleton mode, so those are not offered here rather than faking them.</div>
      <div class="section-title" style="margin-top:18px">Effects</div>
      <div class="grid2"><div><label class="check"><input type="checkbox" data-k="${E}flash.on"> Reduce flashbang effect</label>
          <label class="field" style="margin-top:6px">Removed (%)<div class="slider"><input type="range" data-k="${E}flash.strength" min="0" max="100"><output></output></div></label></div>
        <label class="field">Grenade trail width (0 = game default)<input type="number" data-k="${E}trails.width" min="0" step="0.5"></label></div>
      <div class="section-title" style="margin-top:18px">Sound</div>
      <label class="check"><input type="checkbox" data-k="style.voices"> Player voices</label>
      <label class="field" style="margin:8px 0 0 25px;max-width:360px">Whose voices<select data-k="style.voices_mode"><option value="all">Everyone</option><option value="team">My team (the player the clip follows)</option><option value="enemy">The enemy team</option><option value="player">Only the player the clip follows</option></select></label>
      <div class="muted" style="font-size:11.5px;margin-top:6px">Plays voice chat if the demo contains it. CS2 only does this when <span class="mono">tv_listen_voice_indices</span> is set before the demo loads, which this option does. Valve matchmaking demos have no voice. FACEIT demos can have it (reports online are mixed, so it depends on the demo), and some recordings only hold one team. It needs <b>Record audio</b> to be on. "My team" and "Enemy" follow each clip's player, so they stay right after the half-time side swap. One CS2 session can only have one setting: with the live HUD every player gets their own session; otherwise, if a video follows players from both teams, everyone is played and the app tells you.</div>`,
    actions: [{ label: 'Confirm', primary: true }],
    onOpen: mm => {
      const sync = () => { $$('.crow', mm.body).forEach(r => r.classList.toggle('on', !!get(S, r.dataset.en))); const kf = $('.crow[data-en$="killfeed.on"]', mm.body), mode = S.style.elements.killfeed.mode; kf.dataset.mode = mode; $('.kf-hint', kf).textContent = KF_HINTS[mode] || ''; };
      const labels = () => { $('#el-sky', mm.body).textContent = skyName(S.style.sky); $('#el-kf', mm.body).textContent = S.style.elements.killfeed.look_on ? 'Customized' : 'Default'; };
      wire(mm.body, k => { if (/\.(on|tint|color_on|mode)$/.test(k)) sync(); });
      sync(); labels(); wireXray(mm.body);
      $('#el-sky', mm.body).onclick = () => skyDialog(labels);
      $('#el-kf', mm.body).onclick = () => killfeedDialog(labels);
    },
  });
}

const PARTICLES = [['none', 'Not selected'], ['snow', 'Snow'], ['blizzard', 'Blizzard'], ['rain', 'Rain'], ['embers', 'Embers'], ['dust', 'Dust motes']];
function environmentName(w) {
  if (!w) return 'Off';
  const bits = [w.particles && w.particles !== 'none' ? PARTICLES.find(p => p[0] === w.particles)?.[1] : null, w.lightning?.on ? 'lightning' : null, w.fog?.on ? 'fog' : null].filter(Boolean);
  return bits.length ? bits.join(', ') : 'Off';
}
// snow / rain / fog / lightning drawn over the video by this app (weather.py), shown live on a map picture
function environmentDialog() {
  let req = 0, timer, root, maps = [];
  const sl = (k, label, a, b) => `<div class="s"><span>${label}</span><input type="range" data-k="style.weather.${k}" min="${a}" max="${b}"><output></output></div>`;
  const m = modal({
    title: 'Environment', wide: true, onClose: () => { persist(); S.tab === 'gen' && renderGenerator(); },
    body: `<div class="color-grid"><div><div class="pic"><img id="en-img" alt="preview"></div>
        <label class="field" style="margin-top:8px">Preview map<select id="en-map"></select></label>
        <label class="field" style="margin-top:8px">Moment (s)<div class="slider"><input type="range" id="en-t" min="0" max="40" value="4"><output></output></div></label>
        <div class="note info" style="margin-top:10px;font-size:11.5px">This effect is drawn over the finished video by cs-clipper Studio. It is <b>not</b> inside CS2, so it also covers the HUD and does not hide behind walls. CS2 and HLAE have no documented way to add weather to a demo, and the DemoTools2 DLL has none either.</div></div>
      <div><label class="field">Particles<select data-k="style.weather.particles">${PARTICLES.map(([k, l]) => `<option value="${k}">${l}</option>`).join('')}</select></label>
        <div class="sliders" id="en-particles" style="margin-top:8px">${sl('amount', 'Amount', 0, 100)}${sl('speed', 'Speed', 5, 100)}${sl('size', 'Size', 0, 100)}${sl('wind', 'Wind (\u2190 \u2192)', -100, 100)}${sl('opacity', 'Opacity', 5, 100)}
          <div class="s"><span>Colour</span><div class="row"><input type="color" id="en-col"><button class="btn sm ghost" id="en-col-off">Natural</button></div><output></output></div></div>
        <div class="section-title" style="margin-top:16px">Lightning</div>
        <label class="check"><input type="checkbox" data-k="style.weather.lightning.on"> Lightning flashes</label>
        <div class="sliders">${sl('lightning.intensity', 'Intensity', 0, 100)}${sl('lightning.interval', 'Strike every (s)', 2, 60)}</div>
        <div class="section-title" style="margin-top:16px">Fog</div>
        <label class="check"><input type="checkbox" data-k="style.weather.fog.on"> Fog</label>
        <div class="sliders">${sl('fog.density', 'Density', 0, 100)}<div class="s"><span>Colour</span><input type="color" data-k="style.weather.fog.color"><output></output></div></div>
        <div class="row" style="margin-top:12px"><button class="btn sm" id="en-reset">Reset all</button></div></div></div>`,
    actions: [{ label: 'Confirm', primary: true }],
    onOpen: mm => {
      root = mm.el;
      const w = S.style.weather;
      wire(mm.body, () => { sync(); schedule(); });
      const col = $('#en-col', root); col.value = w.color || '#ffffff'; col.style.opacity = w.color ? 1 : .4;
      col.oninput = () => { w.color = col.value; col.style.opacity = 1; persist(); schedule(); };
      $('#en-col-off', root).onclick = () => { w.color = ''; col.style.opacity = .4; persist(); schedule(); };
      const t = $('#en-t', root); sliderNum(t); t.oninput = () => { t._num.value = t.value; schedule(); };
      $('#en-reset', root).onclick = () => { S.style.weather = clone(S.meta.defaults.weather); persist(); m.close(); environmentDialog(); };
      const sync = () => $('#en-particles', root).style.opacity = w.particles === 'none' ? .4 : 1;
      sync(); loadMaps();
    },
  });
  async function loadMaps() {
    try { maps = (await api('/api/maps')).maps; } catch { maps = []; }
    if (S.previewSrc === undefined || S.previewSrc === null) S.previewSrc = (S.demo && mapUrl(S.demo)) || (maps[0] && maps[0].url) || '';
    const sel = $('#en-map', root), cur = S.previewSrc;
    sel.innerHTML = maps.map(x => `<option value="${esc(x.url)}">${esc(x.name.replace(/^(de|cs)_/, '').replace(/_/g, ' '))}${x.mine ? ' (yours)' : ''}</option>`).join('') + '<option value="">Sample scene (drawn)</option>';
    sel.value = [...sel.options].some(o => o.value === cur) ? cur : '';
    sel.onchange = () => { S.previewSrc = sel.value; schedule(); };
    schedule();
  }
  function schedule() { (schedule.t ||= liveTrigger(refresh))(); }
  async function refresh() {
    try { const b = await api('/api/preview/weather', { weather: S.style.weather, source: S.previewSrc || null, t: +$('#en-t', root).value }); setBlobSrc($('#en-img', root), b); } catch (e) { fail(e); }
  }
}

const KF_HINTS = {
  team: 'Every kill: T names in one color, CT names in the other.',
  highlight: 'Every kill stays visible with normal name colors. Only kills by the player the clip follows get a box in the Watched color. (This replaces the border and local background under Killfeed appearance.)',
  solo: 'Only kills by the player the clip follows are shown: his name in the Watched color, the victim in the Enemy color. All other kills are hidden, also his own deaths.',
  relative: 'Every kill: his whole team in the Watched color, the enemy team in the Enemy color. HLAE has one name color per side, so his teammates share it.',
};
function killfeedDialog(after) {
  const E = 'style.elements.killfeed.';
  modal({
    title: 'Killfeed appearance', onClose: () => { persist(); after && after(); },
    body: `<div class="note info" style="margin-bottom:14px">Uses HLAE's <span class="mono">mirv_deathmsg colors</span>. The "local" entry is the kill feed line of the player you are watching.</div>
      <label class="check"><input type="checkbox" data-k="${E}look_on"><b>Customize the killfeed</b></label>
      <div class="grid2" style="margin:12px 0 0 25px">
        <label class="field">Border of the local entry<input type="color" data-k="${E}border"></label><span></span>
        <label class="field">Background<input type="color" data-k="${E}background"></label>
        <label class="field">Background opacity (%)<div class="slider"><input type="range" data-k="${E}background_alpha" min="0" max="100"><output></output></div></label>
        <label class="field">Background of the local entry<input type="color" data-k="${E}local_background"></label>
        <label class="field">Local opacity (%)<div class="slider"><input type="range" data-k="${E}local_alpha" min="0" max="100"><output></output></div></label></div>`,
    actions: [{ label: 'Confirm', primary: true }], onOpen: mm => wire(mm.body),
  });
}

function skyDialog(after) {
  const presets = S.meta.sky_presets || [];
  const isPreset = v => presets.some(p => p.material === v);
  modal({
    title: 'Custom sky', onClose: () => { persist(); after ? after() : (S.tab === 'gen' && renderGenerator()); },
    body: `<div class="note info" style="margin-bottom:14px">Uses HLAE's <span class="mono">mirv_sky</span> command, which changes the sky of the map while the demo plays. It is applied when the demo has loaded, so it only affects recordings, not CS2 itself.</div>
      <label class="check"><input type="checkbox" data-k="style.sky.on"><b>Use a custom sky</b></label>
      <div style="margin:10px 0 0 25px">
        <label class="field">Sky
          <select id="sky-preset"><option value="">Map default</option>${presets.map(p => `<option value="${esc(p.material)}">${esc(p.name)}${p.verified ? '' : ' (path unverified)'}</option>`).join('')}<option value="__custom">Custom path...</option></select></label>
        <label class="field" id="sky-custom-row" style="display:none">Material path<input type="text" data-k="style.sky.material" placeholder="materials/skybox/cs_italy_s2_skybox_2.vmat_c"></label>
        <label class="field" style="margin-top:10px">Clouds<select data-k="style.sky.clouds"><option value="default">Map default</option><option value="on">On</option><option value="off">Off</option></select></label></div>
      <div class="muted" style="margin-top:10px;font-size:12px">Sky and cloud colours are in <b>In-game elements</b> (row "Change sky color").</div>
      <div class="muted" style="margin-top:14px;font-size:12px">Skies are looked up by file path inside CS2. Only the Italy path is confirmed in HLAE's documentation; the other presets follow the same folder pattern and may not match. If a preset does nothing, check the job's <b>Export diagnostics</b> (<span class="mono">console.log</span> shows what <span class="mono">mirv_sky</span> printed) and use a custom path. To browse the real names, open <span class="mono">pak01_dir.vpk</span> (in CS2's <span class="mono">game/csgo</span> folder) with Source2Viewer and look in <span class="mono">materials/skybox</span>. Your own HDRI sky: compile it as a material in the Workshop Tools and copy it to <span class="mono">HLAE\\resources\\AfxHookSource2\\cs2\\materials</span>.</div>`,
    actions: [{ label: 'Confirm', primary: true }],
    onOpen: mm => {
      wire(mm.body);
      const sel = $('#sky-preset', mm.body), row = $('#sky-custom-row', mm.body), sk = S.style.sky;
      const sync = () => { sel.value = !sk.material ? '' : isPreset(sk.material) ? sk.material : '__custom'; row.style.display = sel.value === '__custom' ? '' : 'none'; };
      sync();
      sel.onchange = () => { if (sel.value === '__custom') { row.style.display = ''; return; } sk.material = sel.value; if (sel.value) sk.on = true; $('[data-k="style.sky.on"]', mm.body).checked = sk.on; row.style.display = 'none'; };
    },
  });
}

// ============================================================ queue
async function refreshQueue() {
  try { const q = await api('/api/queue'); S.jobs = q.jobs; S.running = q.running; if (S.cfg && q.cine_sync != null && !Object.keys(cfgDirty).length) S.cfg.cine_sync = q.cine_sync; renderRail(); renderStatus(); } catch { /* server busy */ }
}
let queueTimer;
async function pollQueue() {
  clearTimeout(queueTimer);
  await refreshQueue();
  const sig = JSON.stringify(S.jobs) + S.screen;
  if (S.screen === 'queue' && sig !== S.queueSig) { S.queueSig = sig; renderQueue(); }
  else if (S.screen !== 'queue') S.queueSig = null;
  const active = S.jobs.some(j => ['running', 'validating', 'waiting'].includes(j.status));
  queueTimer = setTimeout(pollQueue, S.screen === 'queue' ? (active ? 1200 : 3000) : (active ? 3000 : 8000));
}
async function loadJobLog(j) {
  if (!S.open[j.id]) return;
  try { const full = await api(`/api/queue/${j.id}?log_from=0`); j.log = full.log; } catch { /* ignore */ }
}
async function renderQueue() {
  const m = $('#main');
  const running = S.jobs.some(j => ['running', 'validating'].includes(j.status));
  const keepScroll = m.scrollTop;
  for (const j of S.jobs) await loadJobLog(j);
  const jobCard = j => {
    const i = j.info, fr = j.fragments;
    const open = S.open[j.id];
    const canStart = ['ready', 'error', 'stopped', 'done'].includes(j.status);
    return `<div class="job" data-job="${j.id}"><div class="top">
      <div class="thumb thumb-btn" data-act="mappic" title="Change map picture" style="background-image:linear-gradient(transparent 30%,rgba(0,0,0,.8)),url('${j.demo.card_url}')"><small>MAP</small>${esc(j.demo.map || '')}</div>
      <div class="grow"><div class="row"><h4 class="grow">${esc(j.name)}</h4><span class="safe-tag" title="CS2 starts with -insecure, so VAC is off for the recording">${I('shield')} -insecure${j.safety?.insecure === 'verified' ? ' verified' : ''}</span><span class="pill"><span class="status-dot ${j.status}"></span>${j.status}</span></div>
        <div class="muted">${esc(j.step)}</div><div class="bar ${['running', 'validating'].includes(j.status) ? 'run' : ''}"><i style="width:${Math.max(2, j.progress * 100)}%"></i></div>
        <div class="row wrap">${canStart ? `<button class="btn primary sm" data-act="start">${I('play', 'sm')} ${j.status === 'done' ? 'Run again' : 'Start job'}</button>` : ''}
          ${['running', 'validating', 'waiting'].includes(j.status) ? `<button class="btn sm" data-act="stop">${I('stop', 'sm')} Stop</button>` : ''}
          <button class="btn sm danger" data-act="remove" ${['running', 'validating'].includes(j.status) ? 'disabled' : ''}>${I('trash', 'sm')} Remove</button></div>
        ${j.warnings?.length ? `<div class="note" style="margin-top:8px">${j.warnings.map(esc).join('<br>')}</div>` : ''}</div></div>
      <div class="stats"><div><small>Job ID</small><span class="mono">${j.id}</span></div><div><small>Duration</small>${Math.round(i.seconds)}s \u00b7 ${i.clips} clip${i.clips > 1 ? 's' : ''}</div>
        <div><small>Estimated disk space</small>\u2248 ${bytes(i.est_bytes)}</div><div><small>Resolution \u00b7 framerate</small>${i.resolution} \u00b7 ${esc(i.fps_text)}</div></div>
      <div class="paths"><div class="pathrow"><span class="lbl">Demo</span><span class="p" title="${esc(j.demo.path)}">${esc(j.demo.path)}</span><button class="btn sm" data-act="reveal-demo">Reveal</button></div>
        <div class="pathrow"><span class="lbl">Output</span><span class="p" title="${esc(j.out_dir || 'created when the job starts')}">${esc(j.out_dir || 'created when the job starts')}</span><button class="btn sm" data-act="reveal-out" ${j.out_dir ? '' : 'disabled'}>Reveal</button></div></div>
      <div class="frags"><div class="hd"><span class="grow">Fragments: ${fr.length}</span><button class="btn sm ghost" data-act="toggle">${open ? 'Collapse' : 'Expand'}</button></div>
        ${open ? `<table class="seq"><thead><tr><th>#</th><th>Start tick</th><th>End tick</th><th>Duration</th><th>POV / first camera on</th><th>Status</th></tr></thead><tbody>${fr.map(f => `<tr><td>${f.n}</td><td>${f.start}</td><td>${f.end}</td><td>${f.seconds}s</td><td>${esc(f.player) + (f.label ? ' \u00b7 ' + esc(f.label) : '')}</td><td class="st ${f.status}">${f.status}</td>
          </tr>`).join('')}</tbody></table>
          <div class="logbox" style="margin-top:10px" id="log-${j.id}">${esc((j.log || []).join('\n')) || 'No log yet.'}</div>` : ''}</div>
      <div class="foot"><button class="btn sm" data-act="reveal-out" ${j.out_dir ? '' : 'disabled'}>${I('folder', 'sm')} Open job folder</button><button class="btn sm" data-act="script">${I('file', 'sm')} Preview CS2 script</button>
        <a class="btn sm" href="/api/queue/${j.id}/diagnostics.zip">${I('download', 'sm')} Export diagnostics</a>
        <button class="btn sm" data-act="finalize" ${j.out_dir && !['running', 'validating'].includes(j.status) ? '' : 'disabled'}>${I('refresh', 'sm')} Encode again</button></div></div>`;
  };
  m.innerHTML = `<h1 class="page-title">Render queue</h1><div class="toolbar"><button class="btn primary" id="q-start" ${S.jobs.some(j => j.status === 'ready' || j.status === 'waiting') && !running ? '' : 'disabled'}>${I('play')} Start queue</button>
    <button class="btn" id="q-stop" ${running || S.running ? '' : 'disabled'}>${I('stop')} Stop</button><span class="muted">CS2 starts with -insecure while recording: do not queue for matchmaking or FACEIT until it has closed.</span></div>
    <div id="jobs">${S.jobs.map(jobCard).join('') || '<div class="card empty-small" style="padding:50px">Nothing queued. Build a sequence in the Studio and press <b>Add to queue</b>.</div>'}</div>`;
  m.scrollTop = keepScroll;
  $$('.logbox', m).forEach(l => { l.scrollTop = l.scrollHeight; });
  $('#q-start').onclick = async () => { if (!(await confirmSafety())) return; await api('/api/queue/start', {}); pollQueue(); };
  $('#q-stop').onclick = async () => { await api('/api/queue/stop', {}); toast('Stopping after the current step...'); };
  $$('.job', m).forEach(card => {
    const id = card.dataset.job;
    $$('[data-act]', card).forEach(b => b.onclick = async () => {
      try {
        const a = b.dataset.act;
        if (a === 'start') { if (!(await confirmSafety())) return; await api('/api/queue/start', { id }); pollQueue(); }
        else if (a === 'mappic') mapPicker(S.jobs.find(x => x.id === id).demo.card_url, async url => { await api(`/api/queue/${id}/mappic`, { url }); await refreshQueue(); renderQueue(); });
        else if (a === 'stop') await api('/api/queue/stop', {});
        else if (a === 'remove') { await api(`/api/queue/${id}/remove`, {}); await refreshQueue(); renderQueue(); }
        else if (a === 'toggle') { S.open[id] = !S.open[id]; renderQueue(); }
        else if (a === 'reveal-demo') await api(`/api/queue/${id}/reveal`, { what: 'demo' });
        else if (a === 'reveal-out') await api(`/api/queue/${id}/reveal`, { what: 'out' });
        else if (a === 'finalize') { await api(`/api/queue/${id}/finalize`, {}); toast('Encoding...'); pollQueue(); }
        else if (a === 'script') { toast('Building the script, this takes a few seconds...'); const r = await api(`/api/queue/${id}/script`, {}); scriptDialog(r); }
      } catch (e) { fail(e); }
    });
  });
}
function scriptDialog(r) {
  modal({
    title: 'CS2 script for this job', wide: true,
    body: `${r.warnings.length ? `<div class="note" style="margin-bottom:10px">${r.warnings.map(esc).join('<br>')}</div>` : ''}<div class="logbox" style="max-height:52vh">${esc(r.cfg)}</div>
      <div class="muted" style="margin-top:10px;font-size:12px">For HLAE's Custom Loader: HookDLL <span class="mono">${esc(r.launch.hook)}</span><br>Program <span class="mono">${esc(r.launch.program)}</span><br>Command line <span class="mono">${esc(r.launch.cmdline)}</span></div>`,
    actions: [{ label: 'Close', primary: true }],
  });
}

// ============================================================ settings
function pathField(label, key, kind, types, hint) {
  const ok = { hlae_path: S.check.hlae, cs2_path: S.check.cs2, ffmpeg_path: S.check.ffmpeg }[key];
  return `<label class="field">${label}<div class="pathfield"><input type="text" data-k="cfg.${key}">${ok === undefined ? '' : `<span data-ok="${key}" class="${ok ? 'ok' : 'no'}">${ok ? I('check') : I('x')}</span>`}<button class="btn" data-browse="${key}" data-kind="${kind}" data-types='${JSON.stringify(types || [])}'>Browse</button></div>${hint ? `<span class="hint">${hint}</span>` : ''}</label>`;
}
function refreshChecks() {
  $$('[data-ok]').forEach(el => { const ok = { hlae_path: S.check.hlae, cs2_path: S.check.cs2, ffmpeg_path: S.check.ffmpeg }[el.dataset.ok]; el.className = ok ? 'ok' : 'no'; el.innerHTML = ok ? I('check') : I('x'); });
  const v = $('#hlae-ver'); if (v) v.innerHTML = hlaeNote();
}
const hlaeNote = () => (S.check.hlae_version ? `HLAE ${S.check.hlae_version} found. ${S.check.hlae_old ? '<span class="pill bad">too old for the live HUD: update to 2.194.0+</span>' : '<span class="pill ok">supports mirv_pov</span>'}` : (S.check.hlae ? 'HLAE found.' : 'HLAE.exe not found at that path.'));
const SET_TABS = { general: 'General', look: 'Appearance and layout', advanced: 'Advanced' };
function renderSettings() {
  const m = $('#main');
  m.innerHTML = `<h1 class="page-title">Settings</h1><div class="tabs">${Object.entries(SET_TABS).map(([k, t]) => `<button data-st="${k}" class="${S.setTab === k ? 'on' : ''}">${t}</button>`).join('')}</div><div class="settings" data-show="${S.setTab}">
    <div class="card col" data-sec="general"><h3>Programs</h3>
      ${pathField('HLAE.exe (or its folder)', 'hlae_path', 'file', [['HLAE', 'HLAE.exe']])}<div class="muted" id="hlae-ver" style="margin-top:-4px">${hlaeNote()}</div>
      ${pathField('Counter-Strike 2 folder', 'cs2_path', 'folder', [], 'The folder that contains <span class="mono">game</span>, e.g. ...\\steamapps\\common\\Counter-Strike Global Offensive')}
      ${pathField('FFmpeg', 'ffmpeg_path', 'file', [['ffmpeg', 'ffmpeg.exe']], 'Needed to make the finished video and the colour preview. Leave empty to find it automatically (HLAE\'s copy, PATH, winget). If there is a red cross, install it with <span class="mono">winget install Gyan.FFmpeg</span> or choose ffmpeg.exe here.')}
      <label class="field">Recordings folder<div class="pathfield"><input type="text" data-k="cfg.output_dir"><button class="btn" data-browse="output_dir" data-kind="folder" data-types="[]">Browse</button></div></label>
      <label class="field">Your in-game name<input type="text" data-k="cfg.my_name" placeholder="selected automatically when a demo opens"></label>
      <label class="check"><input type="checkbox" data-k="cfg.auto_launch"> Start HLAE and CS2 automatically</label>
      <label class="check"><input type="checkbox" data-k="cfg.own_cfg_folder"> Keep recording scripts out of the CS2 folder <span class="muted">(uses a copy of your CS2 settings; turn off only if recording stops working)</span></label>
      <label class="field">Extra CS2 launch options<input type="text" data-k="cfg.extra_launch_args" placeholder="optional (-insecure is always added; VAC switches are ignored)"></label></div>
    <div class="card col" data-sec="advanced"><h3>Camera and live HUD</h3>
      <label class="field">Camera command<input type="text" data-k="cfg.spec_command"><span class="hint">{slot} is the player's number in the demo, read automatically.</span></label>
      <label class="field">Slot offset<input type="number" data-k="cfg.spec_slot_offset" style="max-width:100px"></label>
      <label class="field">Live HUD command<input type="text" data-k="cfg.pov_command"><span class="hint">Runs before the demo loads (HLAE requires that). {steamid64} {userid} {slot} {accountid} {name} are filled in per player.</span></label>
      <div class="row"><button class="btn" id="hud-lab">${I('wand')} Run HUD test</button><span class="muted">Records one 4-second clip so you can check the live-player HUD in a minute.</span></div></div>
    <div class="card col" data-sec="advanced"><h3>Tools</h3>
      <label class="field">ReShade preset (.ini)<div class="pathfield"><input type="text" data-k="cfg.reshade_preset_path"><button class="btn" data-browse="reshade_preset_path" data-kind="file" data-types='[["ReShade preset","*.ini"]]'>Browse</button></div><span class="hint">${S.check.reshade_ini ? 'ReShade found in the CS2 folder.' : 'ReShade.ini not found in the CS2 folder: install ReShade for cs2.exe first.'}</span></label>
      <label class="field">Custom DLL to load (advanced)<div class="pathfield"><input type="text" data-k="cfg.skin_dll_path"><button class="btn" data-browse="skin_dll_path" data-kind="file" data-types='[["DLL","*.dll"]]'>Browse</button></div></label></div>
    <div class="card col" data-sec="general"><h3>Working with several demos</h3>
      <label class="field">Video settings<select id="demo-settings"><option value="shared">Same for every demo</option><option value="separate">Separate for each demo (new demos start with the defaults)</option></select></label>
      <div class="muted" id="ds-hint"></div>
      <button class="btn" id="ds-copy" style="align-self:flex-start">Copy this demo's settings to all demos</button></div>
    <div class="card col" data-sec="general"><h3>Updates</h3>
      <div>You have version <b>${esc(S.meta.version)}</b>. <span class="muted" id="upd-msg"></span></div>
      <div class="row"><button class="btn" id="upd-check">Check for updates</button><button class="btn primary" id="upd-show" hidden>Show update</button></div>
      <label class="check"><input type="checkbox" data-k="cfg.check_updates"> Check when the app starts <span class="muted">(asks GitHub for the newest version; nothing about you or your demos is sent)</span></label></div>
    ${appearanceCards()}
    <div class="card col" data-sec="general"><h3>Players</h3>
      <label class="check"><input type="checkbox" data-k="cfg.steam_avatars"> Show Steam profile pictures <span class="muted">(looked up on steamcommunity.com from the players' Steam IDs)</span></label></div>
  </div>`;
  wire(m);
  $$('[data-browse]', m).forEach(b => b.onclick = async () => {
    const p = await pickFile(b.dataset.kind, 'Choose', JSON.parse(b.dataset.types)); if (!p) return;
    S.cfg[b.dataset.browse] = p; $(`[data-k="cfg.${b.dataset.browse}"]`, m).value = p; persistCfg(b.dataset.browse);
  });
  $$('[data-st]', m).forEach(b => b.onclick = () => { S.setTab = b.dataset.st; renderSettings(); m.scrollTop = 0; });
  wireAppearance(m);
  $('#hud-lab').onclick = runHudTest;
  const updShow = () => {
    const u = S.update;
    $('#upd-msg', m).textContent = !u ? '' : !u.newer ? 'That is the newest one.' : u.ready ? `Version ${u.latest} is available.` : `Version ${u.latest} is being built. Try again in 15 minutes.`;
    $('#upd-show', m).hidden = !updateReady();
  };
  $('#upd-show', m).onclick = updateDialog;
  $('#upd-check', m).onclick = async e => {
    e.target.disabled = true; $('#upd-msg', m).textContent = 'Checking ...';
    try { await checkUpdates(true); updShow(); } catch (err) { $('#upd-msg', m).textContent = err.message; }
    e.target.disabled = false;
  };
  updShow();
  const ds = $('#demo-settings', m), dsShow = () => {
    ds.value = S.demoSettings;
    $('#ds-hint', m).textContent = S.demoSettings === 'separate'
      ? 'Resolution, effects, colors, skins, overlay and everything else on the Video generator tab is remembered per demo. Switching demos switches the settings.'
      : 'Anything you change on the Video generator tab applies to all demos. Clips and chosen kills are always separate.';
    $('#ds-copy', m).hidden = S.demoSettings !== 'separate' || !S.demo || S.lib.length < 2;
  };
  ds.onchange = () => { S.demoSettings = ds.value; persist(); dsShow(); toast(S.demoSettings === 'separate' ? 'Each demo now has its own settings' : 'All demos now use the settings of the open demo'); };
  $('#ds-copy', m).onclick = () => {
    S.lib.forEach(d => { S.projects[d.id] = { ...S.projects[d.id], style: clone(S.style) }; });
    persist(); toast(`Settings copied to ${S.lib.length} demos`);
  };
  dsShow();
}
async function runHudTest() {
  if (!S.demo) return toast('Open a demo first (Studio), then run the HUD test.', 'bad');
  const clip = S.clips[0] || (await suggest({}))[0];
  if (!clip) return toast('This player has no kills to test on. Pick another player.', 'bad');
  try {
    await api('/api/config', S.cfg);
    await api('/api/queue/hudtest', { demo: S.demo.id, clip, style: S.style });
    await refreshQueue(); toast('HUD test added to the queue. Press Start.', 'ok'); go('queue');
  } catch (e) { fail(e); }
}

// ============================================================ help
function renderHelp() {                                  // the one page behind the app icon: guide, change notes, about
  const tabs = { guide: 'How it works', new: "What's new", about: 'About' }, cur = tabs[S.helpTab] ? S.helpTab : 'guide';
  const page = {
    guide: () => `<div class="card col" style="line-height:1.6">
    <div><b>1. Open a demo.</b> Choose a .dem, .dem.zst or .dem.bz2 file. The app reads every kill and draws a radar from where players walked.</div>
    <div><b>2. Pick kills.</b> On <i>Players</i> choose the player, click the kills you want and press <i>Add to sequence</i>.</div>
    <div><b>3. Shape the video.</b> On <i>Video generator</i> reorder or trim clips, set resolution, FPS and quality, and open <i>Edit sequence settings</i> for HUD, motion blur, color, tint, camera and weapon options.</div>
    <div><b>3b. Effects and camera shots (optional).</b> In the sequence editor press <i>+ Effect</i> next to a kill: X-ray, slow motion, zoom, color look, no HUD, your own commands, or a third-person camera shot. Try one short clip first. If you prefer the separate Cinematic tab, switch it on in Settings &gt; Appearance and layout.</div>
    <div><b>4. Render.</b> <i>Add to queue</i>, then <i>Start queue</i>. HLAE starts CS2, records every clip, then FFmpeg builds the video. Do not touch the game window while it records.</div>
    <div class="note">CS2 is started with <b>-insecure</b> while recording. Close it before you queue for matchmaking or FACEIT.</div>
    <div><b>Live HUD.</b> If the live-player HUD does not appear: Settings &gt; <i>Run HUD test</i> records a 4-second clip to check it. If it still fails, open the job card and press <i>Export diagnostics</i>.</div></div>`,
    new: () => `<div class="card">${notesHtml(S.meta.changelog || [])}</div>`,
    about: () => `<div class="card col" style="line-height:1.6">
      <div>Turns CS2 demos into highlight videos, with HLAE and FFmpeg. Everything runs on this computer.</div>
      <div class="muted">CS2 is always started with <b>-insecure</b> and the app is only for watching demos. Not affiliated with or endorsed by Valve. Weapon icons, map pictures and radars are Valve artwork (see the README).</div>
      <div class="row wrap"><button class="btn" id="h-safe">${I('shield', 'sm')} Why recording is VAC-safe</button><button class="btn" id="h-upd">${I('refresh', 'sm')} Check for updates</button><span class="muted" id="h-msg"></span></div></div>`,
  };
  $('#main').innerHTML = `<div class="hub"><div class="about page"><img src="/web/assets/logo.svg" alt=""><div><div class="wordmark">cs-clipper <span>Studio</span></div><div class="muted">Version ${esc(S.meta.version)}</div></div></div>
    <div class="tabs">${Object.entries(tabs).map(([k, t]) => `<button data-h="${k}" class="${k === cur ? 'on' : ''}">${t}</button>`).join('')}</div>${page[cur]()}</div>`;
  $$('[data-h]').forEach(b => b.onclick = () => { S.helpTab = b.dataset.h; renderHelp(); });
  if (cur === 'about') {
    $('#h-safe').onclick = safetyDialog;
    $('#h-upd').onclick = async () => {
      const msg = $('#h-msg'); msg.textContent = 'Checking ...';
      try { const u = await checkUpdates(true); msg.textContent = u.newer ? '' : 'You have the newest version.'; if (updateReady()) updateDialog(); else if (u.newer) msg.textContent = `Version ${u.latest} is being built. Try again in 15 minutes.`; } catch (e) { msg.textContent = e.message; }
    };
  }
}

// ============================================================ boot
async function boot() {
  try {
    const st = await api('/api/state');
    S.meta = st; S.cfg = st.config; S.check = st.check; S.lib = st.library;
    S.style = deepMerge(clone(st.defaults), st.state.style || {});
    S.theme = cleanTheme(st.state.theme); S.layout = cleanLayout(st.state.layout);
    S.projects = st.state.projects || {};
    S.demoSettings = st.state.demoSettings === 'separate' ? 'separate' : 'shared';
    S.mapPics = st.state.mapPics || {};
    try { S.wm = await (await fetch('/web/assets/weapons/manifest.json')).json(); } catch { S.wm = {}; }
    applyTheme(); applyLayout(); wireLibGrip();
    const last = st.state.lastDemo;
    render();
    if (last && S.lib.some(d => d.id === last)) await selectDemo(last);
    pollQueue();
    if (st.state.lastVersion !== S.meta.version) {
      if (Object.keys(st.state).length && !(vcmp(st.state.lastVersion || '0', S.meta.version) > 0)) whatsNew(st.state.lastVersion);      // not on a brand-new install
      api('/api/state', { lastVersion: S.meta.version }).catch(() => {});
    }
    if (S.cfg.check_updates !== false) checkUpdates(false).then(() => updateReady() && toast(`Version ${S.update.latest} is available`, '', { label: 'Show', fn: updateDialog })).catch(() => { /* offline or no public release: stay quiet */ });
  } catch (e) { $('#main').innerHTML = `<div class="card" style="max-width:560px"><b>Could not start.</b><div class="muted">${esc(e.message)}</div></div>`; }
}
boot();
// tell the app this window is open; it quits when the window goes away (and keeps running during a render)
const alive = () => fetch('/api/alive').catch(() => {});
alive(); setInterval(alive, 5000);
addEventListener('pagehide', () => { try { navigator.sendBeacon('/api/bye', new Blob(['{}'], { type: 'application/json' })); } catch { } });
