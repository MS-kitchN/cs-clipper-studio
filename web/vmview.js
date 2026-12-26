// ============================================================ viewmodel preview (WebGL, no libraries)
// A small 3D scene: a camera at the origin looking along +Y (x = right, z = up, like the game's world), and a weapon
// with a forearm that is moved by viewmodel_offset_x / y / z and seen through viewmodel_fov, the way the game does it.
// The shapes are simple boxes and tubes drawn by this app: they are NOT CS2's models, so it shows how the numbers move
// and scale the weapon, not what it looks like in the game.
//
//   const gl = VmGL.create(canvas);   // null when the browser has no WebGL
//   gl.draw({ fov, x, y, z, hand: 'right' | 'left', weapon: 'ak47', inspect: 0..1 });

const VmGL = (() => {
  // ---- tiny matrix helpers (column-major, like WebGL expects)
  const I4 = () => new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]);
  const mul = (a, b) => { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) { let s = 0; for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k]; o[c * 4 + r] = s; } return o; };
  const tr = (x, y, z) => { const m = I4(); m[12] = x; m[13] = y; m[14] = z; return m; };
  const sc = (x, y, z) => { const m = I4(); m[0] = x; m[5] = y; m[10] = z; return m; };
  const rx = a => { const c = Math.cos(a), s = Math.sin(a), m = I4(); m[5] = c; m[6] = s; m[9] = -s; m[10] = c; return m; };
  const ry = a => { const c = Math.cos(a), s = Math.sin(a), m = I4(); m[0] = c; m[2] = -s; m[8] = s; m[10] = c; return m; };
  const rz = a => { const c = Math.cos(a), s = Math.sin(a), m = I4(); m[0] = c; m[1] = s; m[4] = -s; m[5] = c; return m; };
  const persp = (fy, asp, n, f) => { const t = 1 / Math.tan(fy / 2), m = new Float32Array(16); m[0] = t / asp; m[5] = t; m[10] = (f + n) / (n - f); m[11] = -1; m[14] = 2 * f * n / (n - f); return m; };
  // world (x right, y forward, z up)  ->  camera (x right, y up, -z forward)
  const VIEW = new Float32Array([1, 0, 0, 0, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 0, 1]);
  const rot3 = m => new Float32Array([m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10]]);
  const DEG = Math.PI / 180;

  // ---- meshes: a unit box and a unit tube (radius 1, length 1 along Y)
  function boxMesh() {
    const v = [], faces = [[[1, 0, 0], [0, 1, 0], [0, 0, 1]], [[-1, 0, 0], [0, 0, 1], [0, 1, 0]], [[0, 1, 0], [0, 0, 1], [1, 0, 0]], [[0, -1, 0], [1, 0, 0], [0, 0, 1]], [[0, 0, 1], [1, 0, 0], [0, 1, 0]], [[0, 0, -1], [0, 1, 0], [1, 0, 0]]];
    for (const [n, u, w] of faces) {
      const P = (a, b) => [0.5 * n[0] + 0.5 * a * u[0] + 0.5 * b * w[0], 0.5 * n[1] + 0.5 * a * u[1] + 0.5 * b * w[1], 0.5 * n[2] + 0.5 * a * u[2] + 0.5 * b * w[2]];
      for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) v.push(...P(a, b), ...n);
    }
    return new Float32Array(v);
  }
  function tubeMesh(seg = 20) {
    const v = [];
    for (let i = 0; i < seg; i++) {
      const a0 = i / seg * 2 * Math.PI, a1 = (i + 1) / seg * 2 * Math.PI;
      const p = (a, y) => [Math.cos(a), y, Math.sin(a)];
      const n0 = [Math.cos(a0), 0, Math.sin(a0)], n1 = [Math.cos(a1), 0, Math.sin(a1)];
      v.push(...p(a0, -0.5), ...n0, ...p(a1, -0.5), ...n1, ...p(a1, 0.5), ...n1, ...p(a0, -0.5), ...n0, ...p(a1, 0.5), ...n1, ...p(a0, 0.5), ...n0);
      for (const y of [-0.5, 0.5]) { const n = [0, y * 2, 0]; v.push(0, y, 0, ...n, ...p(y > 0 ? a0 : a1, y), ...n, ...p(y > 0 ? a1 : a0, y), ...n); }
    }
    return new Float32Array(v);
  }

  // ---- the weapons. part = [kind, x, y, z, sx, sy, sz, colour, pitchDeg]; kind b = box, t = tube (sx = radius, sy = length)
  // y = 0 is about where the right hand holds the weapon; the muzzle points to +y.
  const METAL = '#2c3038', DARK = '#1b1e24', WOOD = '#8a5a32', STEEL = '#b9bec8', OLIVE = '#56664a', LENS = '#6fb4ff';
  const rifle = (o = {}) => [
    ['b', 0, 1, 0.2, 2.4, 15, 3.2, o.body || METAL], ['b', 0, 1.5, 2.1, 1.8, 13, 0.7, o.body || METAL],
    ['t', 0, 17.5, 0.9, 0.55, 15, 0, o.barrel || DARK], ['t', 0, 12, 2.2, 0.5, 9, 0, METAL],
    ['b', 0, 10.5, -0.1, 2.7, 10, 2.7, o.wood || WOOD], ['b', 0, 24.8, 2.2, 0.3, 0.6, 2, DARK],
    ['b', 0, -5.2, -3.7, 1.8, 2.4, 5.4, o.wood || WOOD, -18], ['b', 0, 3.2, -5.4, 1.7, 4.2, 8.4, METAL, o.mag || 16],
    ['b', 0, -13, -0.8, 2.3, 10, 3.8, o.stock || o.wood || WOOD],
  ];
  const WEAPONS = {
    ak47: { parts: rifle(), left: 1 },
    m4a1_silencer: { parts: [...rifle({ body: '#3a3f48', wood: '#23262c', stock: '#23262c', mag: 4 }), ['t', 0, 25, 0.9, 1.15, 12, 0, '#16181d']], left: 1 },
    m4a1: { parts: [...rifle({ body: '#3a3f48', wood: '#23262c', stock: '#23262c', mag: 4 }), ['b', 0, 2, 3.2, 1.3, 9, 1.5, '#3a3f48'], ['t', 0, 20, 0.9, 0.6, 8, 0, '#16181d']], left: 1 },
    awp: { parts: [['b', 0, 0, 0, 2.4, 16, 3.2, OLIVE], ['t', 0, 20, 0.9, 0.8, 26, 0, DARK], ['t', 0, 3, 4.1, 1.35, 14, 0, '#16181d'], ['t', 0, 10.2, 4.1, 1.5, 0.6, 0, LENS], ['b', 0, -14, -0.7, 2.6, 13, 4.2, OLIVE], ['b', 0, -5, -3.7, 1.8, 2.4, 5.2, OLIVE, -16], ['b', 0, 2, -4.4, 1.5, 3, 4, DARK, 8], ['b', 2.1, -2, 1.2, 1.6, 0.8, 0.8, STEEL]], left: 1 },
    deagle: { parts: [['b', 0, 2, 1.4, 1.7, 13, 2.6, STEEL], ['b', 0, -1, -1.5, 1.7, 7.5, 3, '#8f949e'], ['b', 0, -4.2, -4.6, 1.8, 3, 6.5, '#2a2d33', -14], ['t', 0, 9, 1.5, 0.6, 3.5, 0, '#8f949e']], left: 0 },
    usp_silencer: { parts: [['b', 0, 1.5, 1.4, 1.5, 13, 2.4, '#3b4048'], ['b', 0, -0.5, -1.2, 1.5, 8, 2.4, '#23262c'], ['b', 0, -3.8, -4.4, 1.6, 2.8, 6.2, '#23262c', -14], ['t', 0, 15, 1.7, 0.95, 11, 0, '#16181d']], left: 0 },
    glock: { parts: [['b', 0, 1, 1.6, 1.5, 12, 2.4, '#1b1d22'], ['b', 0, -0.5, -1, 1.5, 9, 2.4, '#33363d'], ['b', 0, -3.7, -4.3, 1.6, 2.8, 6.2, '#26282d', -12]], left: 0 },
    knife_karambit: { parts: [['b', 0, -1.5, -0.2, 1.6, 6.5, 2.2, '#2a2d33'], ['t', 0, -5.2, -0.2, 1.7, 0.7, 0, STEEL, 90], ['b', 0, 3, 1.0, 0.45, 5.2, 2.8, STEEL, -18], ['b', 0, 7.2, 3.2, 0.4, 4.6, 2.2, STEEL, -42], ['b', 0, 10.3, 5.0, 0.35, 3.4, 1.4, '#d8dce4', -66]], left: 0 },
  };
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
  const SLEEVE = hex('#44607f'), GLOVE = hex('#aeb7c6');

  function create(canvas) {
    let g; try { g = canvas.getContext('webgl', { antialias: true, alpha: true, premultipliedAlpha: false }) || canvas.getContext('experimental-webgl'); } catch { g = null; }
    if (!g) return null;
    const sh = (t, src) => { const s = g.createShader(t); g.shaderSource(s, src); g.compileShader(s); if (!g.getShaderParameter(s, g.COMPILE_STATUS)) throw new Error(g.getShaderInfoLog(s)); return s; };
    let prog;
    try {
      prog = g.createProgram();
      g.attachShader(prog, sh(g.VERTEX_SHADER, 'attribute vec3 aP; attribute vec3 aN; uniform mat4 uMVP; uniform mat3 uN; varying vec3 vN; void main(){ vN = uN * aN; gl_Position = uMVP * vec4(aP, 1.0); }'));
      g.attachShader(prog, sh(g.FRAGMENT_SHADER, 'precision mediump float; uniform vec3 uC; varying vec3 vN; void main(){ vec3 n = normalize(vN); float d = max(dot(n, normalize(vec3(-0.35, -0.45, 0.85))), 0.0); float r = pow(max(dot(n, normalize(vec3(0.5, -0.3, 0.8))), 0.0), 6.0) * 0.12; gl_FragColor = vec4(uC * (0.38 + 0.62 * d) + r, 1.0); }'));
      g.linkProgram(prog);
      if (!g.getProgramParameter(prog, g.LINK_STATUS)) throw new Error(g.getProgramInfoLog(prog));
    } catch { return null; }
    g.useProgram(prog);
    const loc = { P: g.getAttribLocation(prog, 'aP'), N: g.getAttribLocation(prog, 'aN'), mvp: g.getUniformLocation(prog, 'uMVP'), n: g.getUniformLocation(prog, 'uN'), c: g.getUniformLocation(prog, 'uC') };
    const buf = data => { const b = g.createBuffer(); g.bindBuffer(g.ARRAY_BUFFER, b); g.bufferData(g.ARRAY_BUFFER, data, g.STATIC_DRAW); return { b, n: data.length / 6 }; };
    const MESH = { b: buf(boxMesh()), t: buf(tubeMesh()) };
    g.enable(g.DEPTH_TEST);

    function part(kind, M, N, color) {
      const m = MESH[kind];
      g.bindBuffer(g.ARRAY_BUFFER, m.b);
      g.enableVertexAttribArray(loc.P); g.vertexAttribPointer(loc.P, 3, g.FLOAT, false, 24, 0);
      g.enableVertexAttribArray(loc.N); g.vertexAttribPointer(loc.N, 3, g.FLOAT, false, 24, 12);
      g.uniformMatrix4fv(loc.mvp, false, M); g.uniformMatrix3fv(loc.n, false, N); g.uniform3fv(loc.c, color);
      g.drawArrays(g.TRIANGLES, 0, m.n);
    }

    function draw({ fov = 68, x = 0, y = 0, z = 0, hand = 'right', weapon = 'ak47', inspect = 0 }) {
      const dpr = window.devicePixelRatio || 1, w = Math.max(2, Math.round(canvas.clientWidth * dpr)), h = Math.max(2, Math.round(canvas.clientHeight * dpr));
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      g.viewport(0, 0, w, h); g.clearColor(0, 0, 0, 0); g.clear(g.COLOR_BUFFER_BIT | g.DEPTH_BUFFER_BIT);
      // the game's FOV is the horizontal angle of a 4:3 picture and is widened for wider screens (Hor+)
      const hf = Math.min(170, Math.max(5, +fov || 68)) * DEG, vf = 2 * Math.atan(Math.tan(hf / 2) / (4 / 3));
      const P = mul(persp(vf, w / h, 0.5, 400), VIEW);
      const left = hand === 'left', def = WEAPONS[weapon] || WEAPONS.ak47;
      // where the weapon sits before the offsets (tuned so the CS2 default offsets look like the game's default view)
      const px = 6.2 + (+x || 0), py = 27 + (+y || 0), pz = -5.2 + (+z || 0);
      let G = mul(tr(left ? -px : px, py, pz), rz(8 * DEG));
      if (left) G = mul(G, sc(-1, 1, 1));
      if (inspect > 0) { const s = Math.sin(inspect * Math.PI); G = mul(G, mul(mul(rz(s * 35 * DEG), rx(s * 12 * DEG)), ry(s * 40 * DEG))); }
      const draws = [];
      for (const [k, cx, cy, cz, sx, sy, sz, col, pitch] of def.parts) {
        const R = rx((pitch || 0) * DEG);
        const S = k === 'b' ? sc(sx, sy, sz) : sc(sx, sy, sx);
        const rr = k === 't' && pitch === 90 ? rz(90 * DEG) : R;
        draws.push([k, mul(G, mul(tr(cx, cy, cz), mul(rr, S))), rot3(mul(G, rr)), hex(col)]);
      }
      // right forearm and glove under the grip, and for two-handed weapons the left hand under the front
      const arm = (hx, hy, hz, ex, ey, ez, r, col, glove) => {
        const dx = ex - hx, dy = ey - hy, dz = ez - hz, len = Math.hypot(dx, dy, dz);
        const yaw = Math.atan2(-dx, dy), pitch = Math.asin(dz / len);
        const A = mul(tr((hx + ex) / 2, (hy + ey) / 2, (hz + ez) / 2), mul(rz(yaw), mul(rx(pitch), sc(r, len, r))));
        const Rr = mul(rz(yaw), rx(pitch));
        draws.push(['t', mul(G, A), rot3(mul(G, Rr)), col]);
        if (glove) { const Hh = mul(tr(hx, hy, hz), mul(rz(yaw), mul(rx(pitch), sc(r * 1.25, r * 3.2, r * 1.25)))); draws.push(['t', mul(G, Hh), rot3(mul(G, Rr)), GLOVE]); }
      };
      arm(0.4, -4.2, -4.4, 4.5, -26, -15, 1.9, SLEEVE, true);
      if (def.left) arm(-0.6, 11, -3.4, -9, -18, -15, 1.7, SLEEVE, true);
      for (const [k, M, N, col] of draws) part(k, mul(P, M), N, col);
    }
    return { draw };
  }
  return { create, WEAPONS };
})();
