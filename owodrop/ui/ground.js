// OWO's airfield, at the foot of the window: the room the page doesn't use shows the drop itself.
// What waits to go is a neat pile; each file that lands over there floats off it under a balloon, each one picked meanwhile plops on top.
// What lands here comes down on a parachute and stacks up. Behind everything, never clickable, and still (no frames drawn) when nothing moves.
(() => {
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches, PI = Math.PI, U = 30, ROW = 7, MAX = 28;
  const layer = id => { const c = document.createElement('canvas'); c.id = id; c.setAttribute('aria-hidden', 'true'); document.body.prepend(c); return [c, c.getContext('2d')]; };
  const [pc, g] = layer('parcels'), [hc, h] = layer('hills');
  let W = 0, H = 0, gy = 0, night = null, on = false, last = 0, t = 0;
  const dark = () => document.documentElement.classList.contains('night');
  const piles = { out: [], in: [] }, bits = [], jolt = { out: 0, in: 0 }, over = { out: 0, in: 0 };
  const midX = k => k === 'out' ? W * (W < 1180 ? .27 : .24) : W * (W < 1180 ? .73 : .5);
  /** where parcel n of a pile sits: rows of 7, 6, 5… like oranges at a market */
  function slot(k, n) { let r = 0, w = ROW; while (n >= w) { n -= w; w--; r++; } return [midX(k) + (n - (w - 1) / 2) * (U + 3), gy - U / 2 - r * (U + 1)]; }

  function size() { const d = devicePixelRatio || 1; W = document.documentElement.clientWidth; H = innerHeight; gy = H - 22;
    for (const [c, x] of [[pc, g], [hc, h]]) { c.width = W * d; c.height = H * d; x.setTransform(d, 0, 0, d, 0, 0); } hills(); wake(); }
  function hills() {
    night = dark(); h.clearRect(0, 0, W, H);
    const cols = night ? ['#262c5a', '#1e244c', '#161b3b'] : ['#cfe3cf', '#a9d3b2', '#83c096'], top = [128, 92, 40], wave = [[.9, 26], [1.5, 17], [.7, 6]];
    cols.forEach((c, i) => { h.fillStyle = c; h.beginPath(); h.moveTo(0, H);
      for (let x = 0; x <= W + 12; x += 12) h.lineTo(x, H - top[i] * Math.min(1, H / 700) - Math.sin(x / W * PI * 2 * wave[i][0] + i * 2.1) * wave[i][1]);
      h.lineTo(W, H); h.fill(); });
    const x = W * .9, y = gy + 2;                                            // the hangar he sleeps in
    h.fillStyle = night ? '#ff8a3d' : '#e8743b'; h.beginPath(); h.moveTo(x - 46, y); h.lineTo(x - 46, y - 26); h.quadraticCurveTo(x, y - 74, x + 46, y - 26); h.lineTo(x + 46, y); h.fill();
    h.fillStyle = night ? '#ffd27d' : '#1d2b53'; h.beginPath(); h.moveTo(x - 26, y); h.lineTo(x - 26, y - 24); h.quadraticCurveTo(x, y - 48, x + 26, y - 24); h.lineTo(x + 26, y); h.fill();
    if (still) lights(h); }
  /** runway lights: they run the way the files go, faster when the files are faster */
  function lights(c) { const s = window.owoState && window.owoState(), n = Math.ceil(W / 46), go = s && s.moving, x0 = go && s.xfers.find(x => x.state === 'go'), dir = x0 && !x0.in ? 1 : -1, v = go ? 4 + Math.min(14, (s.speed || 0) / 1e6 * 1.6) : 0;
    for (let i = 0; i < n; i++) { const p = go ? Math.pow(.5 + .5 * Math.sin(i * .55 * dir * -1 + t * v * .6), 6) : 0;
      c.globalAlpha = .28 + .72 * p; c.fillStyle = p > .3 ? '#ffb03a' : dark() ? '#8f97d6' : '#ffffff'; c.beginPath(); c.arc(23 + i * 46, H - 9, 2.2 + 1.8 * p, 0, 7); c.fill(); } c.globalAlpha = 1; }

  const box = (x, y, w, hh, r) => { g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + hh, r); g.arcTo(x + w, y + hh, x, y + hh, r); g.arcTo(x, y + hh, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath(); };
  function parcel(q, x, y, sx, sy, rot) {
    g.save(); g.translate(x, y + U / 2); g.rotate(rot); g.scale(sx, sy); g.translate(0, -U / 2);
    box(-U / 2, -U / 2, U, U, 6); g.fillStyle = q.tone; g.fill(); g.save(); g.clip();
    if (q.img && q.img.width) { const f = U / Math.min(q.img.width, q.img.height); g.drawImage(q.img, -q.img.width * f / 2, -q.img.height * f / 2, q.img.width * f, q.img.height * f); }
    else { g.fillStyle = '#ffffff40'; g.fillRect(-3, -U / 2, 6, U); g.fillStyle = '#00000014'; g.fillRect(-U / 2, U / 2 - 5, U, 5); }
    g.restore(); g.lineWidth = 2; g.strokeStyle = dark() ? '#ffffffb0' : '#ffffff'; g.stroke(); g.restore(); }
  const TONES = ['#e9a05b', '#f0b45f', '#7cc4f0', '#ff8a4c', '#8fd3a8', '#c9a7f0'], tone = n => TONES[[...String(n)].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7) % TONES.length];
  const make = (k, x) => ({ k, mode: 'fall', t: 0, tone: tone(x ? x.name : piles[k].length * 7 + 'p'), img: null, sw: Math.random() * 6, from: [0, -50] });

  function add(k, x, wait) { const p = piles[k], sits = p.filter(q => q.mode !== 'lift' && q.mode !== 'pop').length;
    if (sits >= MAX) { over[k]++; return; }
    const q = make(k, x); q.n = sits; q.t = -wait;
    if (k === 'in' && window.owoWhere) { const w = window.owoWhere(); q.from = [w.x, w.y + 20]; } else q.from = [slot(k, q.n)[0], H - 330];
    if (k === 'in') q.chute = true;
    if (still) { q.mode = 'sit'; q.t = 9; }
    p.push(q); if (x && window.owoPicOf) window.owoPicOf(x).then(src => { if (src) { const m = new Image(); m.onload = () => { q.img = m; wake(); }; m.src = src; } }); wake(); }
  function lift(wait) { if (over.out > 0) { over.out--; return wake(); }
    const p = piles.out.filter(q => q.mode === 'sit' || q.mode === 'fall'), q = p.sort((a, b) => b.n - a.n)[0]; if (!q) return;
    if (still) return void piles.out.splice(piles.out.indexOf(q), 1);
    q.mode = 'lift'; q.t = -wait; wake(); }
  function clear(k) { over[k] = 0; piles[k].filter(q => q.mode !== 'lift' && q.mode !== 'pop').sort((a, b) => b.n - a.n).forEach((q, i) => { q.mode = 'pop'; q.t = -i * .035; }); wake(); }

  /** words come first: a parcel behind the text beside the radar goes faint */
  const veil = (x, y, b) => { if (!b) return 1; const d = Math.max(b.left - 30 - x, x - b.right - 30, b.top - 24 - y, y - b.bottom - 34); return d >= 40 ? 1 : .16 + .84 * Math.max(0, d) / 40; };
  function draw(dt) {
    const side = document.getElementById('side'), words = side && (piles.in.length || piles.out.length) ? side.getBoundingClientRect() : null;
    g.clearRect(0, 0, W, H); let busy = false; if (!still) lights(g);
    for (const k of ['out', 'in']) { const p = piles[k]; jolt[k] *= Math.exp(-dt * 7);
      for (let i = p.length - 1; i >= 0; i--) { const q = p[i]; q.t += dt; const [sx, sy] = slot(k, q.n); let x = sx, y = sy, ax = 1, ay = 1, r = 0; g.globalAlpha = 1; const T = Math.max(0, q.t);
        if (q.mode === 'fall') { busy = true; if (q.t < 0) continue; const D = q.chute ? 2.1 : .5, f = Math.min(1, T / D), e = q.chute ? f : f * f;
          const calm = 1 - f * f; x = q.from[0] + (sx - q.from[0]) * (1 - Math.pow(1 - f, 2)) + (q.chute ? Math.sin(T * 3.4 + q.sw) * 16 * calm : 0); y = q.from[1] + (sy - q.from[1]) * e; r = q.chute ? Math.cos(T * 3.4 + q.sw) * .2 * calm : 0;
          g.globalAlpha = veil(x, y, words); if (q.chute) chute(x, y, r, Math.min(1, T * 4) * (f > .94 ? Math.max(0, (1 - f) / .06) : 1), q.tone);
          if (f >= 1) { q.mode = 'sit'; q.t = 0; jolt[k] = 1; for (let b = 0; b < 7; b++) bits.push({ x: sx + (b - 3) * 5, y: sy + U / 2, vx: (b - 3) * 16, vy: -18 - Math.random() * 14, t: 0 }); } }
        else if (q.mode === 'sit') { if (q.t < 1) { busy = true; const s = .24 * Math.exp(-6.5 * q.t) * Math.cos(21 * q.t); ax = 1 + s; ay = 1 - s; } else { const s = .05 * jolt[k] * Math.cos(t * 26 + q.n); ax = 1 + s; ay = 1 - s; } }
        else if (q.mode === 'lift') { busy = true; const up = Math.max(0, T - .4), b = Math.min(1, T / .4), pop = b < 1 ? 1 - Math.pow(1 - b, 3) : 1; y = sy - up * up * 95 - up * 26; x = sx + Math.sin(up * 2.2 + q.sw) * 20 * Math.min(1, up); r = Math.sin(up * 2.2 + q.sw) * .1 * Math.min(1, up); g.globalAlpha = veil(x, y, words); balloon(x, y, r, pop, q.tone); if (y < -120) { p.splice(i, 1); continue; } }
        else { busy = true; const f = Math.min(1, T / .28); ax = ay = (1 - f) * (1 + .5 * Math.sin(f * PI)); if (f >= 1) { p.splice(i, 1); continue; } }
        parcel(q, x, y, ax, ay, r); g.globalAlpha = 1; }
      if (jolt[k] > .02) busy = true;
      if (over[k] > 0) { const [x, y] = slot(k, MAX - 1); g.font = '600 15px Fredoka, sans-serif'; const s = '+' + over[k], w = g.measureText(s).width + 20; box(x - w / 2, y - U - 14, w, 25, 12); g.fillStyle = dark() ? '#ff8a3d' : '#1d2b53'; g.fill(); g.fillStyle = '#fff'; g.textAlign = 'center'; g.fillText(s, x, y - U + 4); } }
    for (let i = bits.length - 1; i >= 0; i--) { const b = bits[i]; b.t += dt; b.x += b.vx * dt; b.y += b.vy * dt; b.vx *= Math.exp(-dt * 3); if (b.t > .55) { bits.splice(i, 1); continue; } busy = true; g.globalAlpha = .55 * (1 - b.t / .55); g.fillStyle = '#fff'; g.beginPath(); g.arc(b.x, b.y, 3 + b.t * 9, 0, 7); g.fill(); g.globalAlpha = 1; }
    return busy; }
  function chute(x, y, r, s, c) { if (s <= 0) return; g.save(); g.translate(x, y - U / 2); g.rotate(r); g.scale(s, s); g.strokeStyle = dark() ? '#ffffff90' : '#1d2b5370'; g.lineWidth = 1.3;
    for (const d of [-26, -9, 9, 26]) { g.beginPath(); g.moveTo(Math.sign(d) * 8, 0); g.lineTo(d, -32); g.stroke(); }
    g.beginPath(); g.moveTo(-28, -31); g.bezierCurveTo(-28, -66, 28, -66, 28, -31); g.quadraticCurveTo(18.7, -38, 9.3, -31); g.quadraticCurveTo(0, -38, -9.3, -31); g.quadraticCurveTo(-18.7, -38, -28, -31); g.fillStyle = c; g.fill(); g.lineWidth = 2; g.strokeStyle = '#fff'; g.stroke(); g.restore(); }
  function balloon(x, y, r, s, c) { g.save(); g.translate(x, y - U / 2); g.rotate(r); g.strokeStyle = dark() ? '#ffffff90' : '#1d2b5370'; g.lineWidth = 1.3; g.beginPath(); g.moveTo(0, 0); g.lineTo(0, -16 * s); g.stroke(); g.translate(0, -16 * s); g.scale(s, s);
    g.beginPath(); g.moveTo(0, 0); g.bezierCurveTo(-24, -14, -20, -46, 0, -46); g.bezierCurveTo(20, -46, 24, -14, 0, 0); g.fillStyle = c; g.fill(); g.fillStyle = '#ffffff70'; g.beginPath(); g.ellipse(-7, -33, 3.4, 6, .4, 0, 7); g.fill(); g.restore(); }

  function frame(now) { const dt = last ? Math.min(.05, (now - last) / 1000) : 0; last = now; t += dt; const s = window.owoState && window.owoState();
    if (draw(dt)) requestAnimationFrame(frame); else if (!still && s && s.moving) setTimeout(() => requestAnimationFrame(frame), 34);      // only the lights: half the frames will do
    else { on = false; last = 0; } }
  function wake() { if (!on && !document.hidden) { on = true; last = 0; requestAnimationFrame(frame); } }

  // what the drop says, twice a second
  let seen = null, waiting = 0, was = false;
  function look() {
    if (dark() !== night) { hills(); wake(); }
    const s = window.owoState && window.owoState(); if (!s) return;
    const landed = s.xfers.filter(x => x.in && x.state === 'ok' && x.note == null), n = Object.values(s.jobs || {}).reduce((a, j) => a + (j.end ? 0 : j.wait || 0), 0), stopped = Object.values(s.jobs || {}).some(j => j.stop);
    if (seen === null) seen = new Set(landed.map(x => x.id));                    // what landed before the window opened stays in the list
    if (s.moving && !was && s.xfers.some(x => x.in && x.state === 'go')) clear('in');       // a new catch starts with a clean field
    landed.filter(x => !seen.has(x.id)).reverse().forEach((x, i) => { seen.add(x.id); add('in', x, i * .16); });
    if (n > waiting) { const fresh = s.xfers.filter(x => !x.in && x.state === 'go'); for (let i = waiting; i < n; i++) add('out', fresh[i], Math.min(i - waiting, MAX) * .07); }
    else if (n < waiting) { if (n === 0 && stopped) clear('out'); else for (let i = 0; i < waiting - n; i++) lift(Math.min(i, 12) * .12); }
    waiting = n; if (s.moving) wake(); was = s.moving; }
  addEventListener('resize', size); document.addEventListener('visibilitychange', wake); size(); setInterval(look, 400);
  window.owoGround = { piles, over };                                             // for the tests
})();
