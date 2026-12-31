// OWO, the pilot edition: the same OWO and biplane as the Android app (Pilot.kt), drawn on a canvas.
// Goggles, red scarf, little orange biplane. Every 8-15 s an act: skywriting (OWO or a heart), loop-de-loop,
// barrel roll, supply drop (a crate lands on a phone card: click it), banner tow, refuelling stop on a
// phone card (hops out, wipes his goggles), and at night: nav lights, then a nap on a cloud.
// Click him: a loop. Drag him: you fly the plane. While files move he carries a crate; when they land: a victory roll.
(() => {
  const cv = document.createElement('canvas'); cv.id = 'pilot'; document.body.appendChild(cv);
  const g = cv.getContext('2d');
  const u = 1.5, k = 1.32, PI = Math.PI;
  const moving = !matchMedia('(prefers-reduced-motion: reduce)').matches;
  const NAVY = '#14324A', WHITE = '#FFFFFF', INK2 = '#4A6275', RUST = '#C2410C', SKYMID = '#BFE3F7', ORANGE = '#FF8A4C', SKY = '#7cc4f0', CRATE = '#D9A15B', CRATELINE = '#B97E3C';
  const rnd = a => a[Math.floor(Math.random() * a.length)];
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const hypot = Math.hypot, sin = Math.sin, cos = Math.cos, abs = Math.abs, atan2 = Math.atan2;

  // OWO's lines (data jokes only where data is costly, guessed from the time zone)
  const tz = (Intl.DateTimeFormat().resolvedOptions().timeZone || '');
  const costly = window.owoCostly = /^Africa\//.test(tz) || /^Asia\/(Kolkata|Calcutta|Karachi|Dhaka|Kathmandu|Colombo|Manila|Jakarta|Yangon|Phnom_Penh|Vientiane|Ho_Chi_Minh|Saigon|Aden)$/.test(tz);
  const L = {
    tap: () => rnd(['Wheee!', 'Loop-de-loop!', 'Captain OWO, at your service.', 'Fasten your seatbelt.', 'Next stop: your phone.', costly ? 'Flying on zero data.' : 'No cloud needed. I AM the cloud.']),
    crate: () => rnd(['Special delivery!', 'Signed, sealed, dropped.', 'Tell a friend: no app? Just scan.', 'Air mail, OWO style.', costly ? 'Zero MB were harmed.' : 'Faster than the cloud.']),
    banner: () => costly ? rnd(['ZERO DATA, ALL VIBES', 'DROP IT LIKE IT\'S FREE']) : rnd(['NO CLOUD. NO WAIT.', 'DROP IT TO A FRIEND']),
    whoa: () => rnd(['Whoa!', 'Easy, easy!', 'I\'m the pilot here!', 'Okay, you fly.']),
    wake: () => rnd(['Huh? I\'m up!', 'Was I snoring?', 'Ready for take-off!']),
    landed: () => rnd(['Touchdown!', 'All landed!', 'Smooth delivery!']),
  };

  let W = 0, H = 0;
  function resize() { const d = devicePixelRatio || 1; W = document.documentElement.clientWidth; H = innerHeight; cv.width = W * d; cv.height = H * d; cv.style.width = W + 'px'; cv.style.height = H + 'px'; g.setTransform(d, 0, 0, d, 0, 0); }
  addEventListener('resize', resize); resize();

  // where he flies, and the two things he can land on: [first device on the radar (or this computer), the "any device" card]
  const R = (l, t, r, b) => ({ l, t, r, b, get w() { return this.r - this.l; }, get h() { return this.b - this.t; }, get cx() { return (this.l + this.r) / 2; }, get cy() { return (this.t + this.b) / 2; } });
  // the sky above the radar, like the sky box on the phone's Home screen
  const stage = () => { const ph = document.getElementById('phones'); const b = ph ? ph.getBoundingClientRect().top - 6 : H * 0.4; return R(10, 10, W - 10, Math.max(160, b)); };
  const rectOf = el => { if (!el) return null; const b = el.getBoundingClientRect(); return b.width > 20 ? R(b.left, b.top, b.right, b.bottom) : null; };
  function pads() {
    const a = rectOf(document.querySelector('.blip .disc') || document.getElementById('mid')); if (!a) return [];
    const b = rectOf(document.getElementById('anyBtn')) || rectOf(document.getElementById('shareStrip'));
    return b ? [a, b] : [a];
  }

  // ---- the plane ----
  let x = -1, y = 0, a = 0, face = 1, sp = 0, spin = 0, tx = 0, ty = 0, mode = 'cruise', roll = -1, loopLeft = 0, lockFace = false;
  let t = 0, last = 0, modeT = 0, nextAct = 7;
  window.owoWhere = () => ({ x, y, r: 44 * u });   // where OWO is now (the tour points at him)
  let bank = 0, prevA = 0, z = 0, zTo = 0, farIn = 9, cloudDrift = 0;
  let throttle = 0.65, throttleTo = 0.65, throttleIn = 3, night = false;
  const puffs = [], bits = [];
  let puffEvery = 0, writePts = [], writeI = 0, lastPx = 0, lastPy = 0;
  let crate = null, crateLanded = -1, bannerText = '', landFrom = [0, 0], landTo = [0, 0];
  let speech = '', speechT = -1, carrying = false, carrySpeed = 0.5;
  let dragging = false, pressed = false, downX = 0, downY = 0, lastFx = 0, lastFy = 0, napCloud = [0, 0];
  const dark = () => document.documentElement.classList.contains('night');

  function victory() {
    if (!moving) return;
    if (mode !== 'cruise') toCruise();
    roll = 0; say(L.landed());
    const cs = [ORANGE, SKY, '#E5484D', '#FFD166'];
    for (let b = 0; b < 3; b++) setTimeout(() => burst(x + (Math.random() - 0.5) * 80 * u, y - 30 * u - Math.random() * 20 * u, rnd(cs)), b * 260);
  }
  function say(s) { if (s) { speech = s; speechT = 0; } }

  // files: carry a crate while they move, victory roll when a whole drop has landed (never for half of one)
  let okSeen = -1, watchIn = 0, way = null, seen = 0; const photo = new Image();
  const wayW = st => Math.min(st.w - 70 * u, W >= 1180 ? 860 * u : 560 * u), wayX = (st, f) => st.cx + (f - 0.5) * wayW(st), wayY = (st, f) => { const t0 = 74, hh = st.b - t0; return t0 + Math.max(16 * u, hh - 42 * u) - sin(f * PI) * Math.max(14 * u, hh * 0.5); };      // the title keeps its place, the names stay above the radar
  function drawWay(st) {
    for (let i = 1; i < 30; i++) { const f = i / 30; if (f < 0.07 || f > 0.93) continue; const on = f <= 0.07 + seen * 0.86;
      g.globalAlpha = on ? 1 : 0.35; g.fillStyle = on ? ORANGE : dark() ? '#eef2ff' : NAVY; circle(wayX(st, f), wayY(st, f), (on ? 2.4 : 1.8) * u); g.fill(); }
    g.globalAlpha = 1;
    for (const end of [0, 1]) { const cx = wayX(st, end), cy = wayY(st, 0), pc = way.mine === end, hw = (pc ? 17 : 9) * u, hh = (pc ? 11 : 15) * u, full = end ? seen : 1 - seen;
      g.fillStyle = NAVY; rr(cx - hw, cy - hh, cx + hw, cy + hh, 4 * u); g.fill(); g.fillStyle = WHITE; rr(cx - hw + 2 * u, cy - hh + 2 * u, cx + hw - 2 * u, cy + hh - 2 * u, 2.5 * u); g.fill();
      if (full > 0.01) { const h = (2 * hh - 4 * u) * full; g.fillStyle = end ? ORANGE : SKY; rr(cx - hw + 2 * u, cy + hh - 2 * u - h, cx + hw - 2 * u, cy + hh - 2 * u, 2 * u); g.fill(); }
      if (pc) { g.fillStyle = NAVY; rr(cx - hw - 4 * u, cy + hh, cx + hw + 4 * u, cy + hh + 3 * u, 1.5 * u); g.fill(); }
      g.font = `600 ${12 * u}px Fredoka, sans-serif`; g.textAlign = 'center'; g.fillStyle = dark() ? '#eef2ff' : NAVY; let s = end ? way.to : way.from; if (s.length > 20) s = s.slice(0, 19) + '…';
      const w = g.measureText(s).width / 2; g.fillText(s, clamp(cx, st.l + w, st.r - w), cy + 29 * u); }
  }
  function watchFiles(dt) {
    watchIn -= dt; if (watchIn > 0) return; watchIn = 0.4;
    const s = window.owoState && window.owoState();
    if (!s) return;
    carrying = !!s.moving;
    // the sky is the trip itself: from the sending end to the catching end, and he is as far as the files are
    const go = carrying && s.xfers.find(q => q.state === 'go');
    if (go) { const part = clamp(s.part || 0, 0, 1); if (!way || part < way.part - 0.3) seen = part; way = { part, stuck: s.left === 'Not moving…', from: go.in ? go.peer : 'This computer', to: go.in ? 'This computer' : go.peer, mine: go.in ? 1 : 0, src: window.owoPic && window.owoPic() }; if (way.src && photo.src !== way.src) photo.src = way.src; }
    else way = null;
    const ok = s.wins;
    if (okSeen >= 0 && ok > okSeen) victory();
    okSeen = ok;
  }

  // ------------------------------------------------------------------ the clock
  function frame(now) {
    const dt = last === 0 ? 0 : Math.min(0.05, (now - last) / 1000);
    last = now; t += dt;
    const st = stage();
    if (x < 0) place(st);
    if (moving) { watchFiles(dt); step(dt, st); }
    g.clearRect(0, 0, W, H);
    drawWorld();
    if (moving) requestAnimationFrame(frame);
  }
  function place(st) {
    x = st.l + st.w * (moving ? 0.3 : 0.5); y = st.t + st.h * 0.45; a = 0; sp = 78 * u;
    const hr = new Date().getHours(); night = hr >= 19 || hr < 6;
    pickWaypoint(st);
  }
  function pickWaypoint(st) {
    const m = 34 * u; let nx = 0;
    for (let i = 0; i < 6; i++) { nx = st.l + m + Math.random() * Math.max(1, st.w - 2 * m); if (abs(nx - x) > st.w * 0.35) break; }
    tx = nx; ty = st.t + m * 0.8 + Math.random() * Math.max(1, st.h - 1.8 * m);
  }

  function step(dt, st) {
    modeT += dt;
    if (way) seen += (way.part - seen) * Math.min(1, dt * 1.6);
    if (mode === 'cruise' && way && !dragging) { mode = 'route'; modeT = 0; roll = -1; } else if (mode === 'route' && !way) toCruise();
    if (dt > 0) {
      let w = a - prevA; while (w > PI) w -= 2 * PI; while (w < -PI) w += 2 * PI;
      const want = (mode === 'cruise' || mode === 'banner' || mode === 'path' || mode === 'drag') ? clamp(w / dt / 2.2, -1, 1) * face : 0;
      bank += (want - bank) * Math.min(1, dt * 4);
    }
    prevA = a; cloudDrift += dt;
    // now and then he flies off into the distance, passing behind his clouds, then comes back
    farIn -= dt;
    if (farIn <= 0) { if (zTo > 0) { zTo = 0; farIn = 10 + Math.random() * 10; } else if (mode === 'cruise' && !carrying) { zTo = 0.6; farIn = 5; const c = rnd(fgClouds(st)); ty = c[1]; tx = c[0]; } else farIn = 3; }
    if (mode !== 'cruise') zTo = 0;
    z += (zTo - z) * Math.min(1, dt * 1.2);
    spin += dt * ((mode === 'out' || mode === 'nap') ? 4 : 22 + 30 * clamp(sp / (78 * u), 0, 1.4));
    switch (mode) {
      case 'route': {      // swaying a little where the files are; going round and round while nothing moves
        const f = 0.07 + seen * 0.86, st2 = way.stuck, gx = wayX(st, f) + (st2 ? cos(t * 1.7) * 30 * u : sin(t * 0.8) * 7 * u), gy = wayY(st, f) - 12 * u + (st2 ? sin(t * 1.7) * 15 * u : sin(t * 1.3) * 4 * u);
        const ox = x, oy = y, q = Math.min(1, dt * (st2 ? 4 : 2.2)); x += (gx - x) * q; y += (gy - y) * q;
        if (dt > 0) { sp += (Math.max(hypot(x - ox, y - oy) / dt, 60 * u) - sp) * Math.min(1, dt * 3);
          a = turnTo(a, st2 || hypot(gx - x, gy - y) > 14 * u ? atan2(y - oy, x - ox) : -cos(f * PI) * 0.22 + sin(t * 1.3) * 0.06, 3.2 * dt); face = cos(a) >= 0 ? 1 : -1; }
        break;
      }
      case 'cruise': case 'banner': {
        throttleIn -= dt;
        if (throttleIn <= 0) { throttleIn = 4 + Math.random() * 5; throttleTo = rnd([0.42, 0.42, 0.65, 0.65, 1]); }
        throttle += (throttleTo - throttle) * Math.min(1, dt * 0.8);
        const base = 78 * u * (carrying ? 1.2 + carrySpeed * 0.5 : mode === 'banner' ? 0.5 : throttle);
        sp += (base - sp) * Math.min(1, dt * 2);
        if (mode === 'banner') {
          a = turnTo(a, face > 0 ? 0 : PI, 2.5 * dt);
          if ((face > 0 && x > st.r - 30 * u) || (face < 0 && x < st.l + 30 * u)) { mode = 'cruise'; pickWaypoint(st); }
        } else {
          if (hypot(tx - x, ty - y) < 22 * u || tx < st.l || tx > st.r || ty < st.t || ty > st.b) pickWaypoint(st);
          const lost = y < st.t - 20 * u || y > st.b + 20 * u || x < st.l - 40 * u || x > st.r + 40 * u;
          let pitch = atan2(ty - y, abs(tx - x)); if (!lost) pitch = clamp(pitch, -0.42, 0.42);
          a = turnTo(a, tx >= x ? pitch : PI - pitch, 2.1 * dt);
        }
        move(dt);
        if (!carrying && !dragging) actClock(dt, st);
        break;
      }
      case 'loop':
        a -= face * (2 * PI / 1.5) * dt; loopLeft -= (2 * PI / 1.5) * dt; move(dt);
        if (loopLeft <= 0) toCruise();
        break;
      case 'path': {
        const p0 = writePts[writeI]; if (!p0) { toCruise(); return; }
        if (writeI === 0) {                       // fly to the start of the writing
          sp = 92 * u; a = turnTo(a, atan2(p0[1] - y, p0[0] - x), 4 * dt); move(dt);
          if (hypot(p0[0] - x, p0[1] - y) < 10 * u || modeT > 6) { writeI = 1; x = p0[0]; y = p0[1]; }
        } else {                                  // trace the letters exactly, smoke at an even spacing
          let go = 95 * u * dt;
          while (go > 0) {
            const q = writePts[writeI]; if (!q) break;
            const d = hypot(q[0] - x, q[1] - y);
            if (d <= go) { x = q[0]; y = q[1]; go -= d; writeI++; } else { x += (q[0] - x) / d * go; y += (q[1] - y) / d * go; go = 0; }
            a = turnTo(a, d > 0.5 ? atan2(q[1] - y, q[0] - x) : a, 9 * dt);
            if (q[2]) { if (hypot(x - lastPx, y - lastPy) > 2.6 * u) { puffs.push(puff(x, y, 2.6 * u, 5.5, WHITE, 0.95, 0, 0, 0.12)); lastPx = x; lastPy = y; } }
            else { lastPx = x; lastPy = y; }
          }
          if (writeI >= writePts.length) toCruise();
        }
        if (modeT > 20) toCruise();
        break;
      }
      case 'land': {
        const f = Math.min(1, modeT / 1.8), e = 1 - (1 - f) * (1 - f);
        const pad = pads()[1];
        if (pad) landTo = [pad.l + pad.w * 0.42, pad.t - 10 * u * k];
        x = landFrom[0] + (landTo[0] - landFrom[0]) * e; y = landFrom[1] + (landTo[1] - landFrom[1]) * e;
        face = 1; a = -0.12 * (1 - f); sp = 60 * u * (1 - f);
        if (f >= 1) { mode = 'out'; modeT = 0; sp = 0; a = 0; }
        break;
      }
      case 'out': {
        const pad = pads()[1]; if (pad) { y = pad.t - 10 * u * k; x = pad.l + pad.w * 0.42; }
        if (modeT >= 1.6 && modeT <= 1.7 && !bits.some(b => b.glyph === '✦')) for (let i = 0; i < 3; i++) bits.push(bit(x + 30 * u + Math.random() * 10 * u, y - 18 * u, '✦', '#FFD166', 0.9));
        if (modeT > 3.4) { mode = 'takeoff'; modeT = 0; }
        break;
      }
      case 'takeoff':
        sp = Math.min(95 * u, sp + 140 * u * dt); face = 1;
        a = modeT < 0.5 ? 0 : turnTo(a, -0.55, 1.5 * dt);
        move(dt);
        if (modeT > 1.8) { toCruise(); tx = st.r - 40 * u; ty = st.t + st.h * 0.4; }
        break;
      case 'nap':
        x = napCloud[0]; y = napCloud[1] - 9 * u; a = 0; sp = 0;
        if (Math.floor(t * 10) % 14 === 0 && bits.filter(b => b.glyph === 'z').length < 3 && Math.random() < 1 / 8) bits.push(bit(x - 10 * u, y - 18 * u, 'z', dark() ? '#eef2ff' : NAVY, 1.8));
        if (modeT > 12) { mode = 'takeoff'; modeT = 0; sp = 20 * u; }
        break;
      case 'drag': spin += dt * 30; break;
    }
    if (roll >= 0) { roll += dt / 0.9; if (roll >= 1) roll = -1; }
    if (!lockFace && mode !== 'land' && mode !== 'out' && mode !== 'nap') { const cx = cos(a); if (abs(cx) > 0.05) face = cx > 0 ? 1 : -1; }
    // trail
    if (mode === 'cruise' || mode === 'banner' || mode === 'takeoff' || mode === 'loop' || mode === 'route') {
      puffEvery -= dt;
      if (puffEvery <= 0) {
        puffEvery = carrying ? 0.03 : sp < 45 * u ? 0.18 : 0.09;
        const life = carrying ? 0.7 + carrySpeed * 1.4 : 0.6;
        puffs.push(puff(x - cos(a) * 24 * u * k, y - sin(a) * 24 * u * k, (carrying ? 2.6 : 1.8) * u, life, WHITE, 0.6));
      }
    }
    // crate on its parachute
    if (crate) {
      if (crateLanded < 0) {
        const pad = pads()[0] || R(st.cx - 60 * u, st.b - 2 * u, st.cx + 60 * u, st.b);
        crate.x += sin(t * 2.4) * 10 * u * dt; crate.y += 40 * u * dt;
        if (crate.y + crate.h >= pad.t) { crate.y = pad.t - crate.h; crateLanded = 0; }
      } else {
        const pad = pads()[0]; if (pad) crate.y = pad.t - crate.h;
        crateLanded += dt; if (crateLanded > 9) crate = null;
      }
    }
    for (const p of puffs) { p.age += dt; p.x += p.vx * dt; p.y += p.vy * dt; }
    for (let i = puffs.length - 1; i >= 0; i--) if (puffs[i].age >= puffs[i].life) puffs.splice(i, 1);
    if (puffs.length > 900) puffs.splice(0, puffs.length - 900);
    for (const b of bits) { b.age += dt; b.y -= 14 * u * dt; }
    for (let i = bits.length - 1; i >= 0; i--) if (bits[i].age >= bits[i].life) bits.splice(i, 1);
    if (speechT >= 0) { speechT += dt; if (speechT > 2.6 + speech.length * 0.05) speechT = -1; }
  }
  const puff = (x, y, r, life, color, alpha = 1, vx = 0, vy = 0, grow = 0.6) => ({ x, y, r, life, color, alpha, vx, vy, grow, age: 0 });
  const bit = (x, y, glyph, color, life) => ({ x, y, glyph, color, life, age: 0 });

  function move(dt) { const f = 1 - 0.35 * z; x += cos(a) * sp * f * dt; y += sin(a) * sp * f * dt; }
  /** his own two clouds (centre x, y, half-width), drifting slowly through the stage */
  function fgClouds(st) {
    return [[0.18, 0.36], [0.68, 0.72]].map(([fx, fy], i) => {
      const span = st.w + 120 * u;
      const cx = st.l - 60 * u + ((fx * span + cloudDrift * (5 + i * 2) * u) % span);
      return [cx, st.t + st.h * fy, (i === 0 ? 34 : 42) * u];
    });
  }
  function turnTo(from, to, max) { let d = to - from; while (d > PI) d -= 2 * PI; while (d < -PI) d += 2 * PI; return from + clamp(d, -max, max); }
  function toCruise() { mode = 'cruise'; modeT = 0; lockFace = false; pickWaypoint(stage()); }

  // ------------------------------------------------------------------ acts
  function actClock(dt, st) {
    nextAct -= dt; if (nextAct > 0) return;
    nextAct = 8 + Math.random() * 7;
    const acts = ['write', 'loop', 'roll', 'drop', 'banner'];
    if (pads().length >= 2) acts.push('refuel');
    if (night) acts.push('nap', 'nap');
    const pick = window.owoDemo ? (nextAct = 3.5, ['write', 'banner', 'drop', 'loop', 'roll', 'refuel', 'nap'][(window.owoDemoI = (window.owoDemoI || 0) + 1) % 7]) : rnd(acts);
    switch (pick) {
      case 'write': startWrite(st); break;
      case 'loop': startLoop(st); break;
      case 'roll': roll = 0; break;
      case 'drop': if (!crate) startDrop(); break;
      case 'banner': mode = 'banner'; modeT = 0; bannerText = L.banner(); face = x < st.cx ? 1 : -1; lockFace = true; break;
      case 'refuel': if (pads().length >= 2) { mode = 'land'; modeT = 0; landFrom = [x, y]; face = 1; } break;
      case 'nap': mode = 'nap'; modeT = 0; face = 1; lockFace = false; napCloud = [st.r - 70 * u, st.t + st.h * 0.6]; break;
    }
  }
  function startLoop(st) {
    if (y - 50 * u < st.t) { roll = 0; return; }
    mode = 'loop'; modeT = 0; loopLeft = 2 * PI; lockFace = true;
  }
  function startDrop() {
    // he flies over the first device (or the middle) and lets a crate go
    const pad = pads()[0];
    const dropX = pad ? pad.cx : stage().cx;
    tx = dropX; ty = stage().t + stage().h * 0.35;
    const tryDrop = () => {
      if (mode !== 'cruise') return;
      if (abs(x - dropX) < 30 * u) { crate = { x: x - 8 * u, y: y + 8 * u, w: 16 * u, h: 14 * u }; crateLanded = -1; }
      else if (!crate) { tx = dropX; setTimeout(tryDrop, 120); }
    };
    setTimeout(tryDrop, 200);
  }
  function startWrite(st) {
    const w = Math.min(st.w * 0.62, 190 * u), h = Math.min(st.h * 0.32, 44 * u);
    const left = st.cx - w / 2, top = st.t + st.h * 0.12;
    const pts = [];
    if (Math.random() < 1 / 3) {               // a heart
      const cx = st.cx, cy = top + h * 0.55, s = h / 30;
      pts.push([cx, cy - 5 * s, false]);
      for (let i = 0; i <= 44; i++) { const tt = i / 44 * 2 * PI; const hx = 16 * sin(tt) ** 3; const hy = -(13 * cos(tt) - 5 * cos(2 * tt) - 2 * cos(3 * tt) - cos(4 * tt)); pts.push([cx + hx * s, cy + hy * s, true]); }
    } else {                                    // O W O
      const lw = w / 3.6;
      const o = cx => { pts.push([cx, top, false]); for (let i = 0; i <= 40; i++) { const tt = i / 40 * 2 * PI; pts.push([cx - sin(tt) * lw * 0.42, top + h / 2 - cos(tt) * h / 2, true]); } };
      o(left + lw * 0.5);
      const wx = left + lw * 1.3;
      pts.push([wx, top, false]);
      for (const [fx, fy] of [[0.25, 1], [0.5, 0.35], [0.75, 1], [1, 0]]) pts.push([wx + fx * lw, top + fy * h, true]);
      o(left + w - lw * 0.5);
    }
    writePts = pts; writeI = 0; mode = 'path'; modeT = 0;
  }
  function burst(bx, by, color) { for (let i = 0; i < 16; i++) { const an = i / 16 * 2 * PI; puffs.push(puff(bx, by, 3 * u, 1.1, color, 1, cos(an) * 60 * u, sin(an) * 60 * u)); } }

  // ------------------------------------------------------------------ mouse (he sits above the page, so only grab clicks that hit him)
  const crateHit = (ex, ey) => crate && crateLanded >= 0 && ex > crate.x - 16 * u && ex < crate.x + crate.w + 16 * u && ey > crate.y - 16 * u && ey < crate.y + crate.h + 16 * u;
  const planeHit = (ex, ey) => hypot(ex - x, ey - y) <= 34 * u;
  addEventListener('mousedown', e => {
    if (!moving || e.button !== 0 || document.getElementById('ask')?.classList.contains('on')) return;
    if (crateHit(e.clientX, e.clientY)) {
      burst(crate.x + crate.w / 2, crate.y + crate.h / 2, CRATE); bits.push(bit(crate.x + crate.w / 2, crate.y - 10 * u, L.crate(), NAVY, 2.6)); crate = null;
      e.stopPropagation(); e.preventDefault(); return;
    }
    if (!planeHit(e.clientX, e.clientY)) return;
    pressed = true; downX = lastFx = e.clientX; downY = lastFy = e.clientY;
    e.stopPropagation(); e.preventDefault();
  }, true);
  addEventListener('click', e => { if (swallowClick) { swallowClick = false; e.stopPropagation(); e.preventDefault(); } }, true);
  let swallowClick = false;
  addEventListener('mousemove', e => {
    if (!pressed) { document.documentElement.style.cursor = (planeHit(e.clientX, e.clientY) || crateHit(e.clientX, e.clientY)) ? 'grab' : ''; return; }
    if (!dragging && hypot(e.clientX - downX, e.clientY - downY) > 10 * u) { dragging = true; mode = 'drag'; lockFace = false; roll = -1; document.documentElement.style.cursor = 'grabbing'; }
    if (dragging) {
      const vx = e.clientX - lastFx, vy = e.clientY - lastFy;
      if (hypot(vx, vy) > 1.5 * u) a = turnTo(a, atan2(vy, vx), 0.5);
      x = e.clientX; y = e.clientY; lastFx = e.clientX; lastFy = e.clientY;
    }
  }, true);
  addEventListener('mouseup', () => {
    if (!pressed) return;
    swallowClick = true; setTimeout(() => swallowClick = false, 50);
    if (dragging) { dragging = false; mode = 'cruise'; modeT = 0; sp = 90 * u; a = face > 0 ? -0.6 : PI + 0.6; say(L.whoa()); pickWaypoint(stage()); document.documentElement.style.cursor = ''; }
    else if (mode === 'nap') { say(L.wake()); mode = 'takeoff'; modeT = 0; sp = 20 * u; }
    else if (mode === 'cruise' || mode === 'banner') { if (Math.random() < 1 / 3) say(L.tap()); startLoop(stage()); }
    pressed = false;
  }, true);

  // ------------------------------------------------------------------ drawing
  function rr(l, t, r, b, rad) { const w = r - l, h = b - t; rad = Math.min(rad, w / 2, h / 2); g.beginPath(); g.moveTo(l + rad, t); g.arcTo(r, t, r, b, rad); g.arcTo(r, b, l, b, rad); g.arcTo(l, b, l, t, rad); g.arcTo(l, t, r, t, rad); g.closePath(); }
  function oval(l, t, r, b) { g.beginPath(); g.ellipse((l + r) / 2, (t + b) / 2, abs(r - l) / 2, abs(b - t) / 2, 0, 0, 2 * PI); }
  function circle(cx, cy, r) { g.beginPath(); g.arc(cx, cy, r, 0, 2 * PI); }
  function line(x1, y1, x2, y2) { g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke(); }
  function poly(pts) { g.beginPath(); g.moveTo(pts[0], pts[1]); for (let i = 2; i < pts.length; i += 2) g.lineTo(pts[i], pts[i + 1]); g.closePath(); }

  function drawWorld() {
    for (const p of puffs) { g.globalAlpha = clamp((1 - p.age / p.life) * p.alpha, 0, 1); g.fillStyle = p.color; circle(p.x, p.y, p.r * (1 + p.age * p.grow)); g.fill(); }
    g.globalAlpha = 1;
    if (way) drawWay(stage());
    if (mode === 'nap') napCloudDraw(napCloud[0], napCloud[1]);
    if (crate) drawCrate(crate, true);
    if (mode === 'banner') drawBanner();
    const st = stage();
    const clouds = moving ? fgClouds(st) : [];
    const behind = z > 0.3;
    if (!behind) { clouds.forEach(c => drawCloud(c[0], c[1], c[2])); drawShadow(clouds); }
    g.save(); g.translate(x, y);
    const sc = 1 - 0.35 * z; g.scale(sc, sc);
    if (face > 0) g.rotate(a); else { g.scale(-1, 1); g.rotate(PI - a); }
    if (roll >= 0) g.scale(1, cos(roll * 2 * PI) || 0.001);
    g.scale(u * k, u * k);
    drawPlane(mode !== 'out');
    g.restore();
    if (behind) clouds.forEach(c => drawCloud(c[0], c[1], c[2]));
    if (mode === 'out') drawWalker(x + 32 * u * k, y + 10 * u * k);
    if (carrying && (mode === 'cruise' || mode === 'route')) {
      const sw = sin(t * 3) * 4 * u;
      g.strokeStyle = NAVY; g.lineWidth = 1.2 * u; line(x, y + 8 * u, x + sw, y + 20 * u);
      if (way && way.src && photo.src === way.src && photo.complete && photo.naturalWidth) {      // what is flying right now, like a photo on a string
        const l = x + sw - 17 * u, tp = y + 20 * u, w = 30 * u, h = 22 * u, s = Math.min(photo.naturalWidth / w, photo.naturalHeight / h);
        g.fillStyle = WHITE; rr(l, tp, l + 34 * u, tp + 26 * u, 4 * u); g.fill(); g.drawImage(photo, (photo.naturalWidth - w * s) / 2, (photo.naturalHeight - h * s) / 2, w * s, h * s, l + 2 * u, tp + 2 * u, w, h);
      } else drawCrate({ x: x + sw - 7 * u, y: y + 20 * u, w: 14 * u, h: 12 * u }, false);
    }
    for (const b of bits) {
      const al = clamp(1 - b.age / b.life, 0, 1);
      if (b.glyph.length > 2) bubble(b.glyph, b.x, b.y, al);
      else { g.globalAlpha = al; g.fillStyle = b.color; g.font = `600 ${13 * u}px Fredoka, sans-serif`; g.textAlign = 'center'; g.fillText(b.glyph, b.x, b.y); g.globalAlpha = 1; }
    }
    if (speechT >= 0) bubble(speech, mode === 'out' ? x + 32 * u : x, y - 26 * u, 1);
  }

  function bubble(s, bx0, by, al) {
    g.font = `600 ${12.5 * u}px Fredoka, sans-serif`; g.textAlign = 'center';
    const w = g.measureText(s).width + 18 * u, h = 24 * u;
    const bx = clamp(bx0, w / 2 + 4 * u, W - w / 2 - 4 * u);
    g.globalAlpha = al; g.fillStyle = WHITE;
    rr(bx - w / 2, by - h, bx + w / 2, by, 12 * u); g.fill();
    const tip = clamp(bx0, bx - w / 2 + 10 * u, bx + w / 2 - 10 * u);
    poly([tip - 5 * u, by - 1, tip, by + 6 * u, tip + 5 * u, by - 1]); g.fill();
    g.fillStyle = NAVY; g.fillText(s, bx, by - h / 2 + 12.5 * u * 0.36);
    g.globalAlpha = 1;
  }

  let bodyShade, wingShade, propShine;
  function shaders() {
    bodyShade = g.createLinearGradient(0, -6, 0, 6); bodyShade.addColorStop(0, '#FFB27D'); bodyShade.addColorStop(0.45, ORANGE); bodyShade.addColorStop(1, '#D9622B');
    wingShade = g.createLinearGradient(0, -14, 0, -10);
    if (window.owoGold) { wingShade.addColorStop(0, '#FFF1B8'); wingShade.addColorStop(0.5, '#F2C14E'); wingShade.addColorStop(1, '#B8860B'); }   // First Class: gold wings
    else { wingShade.addColorStop(0, WHITE); wingShade.addColorStop(1, '#D6E4EE'); }
    propShine = g.createRadialGradient(21.2, 0, 0, 21.2, 0, 10); propShine.addColorStop(0, 'rgba(255,255,255,.4)'); propShine.addColorStop(0.6, 'rgba(138,163,181,.13)'); propShine.addColorStop(1, 'rgba(0,0,0,0)');
  }
  shaders();
  window.owoShaders = shaders;   // the page calls this when First Class switches on

  /** the biplane, facing right, centred on (0,0) */
  function drawPlane(withPilot) {
    const b = clamp(bank, -1, 1);
    g.scale(1, 1 - 0.3 * abs(b));
    g.lineCap = 'butt'; g.lineJoin = 'miter';
    if (withPilot) {   // scarf flutters behind the pilot
      g.fillStyle = '#E5484D';
      const w1 = sin(t * 14) * 2.2, w2 = sin(t * 14 + 1.6) * 2.8;
      g.beginPath(); g.moveTo(-17, -5.5); g.quadraticCurveTo(-24, -7 + w1, -31, -6 + w2); g.lineTo(-30.5, -3.5 + w2); g.quadraticCurveTo(-24, -4.2 + w1, -17, -3); g.closePath(); g.fill();
    }
    g.fillStyle = '#E09460'; rr(-9 - b * 2, 3, 11 - b * 2, 6.8 + abs(b) * 1.5, 2); g.fill();          // lower wing (in shade)
    g.fillStyle = RUST;
    poly([-25, -3, -29.5, -13, -23.5, -13, -19, -4]); g.fill();                                          // tail fin
    rr(-31, -1.2, -20, 1.8, 1.5); g.fill();                                                               // tailplane
    g.fillStyle = bodyShade;                                                                              // fuselage, lit from above
    rr(-20, -6, 17, 6, 6); g.fill();
    poly([-19, -5, -28, -2.6, -28, 1.4, -19, 5]); g.fill();
    if (abs(b) > 0.25) { g.fillStyle = 'rgba(168,72,26,.33)'; rr(-18, 2.5, 14, 6, 3); g.fill(); }        // belly shows in a bank
    g.fillStyle = 'rgba(255,255,255,.33)'; rr(-14, -5.2, 12, -3.6, 1); g.fill();                         // shine line
    g.strokeStyle = NAVY; g.lineWidth = 1.3; line(-17, 1.5, 12, 1.5);
    if (withPilot) drawHead(-13.5, -9.5, 6.6, mode === 'nap', false);
    else { g.fillStyle = 'rgba(20,50,74,.33)'; rr(-19, -8, -8, -5, 2); g.fill(); }                       // empty seat
    const wx = b * 3;                                                                                     // upper wing + struts
    g.fillStyle = wingShade; rr(-6 + wx, -14, 15 + wx, -10, 2); g.fill();
    g.strokeStyle = NAVY; g.lineWidth = 1.1;
    line(-2 + wx, -10, -2, -5.5); line(11 + wx, -10, 11, -5.5);
    g.fillStyle = NAVY; circle(17, 0, 4.4); g.fill();                                                    // nose + propeller
    if (mode === 'out' || mode === 'nap' || !moving) { g.fillStyle = '#8AA3B5'; rr(20, -9, 22.4, 9, 1.2); g.fill(); }
    else {
      g.fillStyle = propShine; oval(19.2, -10, 23.2, 10); g.fill();
      const hgt = 9 * abs(cos(spin)) + 1.5; g.fillStyle = '#8AA3B5'; rr(20, -hgt, 22.4, hgt, 1.2); g.fill();
    }
    g.strokeStyle = NAVY; g.lineWidth = 1.1; line(4, 5, 6, 9.5);                                         // wheels
    g.fillStyle = NAVY; circle(6, 10, 2.6); g.fill();
    if ((night || dark()) && moving) {                                                                   // night: navigation lights
      g.fillStyle = Math.floor(t * 2) % 2 === 0 ? '#FF4D4D' : 'rgba(255,77,77,.33)'; circle(15, -12, 1.4); g.fill();
      g.fillStyle = '#4DFF88'; circle(-5, -12, 1.4); g.fill();
    }
  }

  /** OWO's face: round O eyes, a w mouth, goggles up on the forehead */
  function drawHead(cx, cy, r, asleep, gogglesDown) {
    g.fillStyle = WHITE; circle(cx, cy, r); g.fill();
    g.strokeStyle = 'rgba(20,50,74,.2)'; g.lineWidth = 0.6; circle(cx, cy, r); g.stroke();
    const ex = r * 0.34, ey = cy - r * 0.08;
    g.strokeStyle = NAVY;
    if (asleep) { g.lineWidth = 1; line(cx - ex * 1.6, ey, cx - ex * 0.4, ey); line(cx + ex * 0.4, ey, cx + ex * 1.6, ey); }
    else if (!gogglesDown) {
      if ((t % 4.3) < 0.12) { g.lineWidth = 1; line(cx - ex * 1.5, ey, cx - ex * 0.5, ey); line(cx + ex * 0.5, ey, cx + ex * 1.5, ey); }
      else { g.lineWidth = 1.05; circle(cx - ex + r * 0.08, ey, r * 0.2); g.stroke(); circle(cx + ex + r * 0.08, ey, r * 0.2); g.stroke(); }
    }
    g.lineWidth = 0.9; g.lineCap = 'round'; g.lineJoin = 'round';                                      // w mouth
    const my = cy + r * 0.36, mw = r * 0.22, mx = cx + r * 0.08;
    g.beginPath(); g.moveTo(mx - 2 * mw, my); g.lineTo(mx - mw, my + mw); g.lineTo(mx, my); g.lineTo(mx + mw, my + mw); g.lineTo(mx + 2 * mw, my); g.stroke();
    g.lineCap = 'butt'; g.lineJoin = 'miter';
    g.fillStyle = 'rgba(255,179,161,.53)'; circle(cx - r * 0.62, cy + r * 0.25, r * 0.15); g.fill(); circle(cx + r * 0.72, cy + r * 0.25, r * 0.15); g.fill();
    const gy = gogglesDown ? ey : cy - r * 0.62;                                                        // goggles
    g.strokeStyle = NAVY; g.lineWidth = 1.2; line(cx - r, gy, cx + r, gy);
    for (const gx of [cx - ex + r * 0.08, cx + ex + r * 0.08]) {
      g.fillStyle = SKYMID; circle(gx, gy, r * 0.27); g.fill();
      g.strokeStyle = NAVY; g.lineWidth = 0.9; circle(gx, gy, r * 0.27); g.stroke();
    }
  }

  /** OWO out of the plane, wiping his goggles */
  function drawWalker(wx, ground) {
    g.save(); g.translate(wx, ground); g.scale(u * k, u * k);
    const hop = modeT < 0.4 ? -abs(sin(modeT * 8)) * 4 : modeT > 3.0 ? -abs(sin((modeT - 3) * 8)) * 4 : 0;
    g.fillStyle = NAVY; oval(-5, -2 + hop, -1, 0.5 + hop); g.fill(); oval(1, -2 + hop, 5, 0.5 + hop); g.fill();
    g.fillStyle = '#E5484D'; rr(-5, -11 + hop, 5, -8.6 + hop, 1.2); g.fill();
    const wiping = modeT >= 0.6 && modeT <= 1.6;
    drawHead(0, -9 + hop, 8, false, wiping);
    if (wiping) {
      const wob = sin(modeT * 26) * 2.5;
      g.fillStyle = WHITE; rr(-3 + wob, -12 + hop, 3 + wob, -8 + hop, 1); g.fill();
      g.strokeStyle = INK2; g.lineWidth = 0.5; g.stroke();
    }
    g.restore();
  }

  function drawCrate(r, chute) {
    if (chute && crateLanded < 0) {
      const cx = r.x + r.w / 2, top = r.y - 22 * u;
      g.fillStyle = ORANGE;
      g.beginPath(); g.moveTo(cx - 14 * u, top + 10 * u); g.quadraticCurveTo(cx, top - 8 * u, cx + 14 * u, top + 10 * u); g.closePath(); g.fill();
      g.strokeStyle = 'rgba(20,50,74,.6)'; g.lineWidth = 0.9 * u;
      line(cx - 14 * u, top + 10 * u, r.x + 2 * u, r.y); line(cx + 14 * u, top + 10 * u, r.x + r.w - 2 * u, r.y);
    }
    g.fillStyle = CRATE; rr(r.x, r.y, r.x + r.w, r.y + r.h, 2 * u); g.fill();
    g.strokeStyle = CRATELINE; g.lineWidth = 1.3 * u;
    line(r.x, r.y + r.h * 0.32, r.x + r.w, r.y + r.h * 0.32); line(r.x + r.w / 2, r.y, r.x + r.w / 2, r.y + r.h);
  }

  function drawBanner() {
    g.font = `600 ${15 * u}px Fredoka, sans-serif`; g.textAlign = 'center';
    const tw = g.measureText(bannerText).width + 22 * u, h = 25 * u;
    const tail = x - face * 27 * u * k, near = tail - face * 16 * u, far = near - face * tw;
    const wave = sin(t * 9) * 1.5 * u;
    g.strokeStyle = NAVY; g.lineWidth = u; line(tail, y, near, y + wave);
    const l = Math.min(near, far), r = Math.max(near, far);
    poly([l, y - h / 2 + wave, r, y - h / 2 - wave, r, y + h / 2 - wave, l, y + h / 2 + wave]);
    g.fillStyle = WHITE; g.fill(); g.strokeStyle = RUST; g.lineWidth = 1.6 * u; g.stroke();
    g.fillStyle = NAVY; g.fillText(bannerText, (l + r) / 2, y + 15 * u * 0.36);
  }

  /** a soft shadow on whatever is below him: one of his clouds, or a card */
  function drawShadow(clouds) {
    if (mode === 'out' || mode === 'nap' || mode === 'land') return;
    let surf = NaN;
    for (const [cx, cy, hw] of clouds) if (abs(x - cx) < hw && cy - 8 * u > y + 10 * u && (isNaN(surf) || cy < surf)) surf = cy - 6 * u;
    for (const pd of pads()) if (x >= pd.l && x <= pd.r && pd.t > y + 10 * u && (isNaN(surf) || pd.t < surf)) surf = pd.t + 14 * u;
    if (isNaN(surf)) return;
    const gap = Math.max(0, surf - y); if (gap > 170 * u) return;
    const f = 1 - gap / (170 * u);
    g.fillStyle = `rgba(20,50,74,${(26 + 46 * f) / 255})`;
    const w = 20 * u * k * (0.6 + 0.4 * f);
    oval(x - w, surf - 3 * u, x + w, surf + 3 * u); g.fill();
  }
  function drawCloud(cx, cy, hw) {
    g.fillStyle = dark() ? 'rgba(6,11,30,.2)' : 'rgba(169,199,221,.2)'; oval(cx - hw * 0.9, cy - u, cx + hw * 0.9, cy + hw * 0.26); g.fill();   // soft underside
    g.fillStyle = dark() ? '#2E3C72' : 'rgba(255,255,255,.97)';                                                                              // moonlit at night
    oval(cx - hw, cy - hw * 0.24, cx + hw, cy + hw * 0.2); g.fill();
    circle(cx - hw * 0.3, cy - hw * 0.24, hw * 0.34); g.fill(); circle(cx + hw * 0.28, cy - hw * 0.16, hw * 0.26); g.fill();
  }
  function napCloudDraw(cx, cy) {
    g.fillStyle = dark() ? '#2E3C72' : 'rgba(255,255,255,.95)';
    oval(cx - 40 * u, cy - 9 * u, cx + 40 * u, cy + 9 * u); g.fill(); circle(cx - 12 * u, cy - 9 * u, 13 * u); g.fill(); circle(cx + 12 * u, cy - 6 * u, 10 * u); g.fill();
  }

  if (moving) requestAnimationFrame(frame); else { place(stage()); drawWorld(); }
})();
