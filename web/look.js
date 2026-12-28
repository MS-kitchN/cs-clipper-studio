/* look.js - themes, accent colors and layouts (Settings > Appearance and layout), and the two drag handles.
   Add a theme: one block of colors in style.css (:root[data-theme="name"], .tsw[data-theme="name"]) + one line in THEMES.
   Loaded before app.js; it uses app.js's helpers ($, $$, S, persist, ...) only after the page has started. */
const THEMES = [  // id, name, light?, its own accent color
  ['dark', 'Dark', 0, '#5b9dff'], ['black', 'Black', 0, '#5b9dff'], ['navy', 'Navy', 0, '#5fa8ff'], ['violet', 'Violet', 0, '#a78bff'],
  ['forest', 'Forest', 0, '#56d08a'], ['wine', 'Wine', 0, '#ff6f91'], ['coffee', 'Coffee', 0, '#f0a24a'],
  ['light', 'Light', 1, '#2f6fe4'], ['sand', 'Sand', 1, '#a85a08'], ['ice', 'Ice', 1, '#1f6fd1'], ['custom', 'Your own', 0, ''],
];
const ACCENTS = [  // name, color on dark, color on light
  ['Blue', '#5b9dff', '#2f6fe4'], ['Green', '#3ecf8e', '#12915d'], ['Orange', '#f0a24a', '#c46a00'],
  ['Pink', '#f06a9b', '#d03a78'], ['Purple', '#a08bff', '#6b4fe0'], ['Grey', '#aeb2bb', '#5b606b'],
];
const prefersLight = matchMedia('(prefers-color-scheme: light)');
function luminance(hex) { const n = parseInt(hex.slice(1), 16); return (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255; }
const isHex = v => /^#[0-9a-f]{6}$/i.test(v || '');

function cleanTheme(t) {
  if (t && !t.base && t.accent === 'Blue') t = { ...t, accent: 'theme' };      // before 3.17 blue was simply the default
  t = { mode: 'dark', accent: 'theme', custom: '#5b9dff', base: '#3b6ea5', ...(t || {}) };
  if (t.mode !== 'system' && !THEMES.some(x => x[0] === t.mode)) t.mode = 'dark';
  if (!['theme', 'custom'].includes(t.accent) && !ACCENTS.some(a => a[0] === t.accent)) t.accent = 'theme';
  if (!isHex(t.custom)) t.custom = '#5b9dff';
  if (!isHex(t.base)) t.base = '#3b6ea5';
  return t;
}
const themeNow = () => (S.theme.mode === 'system' ? (prefersLight.matches ? 'light' : 'dark') : S.theme.mode);
function applyTheme() {
  const t = S.theme, id = themeNow(), root = document.documentElement, th = THEMES.find(x => x[0] === id), a = ACCENTS.find(x => x[0] === t.accent);
  root.dataset.theme = id;
  root.style.setProperty('--base', t.base);
  const own = th[3] || (luminance(t.base) < 0.35 ? '#5b9dff' : t.base);
  const col = t.accent === 'custom' ? t.custom : a ? a[th[2] ? 2 : 1] : own;
  root.style.setProperty('--accent', col);
  root.style.setProperty('--accent-ink', luminance(col) > 0.6 ? '#101114' : '#ffffff');
}
prefersLight.addEventListener?.('change', () => S.theme?.mode === 'system' && applyTheme());

// ------------------------------------------------------------ layout
const LAYOUT = {  // setting: [title, {value: name}]
  nav: ['Navigation', { icons: 'Icons on the side', names: 'Icons with names', top: 'Bar at the top' }],
  side: ['Demo list position', { left: 'Left', right: 'Right' }],
  lib: ['Demo list style', { cards: 'Pictures', list: 'Short list' }],
  radar: ['Radar', { right: 'Right of the kills', left: 'Left of the kills', off: 'Hidden' }],
  cine: ['Cinematic shots', { editor: 'In the sequence editor', tab: 'Also in their own tab (classic)' }],
  density: ['Spacing', { normal: 'Comfortable', compact: 'Compact' }],
};
const PRESETS = {
  classic: ['Classic', { nav: 'icons', side: 'left', lib: 'cards', radar: 'right', density: 'normal' }],
  compact: ['Compact', { nav: 'icons', side: 'left', lib: 'list', radar: 'right', density: 'compact' }],
  mirrored: ['Mirrored', { nav: 'icons', side: 'right', lib: 'cards', radar: 'left', density: 'normal' }],
  topbar: ['Top bar', { nav: 'top', side: 'left', lib: 'list', radar: 'right', density: 'normal' }],
  kills: ['Kills first', { nav: 'top', side: 'left', lib: 'list', radar: 'off', density: 'compact' }],
};
const LIB_W = [170, 248, 460], KILLS_W = [30, 54, 75];   // smallest, normal, largest (pixels / percent)
const within = (v, [lo, normal, hi]) => (Number.isFinite(+v) && v !== null && v !== '' ? Math.min(hi, Math.max(lo, +v)) : normal);
function cleanLayout(l) {
  const out = { libw: within(l?.libw, LIB_W), kills: within(l?.kills, KILLS_W) };
  for (const [k, [, opts]] of Object.entries(LAYOUT)) out[k] = l && opts[l[k]] ? l[k] : PRESETS.classic[1][k] ?? Object.keys(opts)[0];
  return out;
}
function applyLayout() {
  const root = document.documentElement;
  for (const k of Object.keys(LAYOUT)) root.dataset[k] = S.layout[k];
  root.style.setProperty('--libw', S.layout.libw + 'px');
  root.style.setProperty('--kills', S.layout.kills + '%');
}
function setLayout(change) {
  S.layout = cleanLayout({ ...S.layout, ...change });
  applyLayout(); persist();
  if (S.screen === 'settings') renderSettings();
  else if (S.screen === 'studio' && S.demo && S.tab === 'players') renderPlayers();
}

// ------------------------------------------------------------ drag handles (mouse, touch, or focus + arrow keys)
function wireGrip(el, { key, range, step, measure }) {
  const set = v => { S.layout[key] = within(v, range); applyLayout(); };
  el.onpointerdown = e => {
    e.preventDefault(); el.setPointerCapture(e.pointerId); el.classList.add('drag'); document.body.classList.add('resizing');
    el.onpointermove = m => set(measure(m.clientX));
    el.onpointerup = el.onpointercancel = () => { el.onpointermove = null; el.classList.remove('drag'); document.body.classList.remove('resizing'); persist(); };
  };
  el.ondblclick = () => { set(null); persist(); };
  el.onkeydown = e => {
    const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (!d) return;
    e.preventDefault(); set(S.layout[key] + d * step * (key === 'libw' ? (S.layout.side === 'right' ? -1 : 1) : (S.layout.radar === 'left' ? -1 : 1))); persist();
  };
}
function wireLibGrip() {
  wireGrip($('#lib-grip'), { key: 'libw', range: LIB_W, step: 16, measure: x => { const r = $('#library').getBoundingClientRect(); return S.layout.side === 'right' ? r.right - x : x - r.left; } });
}
function wireKillGrip() {
  wireGrip($('#kill-grip'), { key: 'kills', range: KILLS_W, step: 3, measure: x => { const r = $('.split.fit').getBoundingClientRect(); return (S.layout.radar === 'left' ? r.right - x : x - r.left) / r.width * 100; } });
}

// ------------------------------------------------------------ Settings > Appearance and layout
function appearanceCards() {
  const t = S.theme, l = S.layout;
  const sw = (id, name) => `<button class="tsw ${t.mode === id ? 'on' : ''}" data-theme="${id === 'system' ? (prefersLight.matches ? 'light' : 'dark') : id}" data-pick="${id}"><span class="pic"><i></i><b></b><u></u></span><span class="nm">${name}</span></button>`;
  const mini = p => `<span class="lay" data-n="${p.nav}" data-s="${p.side}" data-l="${p.lib}" data-r="${p.radar}"><i class="n"></i><i class="l"></i><i class="k"></i><i class="r"></i></span>`;
  const same = p => Object.keys(p).every(k => p[k] === l[k]);
  return `<div class="card col full" data-sec="look"><h3>Theme</h3>
      <div class="tsws">${THEMES.map(x => sw(x[0], x[1])).join('')}${sw('system', 'Same as Windows')}</div>
      <label class="row" id="own-base" ${t.mode === 'custom' ? '' : 'hidden'}><input type="color" id="theme-base" value="${t.base}"> <span class="muted">Color of your own theme. It is darkened, so text stays readable.</span></label>
      <div><div class="muted" style="margin-bottom:6px">Accent color <span style="font-size:11px">(selection, sliders, links)</span></div>
        <div class="swatches"><button class="btn sm ${t.accent === 'theme' ? 'picked' : ''}" data-accent="theme">Match the theme</button>${ACCENTS.map(a => `<button class="swatch ${t.accent === a[0] ? 'on' : ''}" data-accent="${a[0]}" title="${a[0]}" style="background:${a[1]}"></button>`).join('')}
        <input type="color" id="accent-custom" value="${t.custom}" title="Your own color"></div></div></div>
    <div class="card col full" data-sec="look"><h3>Layout</h3>
      <div class="tsws">${Object.entries(PRESETS).map(([k, [n, p]]) => `<button class="tsw ${same(p) ? 'on' : ''}" data-preset="${k}">${mini(p)}<span class="nm">${n}</span></button>`).join('')}</div>
      <div class="muted">Or choose each part yourself:</div>
      <div class="grid3">${Object.entries(LAYOUT).map(([k, [n, o]]) => `<label class="field">${n}<select data-lay="${k}">${Object.entries(o).map(([v, tx]) => `<option value="${v}" ${l[k] === v ? 'selected' : ''}>${tx}</option>`).join('')}</select></label>`).join('')}</div>
      <div class="row wrap"><button class="btn sm" id="lay-reset">Reset sizes</button><span class="muted">In the Studio, drag the edge of the demo list or the gap between the kills and the radar to resize them.</span></div></div>`;
}
function wireAppearance(m) {
  const done = () => { applyTheme(); persist(); renderSettings(); };
  $$('[data-pick]', m).forEach(b => b.onclick = () => { S.theme.mode = b.dataset.pick; done(); });
  $$('[data-accent]', m).forEach(b => b.onclick = () => { S.theme.accent = b.dataset.accent; done(); });
  $('#accent-custom', m).oninput = e => { S.theme.accent = 'custom'; S.theme.custom = e.target.value; applyTheme(); persist(); };
  $('#theme-base', m).oninput = e => { S.theme.base = e.target.value; applyTheme(); persist(); };
  $$('[data-preset]', m).forEach(b => b.onclick = () => setLayout(PRESETS[b.dataset.preset][1]));
  $$('[data-lay]', m).forEach(el => el.onchange = () => setLayout({ [el.dataset.lay]: el.value }));
  $('#lay-reset', m).onclick = () => { setLayout({ libw: null, kills: null }); toast('Sizes reset'); };
}
