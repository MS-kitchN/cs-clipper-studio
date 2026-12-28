// Runs head_camera.js against a stand-in for HLAE's script interface (used by test_cinematic.py).
//     node head_camera_mock.js <script> <scenario json>
// Prints {frames: [...what the script returned...], truth: [...where the head really was...], log: "..."}.
const fs = require('fs'), vm = require('vm');
const S = JSON.parse(process.argv[3]);
const R = Math.PI / 180;
const mul = (a, b) => [a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3], a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
  a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1], a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0]];
const q = (p, y, r) => mul(mul([Math.cos(y * R / 2), 0, 0, Math.sin(y * R / 2)], [Math.cos(p * R / 2), 0, Math.sin(p * R / 2), 0]), [Math.cos(r * R / 2), Math.sin(r * R / 2), 0, 0]);
const wrap = a => ((a + 180) % 360 + 360) % 360 - 180;

let t = 0, log = '', listener = null, command = null;
// the player: runs, turns, crouches, leans into his rifle, one shot of recoil at t = 1.5
function state(t) {
  const pitch = 5 + 6 * Math.sin(t * 2), yaw = S.yaw0 + S.turn * Math.sin(t * 1.3), duck = t > 2 && t < 2.5 ? 18 : 0;
  const kick = t > 1.5 ? 8 * Math.exp(-(t - 1.5) * 8) : 0;
  const eye = [1000 + 200 * t, 500 + 30 * Math.sin(t * 5), 64 - duck];
  const head = [pitch + 3 - kick, yaw + 4 + kick / 2, S.lean + 3 * Math.sin(t * 6)];
  const f = [Math.cos(yaw * R), Math.sin(yaw * R)];
  return { pitch, yaw, eye, head, at: [eye[0] + 7 * f[0], eye[1] + 7 * f[1], eye[2] - 3 + 2 * Math.sin(t * 9)] };
}
const pawn = {
  isValid: () => true, isPlayerController: () => false, getHealth: () => (S.dies && t > S.dies ? 0 : 100),
  getRenderEyeOrigin: () => state(t).eye, getRenderEyeAngles: () => [state(t).pitch, wrap(state(t).yaw), 0],
  getAttachment: name => {
    if (S.points.includes(name)) { const s = state(t), h = mul(q(...s.head), q(...S.axes)); return { position: { x: s.at[0], y: s.at[1], z: s.at[2] }, angles: { w: h[0], x: h[1], y: h[2], z: h[3] } }; }
    if (name === 'weapon_hand_r') { const s = state(t); return { position: { x: s.eye[0] + 5 * Math.sin(t * 3), y: s.eye[1], z: s.eye[2] - 17 }, angles: { w: 1, x: 0, y: 0, z: 0 } }; }
    return null;
  }
};
const other = { isValid: () => true, isPlayerController: () => true, getSteamId: () => 0n, getPlayerName: () => 'x', getSanitizedPlayerName: () => 'x', getPlayerPawnHandle: () => 999 };
const him = { ...other, getSteamId: () => BigInt(S.steamid), getPlayerPawnHandle: () => 80 };
const entities = { 1: other, 5: him, 80: pawn };
const mirv = {
  exec: s => { log += 'EXEC ' + s + '\n'; }, message: s => { log += s.slice(0, 250); }, isHandleValid: h => h !== 0xffffffff, getHandleEntryIndex: h => h, getEntityFromIndex: i => entities[i] || null,
  events: { cViewRenderSetupView: { on: (id, f) => { listener = f; }, off: () => { listener = null; } } }
};
class AdvancedfxConCommand { constructor(f) { this.f = f; } register() { command = this.f; } unregister() { command = null; } }
const run = (...a) => command({ argC: () => a.length + 1, argV: i => ['cs_clipper_cam', ...a][i] });
vm.runInNewContext(fs.readFileSync(process.argv[2], 'utf8'), { mirv, AdvancedfxConCommand });

const frames = [], truth = [], FPS = 120, start = S.prep ? -1 : 0;
if (S.glow) { run('glow', 'on'); run('glow', 'off'); }
if (S.prep) run('prep', '0');
for (let i = start * FPS; i <= S.seconds * FPS; i++) {
  t = i / FPS;
  if (i === 0) run('on', '0');
  if (S.zoom && i === FPS) run('zoom', ...S.zoom);
  const r = listener({ curTime: 1000 + t, currentView: { fov: 90 } });
  if (i >= 0) { frames.push(r || null); const s = state(t); truth.push({ t, ...s }); }
}
run('off');
run('say', '[cs-clipper]', 'camera', 'clock');
const after = listener({ curTime: 2000 });
console.log(JSON.stringify({ frames, truth, log, after: after || null }));
