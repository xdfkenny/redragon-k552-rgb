/* K552 Control renderer.
 * Talks to the real HID bridge when Electron exposes window.api (preload), or to
 * the built-in simulated device (no keyboard needed) for previews / macOS / CI.
 * Protocol math lives in protocol.js (shared with Node tests). */
(function () {
  'use strict';

  const P = window.K552Protocol;
  const $ = (id) => document.getElementById(id);
  const reducedMotion = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);

  const realApi = window.api || null;
  const sim = P.createSimDevice();

  const els = {
    chip: $('deviceChip'), deviceLabel: $('deviceLabel'), connectBtn: $('connectBtn'), simBtn: $('simBtn'),
    modePill: $('modePill'), briPill: $('briPill'), spdPill: $('spdPill'), dirPill: $('dirPill'),
    keyboard: $('keyboard'), kbdGlow: document.querySelector('.kbd-glow'),
    presetRow: $('presetRow'), motionBtn: $('motionBtn'),
    modeGrid: $('modeGrid'),
    brightness: $('brightness'), speed: $('speed'), direction: $('direction'),
    briVal: $('briVal'), spdVal: $('spdVal'),
    brush: $('brush'), fillAll: $('fillAll'), clearAll: $('clearAll'), sendBtn: $('sendBtn'),
    paintStatus: $('paintStatus'), extraSlots: $('extraSlots'), extraCount: $('extraCount'),
    log: $('log'), stageSub: $('stageSub')
  };

  const state = {
    connected: false,
    simulated: false,
    cfg: P.defaultConfig(),
    keymap: P.buildKeymapReport(P.defaultSlotUsage()),
    slotColors: new Array(P.TOTAL_SLOTS).fill('#000000'),
    paused: false,
    mode: 0x02,
    brightness: 2,
    speed: 3,
    direction: 3
  };

  /* painter palette + brush persist between sessions */
  const PALETTE_KEY = 'k552.painter.v1';
  const HEX6 = /^#[0-9a-f]{6}$/i;
  function loadPainter() {
    try {
      const raw = JSON.parse(localStorage.getItem(PALETTE_KEY) || 'null');
      if (!raw || typeof raw !== 'object') return;
      if (typeof raw.brush === 'string' && HEX6.test(raw.brush)) els.brush.value = raw.brush;
      if (Array.isArray(raw.colors)) {
        for (let k = 0; k < P.TOTAL_SLOTS && k < raw.colors.length; k++) {
          if (typeof raw.colors[k] === 'string' && HEX6.test(raw.colors[k])) state.slotColors[k] = raw.colors[k];
        }
      }
    } catch (e) { /* storage unavailable — start fresh */ }
  }
  function savePainter() {
    try { localStorage.setItem(PALETTE_KEY, JSON.stringify({ brush: els.brush.value, colors: state.slotColors })); } catch (e) { /* ignore */ }
  }

  const keyEls = [];      // [{ el, row, col, slot, label }]
  const extraEls = [];    // [{ el, slot }]
  const layoutSlots = P.LAYOUT.map((e) => e[1]);
  const modeBtns = new Map();
  const presetBtns = new Map();

  /* ---------------- tiny helpers ---------------- */
  const hex2 = (n) => (Number(n) || 0).toString(16).padStart(2, '0');
  const clamp = P.clamp;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  function dbg(msg) { try { window.k552dbg && window.k552dbg.write(String(msg)); } catch (e) { /* ignore */ } }
  function log(msg) { if (els.log) els.log.textContent = msg; dbg(msg); }
  function controls() { return { mode: state.mode, brightness: state.brightness, speed: state.speed, direction: state.direction }; }
  function backend() { return (state.simulated || !realApi) ? sim : realApi; }

  /* ---------------- connection / simulation ---------------- */
  function setChip(kind) {
    els.chip.className = 'chip ' + (kind === 'real' ? 'chip-real' : kind === 'sim' ? 'chip-sim' : 'chip-off');
    els.deviceLabel.textContent = kind === 'real' ? 'Connected · 258A:002A' : kind === 'sim' ? 'Simulation' : 'Disconnected';
    document.body.classList.toggle('sim-mode', kind === 'sim');
    els.connectBtn.hidden = kind === 'real';
    els.simBtn.hidden = kind !== 'real';
  }

  async function enableSim(reason) {
    state.connected = false;
    state.simulated = true;
    setChip('sim');
    await refreshFromDevice();
    // logged after the read so the reason stays visible in the status bar
    log((reason ? reason + ' · ' : '') + 'simulated K552 — nothing leaves this app');
  }

  async function connectReal() {
    if (!realApi) {
      return enableSim('no HID bridge in this browser preview — simulation stays on');
    }
    try {
      const r = await realApi.connect();
      if (!r || !r.ok || !r.cols || !r.cols.includes('col06')) {
        const msg = (r && r.error) ? r.error : 'keyboard collections not found';
        return enableSim('keyboard not reachable (' + msg + ')');
      }
      state.connected = true;
      state.simulated = false;
      setChip('real');
      log('connected — HID collections: ' + r.cols.join(', '));
      await refreshFromDevice();
      return true;
    } catch (e) {
      return enableSim('connect failed: ' + e.message);
    }
  }

  async function refreshFromDevice() {
    try {
      const c = await backend().readConfig();
      if (!c || !c.ok) throw new Error((c && c.error) || 'read failed');
      applyConfig(c.data);
      const k = await backend().readKeymap();
      if (k && k.ok && k.data && k.data.length >= P.KEYMAP_LEN) {
        state.keymap = k.data;
        applyKeymap(k.data);
      }
      log('read: mode 0x' + hex2(state.mode) + ' · bri ' + state.brightness + ' · speed ' + state.speed + ' · dir ' + state.direction);
    } catch (e) {
      log('read failed: ' + e.message);
    }
  }

  /* ---------------- config <-> UI ---------------- */
  function applyConfig(data) {
    const parsed = P.parseConfig(data);
    state.cfg = parsed.raw;
    state.mode = parsed.mode;
    state.brightness = parsed.brightness;
    state.speed = parsed.speed;
    state.direction = parsed.direction;
    syncControls();
    updatePreviewLoop();
  }

  function setLocal(v) {
    state.mode = Number(v.mode) & 0xff;
    state.brightness = clamp(v.brightness, 0, 4);
    state.speed = clamp(v.speed, 0, 5);
    state.direction = clamp(v.direction, 0, 3);
    syncControls();
    updatePreviewLoop();
  }

  function syncControls() {
    els.brightness.value = String(state.brightness);
    els.briVal.textContent = String(state.brightness);
    els.speed.value = String(state.speed);
    els.spdVal.textContent = String(state.speed);
    els.direction.value = String(state.direction);

    const mi = P.MODE_BY_VALUE[state.mode];
    els.modePill.innerHTML = 'Mode <b>0x' + hex2(state.mode) + '</b>' + (mi ? ' · ' + esc(mi.name) : '');
    els.briPill.innerHTML = 'Brightness <b>' + state.brightness + '</b>';
    els.spdPill.innerHTML = 'Speed <b>' + state.speed + '</b>';
    els.dirPill.innerHTML = 'Direction <b>' + state.direction + '</b>';

    modeBtns.forEach((b, v) => {
      const on = v === state.mode;
      b.classList.toggle('active', on);
      b.setAttribute('aria-checked', on ? 'true' : 'false');
    });
    if (els.stageSub) {
      if (state.mode === 0x14) {
        els.stageSub.textContent = 'Custom palette preview · this firmware stores streamed per-key colours but renders them dark (PROTOCOL.md §3)';
      } else if (state.mode === 0x02) {
        els.stageSub.textContent = 'Dark / off-type is the factory default on this firmware · preview approximates the optical table';
      } else {
        els.stageSub.textContent = 'Approximation of the optically verified effects · what the keyboard does, updated live';
      }
    }
    presetBtns.forEach((b, id) => {
      const p = P.PRESETS.find((x) => x.id === id);
      const on = p && p.mode === state.mode && p.brightness === state.brightness &&
        p.speed === state.speed && p.direction === state.direction;
      b.classList.toggle('active', !!on);
    });
  }

  function buildPayload(v) {
    const payload = new Array(P.CFG_LEN - 1).fill(0);
    payload[0] = Number(v.mode) & 0xff;
    payload[1] = clamp(v.brightness, 0, 4);
    payload[2] = clamp(v.speed, 0, 5);
    payload[3] = clamp(v.direction, 0, 3);
    return payload;
  }

  async function pushEffect(v, label) {
    setLocal(v);
    try {
      const r = await backend().writeConfig(buildPayload(v));
      if (!r || !r.ok) throw new Error((r && r.error) || 'write failed');
      const c = await backend().readConfig();
      if (c && c.ok) applyConfig(c.data);
      log((label ? label + ' → ' : '') + 'mode 0x' + hex2(v.mode) + ' · bri ' + v.brightness + ' · speed ' + v.speed + ' · dir ' + v.direction);
    } catch (e) {
      log('apply failed: ' + e.message);
    }
  }

  /* ---------------- keymap ---------------- */
  function applyKeymap(raw) {
    let table;
    try { table = P.parseKeymapReport(raw); } catch (e) { return; }
    const byUsage = {};
    table.forEach((row, slot) => { if (row.usage) byUsage[row.usage] = slot; });
    P.LAYOUT.forEach((entry, i) => {
      if (entry[0] !== null && byUsage[entry[0]] !== undefined) layoutSlots[i] = byUsage[entry[0]];
    });
    refreshSlotElements();
    const mapped = Object.keys(byUsage).length;
    dbg('keymap: ' + mapped + ' keys mapped');
  }

  function refreshSlotElements() {
    keyEls.forEach((k, i) => {
      k.slot = layoutSlots[i];
      k.el.dataset.slot = String(k.slot);
      k.el.title = k.label + ' · slot ' + k.slot + (P.LAYOUT[i][0] ? ' · usage 0x' + hex2(P.LAYOUT[i][0]) : '');
    });
    buildExtraSlots();
  }

  /* ---------------- keyboard DOM ---------------- */
  function buildKeyboard() {
    els.keyboard.innerHTML = '';
    keyEls.length = 0;
    P.LAYOUT.forEach((entry, i) => {
      const [usage, , label, row, col, width] = entry;
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'key';
      b.textContent = label;
      b.style.gridRow = String(row + 1);
      b.style.gridColumn = (col + 1) + ' / span ' + width;
      b.dataset.slot = String(layoutSlots[i]);
      b.setAttribute('aria-label', label + ' key — click to paint');
      b.addEventListener('click', () => onKeyClick(i));
      els.keyboard.appendChild(b);
      keyEls.push({ el: b, row: row, col: col, label: label, slot: layoutSlots[i] });
    });
    buildExtraSlots();
  }

  function buildExtraSlots() {
    if (!els.extraSlots) return;
    els.extraSlots.innerHTML = '';
    extraEls.length = 0;
    const used = new Set(layoutSlots);
    for (let k = 0; k < P.TOTAL_SLOTS; k++) {
      if (used.has(k)) continue;
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'extra';
      b.textContent = String(k);
      b.dataset.slot = String(k);
      b.title = 'slot ' + k + ' (unmapped) — click to paint';
      b.addEventListener('click', () => paintSlot(k, els.brush.value, true));
      els.extraSlots.appendChild(b);
      extraEls.push({ el: b, slot: k });
    }
    if (els.extraCount) els.extraCount.textContent = '(' + extraEls.length + ')';
  }

  /* ---------------- painting ---------------- */
  async function onKeyClick(i) {
    const k = keyEls[i];
    if (!k) return;
    await paintSlot(k.slot, els.brush.value, true);
  }

  async function paintSlot(slot, color, ensureCustom) {
    if (ensureCustom && state.mode !== 0x14) {
      await pushEffect({ mode: 0x14, brightness: state.brightness, speed: state.speed, direction: state.direction }, 'custom mode');
    }
    state.slotColors[slot] = color;
    savePainter();
    setPaintStatus('painted slot ' + slot + ' — press Send to keyboard to stream');
    updatePreviewLoop();
  }

  function setPaintStatus(msg) { if (els.paintStatus) els.paintStatus.textContent = msg; }

  async function fillAll() {
    const c = els.brush.value;
    for (let k = 0; k < P.TOTAL_SLOTS; k++) state.slotColors[k] = c;
    if (state.mode !== 0x14) await pushEffect({ mode: 0x14, brightness: state.brightness, speed: state.speed, direction: state.direction }, 'custom mode');
    savePainter();
    setPaintStatus('filled all 126 slots — press Send to keyboard to stream');
    updatePreviewLoop();
  }

  function clearAll() {
    for (let k = 0; k < P.TOTAL_SLOTS; k++) state.slotColors[k] = '#000000';
    savePainter();
    setPaintStatus('cleared all slots');
    updatePreviewLoop();
  }

  async function sendColors() {
    setPaintStatus('streaming 3 × 42 keys…');
    try {
      const rgb = state.slotColors.map(P.hexToRgb);
      const chunks = P.buildRgbChunks(rgb);
      for (let i = 0; i < chunks.length; i++) {
        const r = await backend().streamChunk(chunks[i]);
        if (!r || !r.ok) throw new Error((r && r.error) || 'stream failed');
      }
      const c = await backend().readConfig();
      if (c && c.ok) applyConfig(c.data);
      setPaintStatus('streamed 3 × 42 keys ✓ — firmware stores the palette but renders it dark (brightness byte flips to 0xFF)');
      log('streamed custom palette (3 chunks, 126 slots)');
    } catch (e) {
      setPaintStatus('stream failed: ' + e.message);
      log('stream failed: ' + e.message);
    }
  }

  /* ---------------- controls builders ---------------- */
  function modeDot(v) {
    switch (v) {
      case 0x01: return 'linear-gradient(135deg,#7dd3fc,#c4b5fd,#f9a8d4)';
      case 0x02: return '#2b3346';
      case 0x03: return 'linear-gradient(135deg,#f87171,#facc15,#4ade80,#60a5fa)';
      case 0x04: return 'conic-gradient(#f87171,#facc15,#4ade80,#38bdf8,#a78bfa,#f472b6,#f87171)';
      case 0x05: return 'linear-gradient(135deg,#a5f3fc,#99f6e4)';
      case 0x06: return 'linear-gradient(135deg,#93c5fd,#f0abfc)';
      case 0x07: return 'radial-gradient(circle at 30% 30%,#c084fc,#1e1b4b)';
      case 0x08: return 'linear-gradient(135deg,#fb7185,#fde047,#4ade80,#38bdf8)';
      case 0x14: return 'linear-gradient(135deg,#38bdf8,#8b5cf6)';
      default: return '#475569';
    }
  }

  function buildModeButtons() {
    els.modeGrid.innerHTML = '';
    modeBtns.clear();
    P.MODES.forEach((m) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'mode-btn';
      b.dataset.mode = String(m.v);
      b.setAttribute('role', 'radio');
      b.setAttribute('aria-checked', 'false');
      b.innerHTML =
        '<span class="m-title"><span class="m-dot" style="background:' + modeDot(m.v) + '"></span>' + esc(m.name) + '</span>' +
        '<code>0x' + hex2(m.v) + ' · ' + esc(m.key) + '</code>' +
        '<small>' + esc(m.sub) + '</small>';
      b.addEventListener('click', () => pushEffect(Object.assign({}, controls(), { mode: m.v }), m.name));
      els.modeGrid.appendChild(b);
      modeBtns.set(m.v, b);
    });
  }

  function presetSwatch(p) {
    return modeDot(p.mode);
  }

  function buildPresets() {
    els.presetRow.innerHTML = '';
    presetBtns.clear();
    P.PRESETS.forEach((p) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'preset';
      b.dataset.preset = p.id;
      b.innerHTML = '<span class="swatch" style="background:' + presetSwatch(p) + '"></span>' + esc(p.name);
      b.title = p.name + ' — mode 0x' + hex2(p.mode) + ', brightness ' + p.brightness + ', speed ' + p.speed +
        ', direction ' + p.direction + ' · CLI: python k552.py ' + (state.simulated || !realApi ? '--sim ' : '') + 'preset ' + p.id;
      b.addEventListener('click', () => pushEffect({
        mode: p.mode, brightness: p.brightness, speed: p.speed, direction: p.direction
      }, 'preset ' + p.name));
      els.presetRow.appendChild(b);
      presetBtns.set(p.id, b);
    });
  }

  /* ---------------- live preview (approximation of optical results) ---------------- */
  const SPEED_RATES = [2.2, 1.6, 1.15, 0.85, 0.6, 0.42]; // speed 0 fastest .. 5 slowest
  const startAt = performance.now();
  let rafId = 0;
  let lastPaintAt = 0;

  function hslToRgb(h, s, l) {
    h = ((h % 360) + 360) % 360;
    s = Math.max(0, Math.min(100, s)) / 100;
    l = Math.max(0, Math.min(100, l)) / 100;
    const c = (1 - Math.abs(2 * l - 1)) * s;
    const x = c * (1 - Math.abs(((h / 60) % 2) - 1));
    const m = l - c / 2;
    let r = 0, g = 0, b = 0;
    if (h < 60) { r = c; g = x; }
    else if (h < 120) { r = x; g = c; }
    else if (h < 180) { g = c; b = x; }
    else if (h < 240) { g = x; b = c; }
    else if (h < 300) { r = x; b = c; }
    else { r = c; b = x; }
    return [Math.round((r + m) * 255), Math.round((g + m) * 255), Math.round((b + m) * 255)];
  }

  function previewColor(mode, t, row, col, idx, slot, painted) {
    const bri = state.brightness;
    const dim = bri / 4;
    if (mode === 0x14) {
      const rgb = P.hexToRgb(painted || '#000000');
      const k = bri === 0 ? 0.16 : 0.58 + 0.42 * dim;
      return rgb.map((v) => Math.round(v * k));
    }
    if (mode === 0x02 || bri === 0) return [9, 11, 19];
    const dir = state.direction;
    const dsign = dir % 2 === 0 ? 1 : -1;
    const skew = dir >= 2 ? row * 16 : 0;
    const tt = t * (SPEED_RATES[state.speed] || 1);
    let h, s, l;
    switch (mode) {
      case 0x01: // pastel wave
        h = 190 + 110 * (0.5 + 0.5 * Math.sin((col * 4.2 + skew + row * 22) * 0.10 - dsign * tt * 1.15));
        s = 64; l = 52 + 16 * dim;
        break;
      case 0x03: // vivid fixed rainbow
        h = col * 5.5 + row * 38 + idx * 3.7; s = 88; l = 40 + 20 * dim;
        break;
      case 0x04: // cycling rainbow
        h = col * 4.6 + row * 26 + dsign * tt * 72; s = 88; l = 40 + 20 * dim;
        break;
      case 0x05: { // soft breathe (pastel pulse)
        h = 188 + 112 * (0.5 + 0.5 * Math.sin((col * 2.6 + row * 24 + skew) * 0.085 + 0.6));
        s = 54;
        const pulse = 0.72 + 0.28 * Math.sin(tt * 1.8 + col * 0.07 + row * 0.4);
        l = (32 + 24 * pulse) * (0.55 + 0.45 * dim);
        break;
      }
      case 0x06: // rainbow fixed (saved palette)
        h = col * 5.2 + row * 30 + idx * 2.1; s = 74; l = 40 + 18 * dim;
        break;
      case 0x07: { // reactive: dark with sparse purple decaying glows
        const phase = tt * 0.55 + ((idx * 7.31 + slot * 3.17) % 6.283);
        let glow = Math.pow(Math.max(0, Math.sin(phase * 2.3 + (idx % 7))), 10);
        glow = Math.max(glow, Math.pow(Math.max(0, Math.sin(phase * 3.1 + (idx % 5) * 1.7)), 18));
        if (glow < 0.1) return [9, 10, 20];
        return hslToRgb(272 + 20 * glow, 86, (16 + 48 * glow) * (0.42 + 0.58 * dim));
      }
      case 0x08: // bright rainbow
        h = col * 5.2 + row * 32 + idx * 3.1; s = 96; l = 46 + 18 * dim;
        break;
      default:
        return [24, 30, 50];
    }
    return hslToRgb(h, s, l);
  }

  function applyKeyColor(el, rgb) {
    const lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2];
    el.style.backgroundColor = 'rgb(' + rgb[0] + ',' + rgb[1] + ',' + rgb[2] + ')';
    el.classList.toggle('lit', lum > 72);
    el.style.setProperty('--glow', lum > 36
      ? 'rgba(' + rgb[0] + ',' + rgb[1] + ',' + rgb[2] + ',' + Math.min(0.5, lum / 340).toFixed(2) + ')'
      : 'transparent');
  }

  function modeGlow(mode, t) {
    switch (mode) {
      case 0x01: return 'radial-gradient(closest-side, rgba(56,189,248,0.24), rgba(167,139,250,0.14) 55%, transparent 76%)';
      case 0x04: {
        const hue = (t * 36) % 360;
        return 'radial-gradient(closest-side, hsla(' + hue + ',90%,62%,0.32), hsla(' + ((hue + 90) % 360) + ',85%,58%,0.16) 55%, transparent 76%)';
      }
      case 0x05: return 'radial-gradient(closest-side, rgba(45,212,191,0.22), rgba(56,189,248,0.12) 55%, transparent 76%)';
      case 0x07: return 'radial-gradient(closest-side, rgba(168,85,247,0.26), rgba(236,72,153,0.10) 55%, transparent 76%)';
      case 0x03: case 0x06:
        return 'radial-gradient(closest-side, rgba(244,114,182,0.16), rgba(56,189,248,0.14) 55%, transparent 76%)';
      case 0x08: return 'radial-gradient(closest-side, rgba(56,189,248,0.26), rgba(244,114,182,0.18) 55%, transparent 76%)';
      case 0x14: return 'radial-gradient(closest-side, rgba(139,92,246,0.24), rgba(56,189,248,0.12) 55%, transparent 76%)';
      default: return 'radial-gradient(closest-side, rgba(30,41,59,0.5), transparent 75%)';
    }
  }

  function paintPreview(t) {
    const mode = state.mode;
    keyEls.forEach((k, idx) => {
      applyKeyColor(k.el, previewColor(mode, t, k.row, k.col, idx, k.slot, state.slotColors[k.slot]));
    });
    extraEls.forEach((x) => {
      applyKeyColor(x.el, previewColor(mode, t, 6, 8 + (x.slot % 58), x.slot, x.slot, state.slotColors[x.slot]));
    });
    if (els.kbdGlow) els.kbdGlow.style.background = modeGlow(mode, t);
  }

  function isAnimated() {
    return !state.paused && !reducedMotion && state.brightness > 0 && [0x01, 0x04, 0x05, 0x07].indexOf(state.mode) !== -1;
  }

  function frame(now) {
    rafId = 0;
    if (!isAnimated()) return;
    if (now - lastPaintAt >= 33) {
      lastPaintAt = now;
      paintPreview((now - startAt) / 1000);
    }
    rafId = requestAnimationFrame(frame);
  }

  function updatePreviewLoop() {
    if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
    paintPreview(isAnimated() ? (performance.now() - startAt) / 1000 : 0.35);
    if (isAnimated()) rafId = requestAnimationFrame(frame);
  }

  /* ---------------- wiring ---------------- */
  function wireEvents() {
    els.connectBtn.addEventListener('click', () => { connectReal(); });
    els.simBtn.addEventListener('click', () => enableSim('switched to simulation'));

    els.brightness.addEventListener('input', () => {
      state.brightness = Number(els.brightness.value);
      syncControls();
      updatePreviewLoop();
    });
    els.brightness.addEventListener('change', () => pushEffect(controls(), 'brightness'));
    els.speed.addEventListener('input', () => {
      state.speed = Number(els.speed.value);
      syncControls();
      updatePreviewLoop();
    });
    els.speed.addEventListener('change', () => pushEffect(controls(), 'speed'));
    els.direction.addEventListener('change', () => pushEffect(Object.assign({}, controls(), { direction: Number(els.direction.value) }), 'direction'));

    document.querySelectorAll('[data-act]').forEach((b) => {
      b.addEventListener('click', () => {
        const act = b.dataset.act;
        if (act === 'off') pushEffect({ mode: 0x02, brightness: 0, speed: 3, direction: 3 }, 'stealth off');
        else if (act === 'factory') pushEffect({ mode: 0x02, brightness: 1, speed: 3, direction: 3 }, 'factory default');
        else if (act === 'refresh') refreshFromDevice();
      });
    });

    els.motionBtn.addEventListener('click', () => {
      state.paused = !state.paused;
      els.motionBtn.textContent = state.paused ? 'Resume preview' : 'Pause preview';
      els.motionBtn.setAttribute('aria-pressed', state.paused ? 'false' : 'true');
      updatePreviewLoop();
    });

    els.brush.addEventListener('change', savePainter);
    els.fillAll.addEventListener('click', fillAll);
    els.clearAll.addEventListener('click', clearAll);
    els.sendBtn.addEventListener('click', sendColors);
  }

  /* ---------------- init ---------------- */
  async function init() {
    buildModeButtons();
    buildPresets();
    buildKeyboard();
    loadPainter();
    wireEvents();
    if (reducedMotion) {
      state.paused = true;
      els.motionBtn.textContent = 'Preview paused (reduced motion)';
      els.motionBtn.disabled = true;
    } else {
      els.motionBtn.setAttribute('aria-pressed', 'true');
    }
    setChip('off');
    if (realApi) await connectReal();
    else await enableSim('browser preview — simulated device');
    syncControls();
    updatePreviewLoop();
  }

  /* debugging / automation hook */
  window.__k552 = {
    get state() { return state; },
    get sim() { return sim; },
    pushEffect: pushEffect,
    refreshFromDevice: refreshFromDevice,
    enableSim: enableSim,
    previewColor: previewColor
  };

  window.addEventListener('DOMContentLoaded', init);
})();
