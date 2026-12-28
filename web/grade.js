/* grade.js - draws the color correction preview right here in the page (WebGL), so it follows the sliders while you drag them.
 *
 * The video itself is always graded by FFmpeg (effects.py, grade_filters). This file repeats the same steps as a small graphics-card
 * program: eq -> colorbalance -> unsharp -> vignette -> noise, plus the soft edges. As soon as you let go, the page asks the app for the real
 * FFmpeg picture and shows that one. If you change grade_filters() in effects.py, change it here too; tests/test_grade.py compares the two. */

// preset + world tint + sliders, added up (same as grade_params in effects.py)
function gradeNumbers(grade, meta) {
  const out = { ...meta.grade_neutral };
  const plus = (set, k) => { for (const [key, v] of Object.entries(set || {})) out[key] += v * k; };
  plus(meta.grade_values[grade.preset], grade.strength / 100);
  plus(meta.world_values[grade.world], grade.world_strength / 100);
  for (const key in out) out[key] += +(grade[key] ?? 0);
  return out;
}

const GRADE_VERTEX = 'attribute vec2 p; varying vec2 uv; void main() { uv = vec2(p.x + 1.0, 1.0 - p.y) / 2.0; gl_Position = vec4(p, 0.0, 1.0); }';
const GRADE_PIXEL = `
precision highp float;
varying vec2 uv;
uniform sampler2D pic, soft;
uniform vec2 size;
uniform vec4 eq;                 // brightness, contrast, saturation, gamma
uniform vec4 fast;               // luma times + plus, color times + plus (0 = leave alone): see eqFast()
uniform vec3 sh, mid, hi;        // color balance of shadows, mids, highlights
uniform float sharp, vig, grain, seed, edge, focus, ready;

// RGB <-> YUV the way FFmpeg stores video (BT.601, luma 16-235)
vec3 toYuv(vec3 c) {
  float y = dot(c, vec3(0.299, 0.587, 0.114));
  return vec3(16.0 + 219.0 * y, 128.0 + 224.0 * (c.b - y) / 1.772, 128.0 + 224.0 * (c.r - y) / 1.402) / 255.0;
}
vec3 toRgb(vec3 v) {
  float y = (v.x * 255.0 - 16.0) / 219.0, u = (v.y * 255.0 - 128.0) / 224.0 * 1.772, w = (v.z * 255.0 - 128.0) / 224.0 * 1.402;
  return clamp(vec3(y + w, y - (0.114 * u + 0.299 * w) / 0.587, y + u), 0.0, 1.0);
}
vec3 colors(vec3 c) {
  vec3 v = toYuv(c);
  vec3 i = floor(v * 255.0 + 0.5);
  if (eq.w != 1.0) v.x = pow(clamp(eq.y * (v.x - 0.5) + 0.5 + eq.x, 0.0, 1.0), 1.0 / eq.w);
  else if (fast.x > 0.0) v.x = clamp(floor(i.x * fast.x) + fast.y, 0.0, 255.0) / 255.0;
  if (fast.z >= 0.0) v.yz = clamp(floor(i.yz * fast.z) + fast.w, 0.0, 255.0) / 255.0;
  c = toRgb(v);
  float l = max(c.r, max(c.g, c.b)) + min(c.r, min(c.g, c.b));
  float s = clamp((0.333 - l) * 4.0 + 0.5, 0.0, 1.0), h = clamp((l + 0.333 - 1.0) * 4.0 + 0.5, 0.0, 1.0);
  float m = clamp((l - 0.333) * 4.0 + 0.5, 0.0, 1.0) * clamp((1.0 - l - 0.333) * 4.0 + 0.5, 0.0, 1.0);
  return clamp(c + 0.7 * (s * sh + m * mid + h * hi), 0.0, 1.0);
}
vec3 at(vec2 d) { return colors(texture2D(pic, uv + d / size).rgb); }
float random(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233)) + seed) * 43758.5453); }

void main() {
  if (ready > 0.0) { gl_FragColor = vec4(texture2D(soft, uv).rgb, 1.0); return; }      // a finished picture from FFmpeg
  vec3 c = at(vec2(0.0));
  if (sharp > 0.0) {                                       // unsharp 5x5 on the luma
    float blur = 0.0;
    for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {
      float a = x == 0 ? 6.0 : (x == 1 || x == -1) ? 4.0 : 1.0, b = y == 0 ? 6.0 : (y == 1 || y == -1) ? 4.0 : 1.0;
      blur += toYuv(at(vec2(float(x), float(y)))).x * a * b / 256.0;
    }
    vec3 v = toYuv(c);
    v.x = clamp(v.x + (v.x - blur) * sharp, 0.0, 1.0);
    c = toRgb(v);
  }
  vec2 mid2 = (uv - 0.5) * size;
  if (vig > 0.0) c *= pow(cos(vig * length(mid2) / length(size / 2.0)), 4.0);
  if (grain > 0.0) {
    float g = sqrt(-2.0 * log(max(1e-4, random(uv * size)))) * cos(6.28318 * random(uv * size + 7.0));
    c = clamp(c + g * grain, 0.0, 1.0);
  }
  if (edge > 0.0) {                                        // depth-of-field look: the edges fade into a blurred copy
    float r = length((uv - 0.5) * 2.0), k = clamp((r - focus) / 0.55, 0.0, 1.0);
    c = mix(c, colors(texture2D(soft, uv).rgb), k * k * (3.0 - 2.0 * k));
  }
  gl_FragColor = vec4(c, 1.0);
}`;

// FFmpeg's eq uses whole-number maths when there is no gamma, which comes out about one step darker. Copied so nothing jumps when you let go.
function eqFast(contrast, brightness) {
  const c = Math.trunc(contrast * 4096);
  return [c / 4096, Math.trunc(Math.trunc(100 * Math.fround(brightness.toFixed(4)) + 100) * 511 / 200) - 128 - Math.trunc(c / 32)];
}

/** gradeView(canvas) -> { load(imageUrl), draw(numbers, dof), show(finished image) }, or null when the browser has no WebGL. */
function gradeView(canvas) {
  const gl = canvas.getContext('webgl', { preserveDrawingBuffer: true, antialias: false });
  if (!gl) return null;
  const part = (kind, text) => { const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(prog, s); };
  const prog = gl.createProgram();
  part(gl.VERTEX_SHADER, GRADE_VERTEX); part(gl.FRAGMENT_SHADER, GRADE_PIXEL); gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return null;
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const spot = gl.getAttribLocation(prog, 'p'); gl.enableVertexAttribArray(spot); gl.vertexAttribPointer(spot, 2, gl.FLOAT, false, 0, 0);
  const U = name => gl.getUniformLocation(prog, name);
  const texture = (slot, name) => {
    gl.activeTexture(gl.TEXTURE0 + slot); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.uniform1i(U(name), slot);
    for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR);
  };
  texture(0, 'pic'); texture(1, 'soft');
  const put = (slot, src) => { gl.activeTexture(gl.TEXTURE0 + slot); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, src); };
  let img = null, softAt = -1;
  return {
    async load(url) {
      const im = new Image(); im.src = url; await im.decode();
      img = im; softAt = -1;
      canvas.width = im.naturalWidth; canvas.height = im.naturalHeight;
      gl.viewport(0, 0, canvas.width, canvas.height); put(0, im);
    },
    draw(p, dof) {
      if (!img) return false;
      const lim = (v, a, b) => Math.min(b, Math.max(a, v)), one = v => lim(v, -1, 1), t = p.temperature / 100, tint = p.tint / 100;
      const w = canvas.width, h = canvas.height;
      gl.uniform1f(U('ready'), 0);
      gl.uniform2f(U('size'), w, h);
      const br = one(p.brightness / 100 * 0.25), con = Math.max(0.1, 1 + p.contrast / 100 * 0.6), sat = Math.max(0, 1 + p.saturation / 100), gam = Math.max(0.2, 2 ** (-p.gamma / 100));
      gl.uniform4f(U('eq'), br, con, sat, gam);
      gl.uniform4f(U('fast'), ...(con !== 1 || br !== 0 ? eqFast(con, br) : [0, 0]), ...(sat !== 1 ? eqFast(sat, 0) : [-1, 0]));
      gl.uniform3f(U('sh'), one(p.sh_r / 100 + 0.05 * t), one(p.sh_g / 100 - 0.03 * tint), one(p.sh_b / 100 - 0.05 * t));
      gl.uniform3f(U('mid'), one(p.mid_r / 100 + 0.12 * t), one(p.mid_g / 100 - 0.10 * tint), one(p.mid_b / 100 - 0.12 * t));
      gl.uniform3f(U('hi'), one(p.hi_r / 100 + 0.07 * t), one(p.hi_g / 100 - 0.05 * tint), one(p.hi_b / 100 - 0.07 * t));
      gl.uniform1f(U('sharp'), p.sharpness > 0.5 ? lim(p.sharpness / 100 * 1.4, 0, 2) : 0);
      gl.uniform1f(U('vig'), p.vignette > 0.5 ? 0.12 + lim(p.vignette / 100, 0, 1) * 0.75 : 0);
      gl.uniform1f(U('grain'), p.grain > 0.5 ? Math.floor(lim(p.grain, 0, 100) / 100 * 22) / 2 / 219 : 0);
      gl.uniform1f(U('seed'), 1);
      const on = !!(dof && dof.on), sigma = on ? Math.max(1, dof.strength / 100 * 16 * h / 1080) : 0;
      if (on && sigma !== softAt) {
        const c = document.createElement('canvas'); c.width = w; c.height = h;
        const g = c.getContext('2d'); g.filter = `blur(${sigma}px)`; g.drawImage(img, 0, 0); put(1, c); softAt = sigma;
      }
      gl.uniform1f(U('edge'), on ? 1 : 0); gl.uniform1f(U('focus'), on ? 0.20 + 0.65 * dof.focus / 100 : 1);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      return true;
    },
    show(im) {                    // on the same canvas, so the sharpness doesn't change between dragging and letting go
      put(1, im); softAt = -1;
      gl.uniform1f(U('ready'), 1); gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
  };
}
