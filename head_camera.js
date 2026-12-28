// cs-clipper Studio - the camera that is attached to the player's head (original code, written for this project).
//
// A camera path (cinematic.py) only knows what the demo stores: where he stands and where he aims. How his head really moves
// (leaning into the rifle, recoil, peeking, crouching) only exists inside the game, so this script runs there: HLAE loads it
// (mirv_script_load) and asks it for the camera before every frame. It reads a point on the player's head and hangs the camera on it.
//
// recorder.py copies this file next to the recording with the list of shots filled in, and uses these console commands:
//     cs_clipper_cam prep 0     a second before shot 0: find the player and learn how his head point is oriented
//     cs_clipper_cam on 0       shot 0 starts
//     cs_clipper_cam off        back to normal
//     cs_clipper_cam zoom 1.6 0.8 0.18   zoom in to 1.6x for 0.8 seconds, 0.18 of them to get in and 0.18 to get out
//     cs_clipper_cam glow on|off         experiment: force the X-ray outline under the live-player HUD (see moments.py)
//     cs_clipper_cam say ...    print a line into console.log (CS2's own "echo" does not always get there)
// While this script has nothing to say (no player, no head point), the camera path of the same shot stays in charge.
//
// Directions here are Source's: x = forward, y = LEFT, z = up; positive pitch looks DOWN. Quaternions are [w, x, y, z].
{
	const SHOTS = /*SHOTS*/[];

	const ID = 'cs-clipper/head-camera';
	const SAY = '[cs-clipper] head camera: ';
	// Points on the head, best first. Which ones a player model has differs per model and per CS2 update, so all are tried.
	const HEAD_POINTS = ['facemask', 'head', 'eyes', 'head_0', 'eyeball_l', 'eyeball_r', 'eye_l', 'eye_r', 'mouth', 'forward', 'hat', 'helmet', 'neck', 'neck_0',
		'clip_limit']; // the only one found on CS2's agents so far (3.18 test, SWAT agent): 13 units in front of his eyes, at eye height
	const OTHER_POINTS = ['axis_of_intent', 'primary', 'primary_rifle', 'primary_smg', 'c4', 'defusekit', 'look_straight_ahead_stand', 'weapon_hand_r', 'weapon_hand_l'];
	const MAX_FROM_EYES = 26; // units: a point farther from his eyes than this is not on his head
	const MAX_FROM_LEVEL = 10; // ... and neither is one much higher or lower than his eyes (his hands, chest and back are)
	const MAX_SNAP = 40;      // degrees: see learn()
	const BODY_SECONDS = 0.3; // "bob" 1: the camera ignores head movement faster than about this
	const MAX_LEAN = 60;      // degrees: a strong "head motion" never turns the picture upside down

	// ------------------------------------------------------------ small maths helpers
	const RAD = Math.PI / 180;
	const mix = (a, b, t) => a + (b - a) * t;
	const mix3 = (a, b, t) => [mix(a[0], b[0], t), mix(a[1], b[1], t), mix(a[2], b[2], t)];
	const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
	const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
	const len = a => Math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]);
	const mul = (a, b) => [
		a[0] * b[0] - a[1] * b[1] - a[2] * b[2] - a[3] * b[3],
		a[0] * b[1] + a[1] * b[0] + a[2] * b[3] - a[3] * b[2],
		a[0] * b[2] - a[1] * b[3] + a[2] * b[0] + a[3] * b[1],
		a[0] * b[3] + a[1] * b[2] - a[2] * b[1] + a[3] * b[0]
	];
	const inv = q => [q[0], -q[1], -q[2], -q[3]];
	const unit = q => {
		const n = Math.sqrt(q[0] * q[0] + q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
		return n > 1e-6 ? [q[0] / n, q[1] / n, q[2] / n, q[3] / n] : [1, 0, 0, 0];
	};
	const turn = (q, v) => mul(mul(q, [0, v[0], v[1], v[2]]), inv(q)).slice(1);
	const angle = q => (2 * Math.acos(Math.min(1, Math.abs(q[0])))) / RAD;
	const fromAngles = (pitch, yaw, roll) => {
		const p = pitch * RAD / 2, y = yaw * RAD / 2, r = roll * RAD / 2;
		return mul(mul([Math.cos(y), 0, 0, Math.sin(y)], [Math.cos(p), 0, Math.sin(p), 0]), [Math.cos(r), Math.sin(r), 0, 0]);
	};
	const toAngles = q => {
		const f = turn(q, [1, 0, 0]), l = turn(q, [0, 1, 0]), u = turn(q, [0, 0, 1]);
		return [Math.atan2(-f[2], Math.sqrt(f[0] * f[0] + f[1] * f[1])) / RAD, Math.atan2(f[1], f[0]) / RAD, Math.atan2(l[2], u[2]) / RAD];
	};
	// a rotation times a number: 0 = none, 1 = as it is, 2 = twice as strong
	const scale = (q, k) => {
		if (q[0] < 0) q = [-q[0], -q[1], -q[2], -q[3]];
		const s = Math.sqrt(q[1] * q[1] + q[2] * q[2] + q[3] * q[3]);
		if (s < 1e-6) return [1, 0, 0, 0];
		const full = 2 * Math.atan2(s, q[0]);
		const half = (k > 1 ? Math.min(full * k, Math.max(full, MAX_LEAN * RAD)) : full * k) / 2;
		const f = Math.sin(half) / s;
		return [Math.cos(half), q[1] * f, q[2] * f, q[3] * f];
	};
	const slerp = (a, b, t) => mul(a, scale(mul(inv(a), b), t));

	// The 24 ways to lay three axes along x, y and z. A model's head point can use any of them ("forward" may be its z axis).
	const AXES = [];
	for (const p of [0, 90, 180, 270]) for (const y of [0, 90, 180, 270]) for (const r of [0, 90, 180, 270]) {
		const q = fromAngles(p, y, r);
		if (!AXES.some(a => angle(mul(inv(a), q)) < 1)) AXES.push(q);
	}

	// ------------------------------------------------------------ the player
	const HAND = 'weapon_hand_r';
	// HLAE cuts a message after about 250 characters, so a long one is printed in pieces
	const say = text => { for (let i = 0; i < text.length; i += 170) mirv.message(SAY + (i ? '... ' : '') + text.slice(i, i + 170) + '\n'); };
	const vec = v => [v.x, v.y, v.z];
	const quat = q => unit([q.w, q.x, q.y, q.z]);
	const fmt = a => a.map(v => v.toFixed(1)).join(' ');
	const usable = a => a.every(v => Number.isFinite(v));

	function findPlayer(shot) {
		let byName = null;
		for (let i = 1; i <= 64; i++) {
			const e = mirv.getEntityFromIndex(i);
			if (!e || !e.isPlayerController()) continue;
			if (String(e.getSteamId()) === shot.steamid) return e;
			if (!byName && shot.name && (e.getPlayerName() === shot.name || e.getSanitizedPlayerName() === shot.name)) byName = e;
		}
		return byName;
	}

	function pawnOf(controller) {
		if (!controller || !controller.isValid()) return null;
		const h = controller.getPlayerPawnHandle();
		return mirv.isHandleValid(h) ? mirv.getEntityFromIndex(mirv.getHandleEntryIndex(h)) : null;
	}

	function pickPoint(pawn) {
		const eye = pawn.getRenderEyeOrigin(), a = pawn.getRenderEyeAngles(), back = inv(fromAngles(a[0], a[1], 0)), seen = [];
		let best = null;
		for (const name of HEAD_POINTS.concat(OTHER_POINTS)) {
			const at = pawn.getAttachment(name);
			if (!at) continue;
			const off = turn(back, sub(vec(at.position), eye));
			seen.push(`${name} (${fmt(off)})`);
			if (!best && HEAD_POINTS.includes(name) && len(off) < MAX_FROM_EYES && Math.abs(off[2]) < MAX_FROM_LEVEL) best = name;
		}
		return { best, seen };
	}

	// ------------------------------------------------------------ one shot
	let now = null; // the shot being prepared or played

	function begin(no) {
		now = { no, shot: SHOTS[no], on: false, point: null, tried: 0, sum: [0, 0, 0, 0], cost: AXES.map(() => 0), seen: 0, frames: 0, last: null, range: {} };
	}

	/** remembers the smallest and largest value of something during the shot, for the report at the end */
	function note(what, v) {
		const r = now.range[what] || (now.range[what] = [v, v]);
		r[0] = Math.min(r[0], v); r[1] = Math.max(r[1], v);
	}

	/** His aim (from the demo), his eyes, and the head point of this frame; null if he can't be found. */
	function read() {
		if (!now.player || !now.player.isValid()) now.player = findPlayer(now.shot);
		const pawn = pawnOf(now.player);
		if (!pawn) return null;
		if (pawn.getHealth() <= 0) return 'dead';
		if (!now.point) {
			if (now.tried++ % 30) return null;            // look again twice a second or so: his model may still be loading
			const { best, seen } = pickPoint(pawn);
			now.points = seen;
			if (!best) return null;
			now.point = best;
		}
		const at = pawn.getAttachment(now.point), eye = pawn.getRenderEyeOrigin(), a = pawn.getRenderEyeAngles();
		if (!at) return null;
		const head = vec(at.position), raw = quat(at.angles);
		const hand = pawn.getAttachment(HAND);
		if (hand && now.on) note('hand', len(sub(vec(hand.position), head)));
		return usable(head) && usable(raw) && usable(eye) && usable(a) ? { head, raw, eye: Array.from(eye), pitch: a[0], yaw: a[1] } : null;
	}

	/** The head point's own axes are unknown, so compare them with his aim for a moment: of the 24 possible ways round, the one closest to
	 *  "he faces where he aims" is right, and what is left over is his real head pose. If none is close, use the average as "straight". */
	function learn(m) {
		const rel = mul(inv(fromAngles(m.pitch, m.yaw, 0)), m.raw);
		AXES.forEach((a, i) => { now.cost[i] += angle(mul(inv(a), rel)); });
		const s = rel[0] * now.sum[0] + rel[1] * now.sum[1] + rel[2] * now.sum[2] + rel[3] * now.sum[3] < 0 ? -1 : 1;
		now.sum = now.sum.map((v, i) => v + s * rel[i]);
		now.seen++;
	}

	function settle() {
		const i = now.cost.indexOf(Math.min(...now.cost)), mean = unit(now.sum), off = now.cost[i] / now.seen;
		now.snapped = off <= MAX_SNAP;
		now.axes = inv(now.snapped ? AXES[i] : mean);
		say(`shot ${now.no} point ${now.point}, ${now.snapped ? 'axes ' + i : 'averaged'}, head against aim ${fmt(toAngles(mul(mean, inv(AXES[i]))))} (${off.toFixed(1)} deg), learned from ${now.seen} frames`);
		say(`points on this model: ${now.points.join(', ')}`);
	}

	/** The shot's row at progress u (0..1): straight lines between the rows cinematic.py wrote. */
	function rowAt(rows, u) {
		let i = 1;
		while (i < rows.length - 1 && rows[i][0] <= u) i++;
		const a = rows[i - 1], b = rows[i], t = b[0] > a[0] ? Math.min(1, Math.max(0, (u - a[0]) / (b[0] - a[0]))) : 1;
		return a.map((v, k) => mix(v, b[k], t));
	}

	function view(e) {
		if (!now) return;
		const m = read();
		if (!now.on) {
			if (m && m !== 'dead') learn(m);
			return;
		}
		if (now.t0 === undefined) now.t0 = e.curTime;
		if (m === null) { now.missed = (now.missed || 0) + 1; }
		if (m && m !== 'dead') {
			if (!now.axes) { if (!now.seen) learn(m); settle(); }
			now.last = m;
		}
		if (!now.last || !now.axes) return;               // nothing yet: the camera path films
		const s = now.last, dt = now.time === undefined ? 0 : e.curTime - now.time, fresh = !now.body || dt < 0 || dt > 0.5;
		now.time = e.curTime;
		const [u, x, y, z, pitch, yaw, roll, fov, follow, motion, bob, lean] = rowAt(now.shot.rows, (e.curTime - now.t0) / now.shot.seconds);

		// 1. which way the camera's frame points: his aim (as much of it as wanted) plus what his head does on top of it (as strong as wanted)
		const prev = now.yaw === undefined ? now.shot.yaw : now.yaw;
		now.yaw = prev + (((s.yaw - prev + 180) % 360) + 360) % 360 - 180;       // no jumps from 359 to 1
		const pose = mul(inv(fromAngles(s.pitch, s.yaw, 0)), mul(s.raw, now.axes));
		let frame = mul(fromAngles(s.pitch * follow, mix(now.shot.yaw, now.yaw, follow), 0), scale(pose, motion));

		// 2. where it hangs: on the head, or on his body with the head free to bob around in the picture
		const neck = sub(s.head, s.eye);
		now.body = fresh ? neck : mix3(now.body, neck, 1 - Math.exp(-dt / BODY_SECONDS));
		let base = add(s.eye, mix3(neck, now.body, bob));

		// 3. looseness: the camera trails behind a little
		if (now.shot.loose > 0 && !fresh) {
			const k = 1 - Math.exp(-dt / now.shot.loose);
			frame = slerp(now.frame, frame, k);
			base = mix3(now.base, base, k);
		}
		now.frame = frame; now.base = base;

		const cam = add(base, turn(frame, [x, y, z]));
		const look = toAngles(mul(frame, fromAngles(pitch, yaw, roll + (now.snapped ? 0 : lean))));
		if (!usable(cam) || !usable(look)) return;
		now.frames++;
		toAngles(pose).forEach((v, i) => note(['pitch', 'yaw', 'lean'][i], v));
		return { x: cam[0], y: cam[1], z: cam[2], rX: look[0], rY: look[1], rZ: look[2], fov };
	}

	// ------------------------------------------------------------ zoom (works in his eyes and in every shot)
	let zoom = null;
	const ease = t => { t = Math.min(1, Math.max(0, t)); return t * t * (3 - 2 * t); };

	function zoomed(e, seen) {
		if (zoom.t0 === undefined) zoom.t0 = e.curTime;
		const t = e.curTime - zoom.t0;
		if (t < 0 || t >= zoom.seconds) { zoom = null; return seen; }
		const much = mix(1, zoom.amount, Math.min(ease(t / zoom.ease), ease((zoom.seconds - t) / zoom.ease)));
		const from = seen && seen.fov ? seen.fov : e.currentView.fov;      // also right while he is scoped in
		return { ...(seen || {}), fov: 2 * Math.atan(Math.tan(from * RAD / 2) / much) / RAD };
	}

	// ------------------------------------------------------------ X-ray outline under the live-player HUD (experiment)
	let glowing = null;
	function glow(on) {
		if (!on) { (glowing || []).forEach(h => mirv.exec(`mirv_glow entities remove ${h}`)); glowing = null; return; }
		glowing = glowing || [];
		for (let i = 1; i <= 64; i++) {
			const e = mirv.getEntityFromIndex(i);
			if (!e || !e.isPlayerController()) continue;
			const h = e.getPlayerPawnHandle();
			if (!mirv.isHandleValid(h) || glowing.includes(h)) continue;
			glowing.push(h);
			mirv.exec(`mirv_glow entities set ${h} 1`);
		}
		say(`forced the outline on ${glowing.length} players`);
	}

	function finish() {
		if (now && now.on) {
			if (now.frames) {
				say(`shot ${now.no} OK, ${now.frames} frames${now.missed ? ', ' + now.missed + ' without him' : ''}`);
				// if "hand" hardly changes, the point hangs on his weapon hand and not on his head
				say(`shot ${now.no} moved against his aim: ${Object.keys(now.range).map(k => k + ' ' + fmt(now.range[k])).join(', ')}`);
			} else say(`shot ${now.no} FAILED, ${!now.player ? 'player not found' : 'no head point'}; points on this model: ${(now.points || []).join(', ') || 'none'}`);
		}
		now = null;
	}

	// ------------------------------------------------------------ hook it up (loading the file twice replaces the first one)
	if (globalThis[ID]) globalThis[ID].unregister();
	mirv.events.cViewRenderSetupView.off(ID);
	const command = new AdvancedfxConCommand(args => {
		const what = args.argC() > 1 ? args.argV(1) : '', no = args.argC() > 2 ? parseInt(args.argV(2), 10) : -1;
		if (what === 'off') { finish(); return; }
		if (what === 'zoom') { zoom = { amount: parseFloat(args.argV(2)) || 1, seconds: parseFloat(args.argV(3)) || 1, ease: parseFloat(args.argV(4)) || 0.18 }; return; }
		if (what === 'glow') { glow(args.argC() > 2 && args.argV(2) === 'on'); return; }
		if (what === 'say') {
			const words = [];
			for (let i = 2; i < args.argC(); i++) words.push(args.argV(i));
			mirv.message(words.join(' ') + '\n');
			return;
		}
		if ((what !== 'prep' && what !== 'on') || !SHOTS[no]) { mirv.message('cs_clipper_cam prep <shot> | on <shot> | off\n'); return; }
		if (!now || now.no !== no || now.on) begin(no);
		now.on = what === 'on';
	});
	command.register('cs_clipper_cam', 'cs-clipper: camera attached to the player\'s head');
	globalThis[ID] = command;
	mirv.events.cViewRenderSetupView.on(ID, e => {
		try {
			const seen = view(e);
			return zoom ? zoomed(e, seen) : seen;
		} catch (error) {                                  // never spoil a recording: say it once and let the camera path film
			say(`FAILED, ${error}`);
			now = zoom = null;
		}
	});
	say(`ready, ${SHOTS.length} shot(s)`);
}
