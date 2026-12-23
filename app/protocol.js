/*
 * K552 protocol + model — shared by the Electron renderer (browser) and Node tests.
 * Byte offsets mirror k552.py / PROTOCOL.md:
 *   COL06 report 10, 42 bytes: [0]=rid, [1]=mode, [2]=brightness(0-4), [3]=speed(0-5),
 *                              [4]=direction(0-3), [5]=randomColor, [6..8]=r,g,b
 *   COL07 report 11, 127 bytes: 42 keys x RGB, three chunks = 126 slots
 *   COL05 report 9, 505 bytes: 126 x 4-byte records: [?, aux, usage, ?]
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.K552Protocol = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  const VID = 0x258a, PID = 0x002a;
  const CFG_REPORT = 10, CFG_LEN = 42;
  const KEY_RGB_REPORT = 11, KEY_RGB_LEN = 127, KEYS_PER_WRITE = 42;
  const KEYMAP_REPORT = 9, KEYMAP_LEN = 505;
  const TOTAL_SLOTS = 126;

  /* Appearances verified optically on the physical unit (PROTOCOL.md §2). */
  const MODES = [
    { v: 0x01, key: 'wave',     name: 'Pastel wave',   sub: 'Soft multi-colour pastel wave across columns' },
    { v: 0x02, key: 'dark',     name: 'Dark / off-type', sub: 'Factory default — renders dark' },
    { v: 0x03, key: 'vivid',    name: 'Vivid fixed',   sub: 'Vivid fixed per-key rainbow' },
    { v: 0x04, key: 'cycle',    name: 'Rainbow cycle', sub: 'Cycling rainbow sweep' },
    { v: 0x05, key: 'breathe',  name: 'Soft breathe',  sub: 'Soft pastel palette, breathing family' },
    { v: 0x06, key: 'fixed',    name: 'Rainbow fixed', sub: 'Fixed per-key rainbow (saved palette)' },
    { v: 0x07, key: 'reactive', name: 'Reactive',      sub: 'Dark keys + sparse purple decaying glows' },
    { v: 0x08, key: 'bright',   name: 'Rainbow bright', sub: 'Bright per-key rainbow distribution' },
    { v: 0x14, key: 'custom',   name: 'Custom (0x14)', sub: 'Per-key streamed palette (stored, renders dark on this REV)' }
  ];

  const MODE_BY_VALUE = {};
  MODES.forEach(function (m) { MODE_BY_VALUE[m.v] = m; });

  /* TKL layout: [usage|null, defaultSlot, label, row, qcol, width(quarter units)] */
  const LAYOUT = [
    [41,6,"Esc",0,0,4], [58,12,"F1",0,8,4], [59,18,"F2",0,12,4], [60,24,"F3",0,16,4],
    [61,30,"F4",0,20,4], [62,36,"F5",0,24,4], [63,42,"F6",0,28,4], [64,48,"F7",0,32,4],
    [65,54,"F8",0,36,4], [66,60,"F9",0,40,4], [67,66,"F10",0,44,4], [68,72,"F11",0,48,4],
    [69,78,"F12",0,52,4], [70,84,"PSc",0,58,4], [71,90,"SLk",0,62,4], [72,96,"Pau",0,66,4],
    [53,1,"`",1,0,4], [30,7,"1",1,4,4], [31,13,"2",1,8,4], [32,19,"3",1,12,4],
    [33,25,"4",1,16,4], [34,31,"5",1,20,4], [35,37,"6",1,24,4], [36,43,"7",1,28,4],
    [37,49,"8",1,32,4], [38,55,"9",1,36,4], [39,61,"0",1,40,4], [45,67,"-",1,44,4],
    [46,73,"=",1,48,4], [42,79,"BS",1,52,4], [135,70,"Han/Ro",1,56,4], [73,85,"Ins",1,60,4],
    [74,91,"Home",1,64,4], [75,97,"PgUp",1,68,4], [43,2,"Tab",2,0,6], [20,8,"Q",2,6,4],
    [26,14,"W",2,10,4], [8,20,"E",2,14,4], [21,26,"R",2,18,4], [23,32,"T",2,22,4],
    [28,38,"Y",2,26,4], [24,44,"U",2,30,4], [12,50,"I",2,34,4], [18,56,"O",2,38,4],
    [19,62,"P",2,42,4], [47,68,"[",2,46,4], [48,74,"]",2,50,4], [49,80,"\\",2,54,4],
    [76,86,"Del",2,62,4], [77,92,"End",2,66,4], [78,98,"PgDn",2,70,4], [57,3,"Caps",3,0,7],
    [4,9,"A",3,7,4], [22,15,"S",3,11,4], [7,21,"D",3,15,4], [9,27,"F",3,19,4],
    [10,33,"G",3,23,4], [11,39,"H",3,27,4], [13,45,"J",3,31,4], [14,51,"K",3,35,4],
    [15,57,"L",3,39,4], [51,63,";",3,43,4], [52,69,"'",3,47,4], [40,81,"Enter",3,51,9],
    [null,4,"LShift",4,0,9], [29,10,"Z",4,9,4], [27,16,"X",4,13,4], [6,22,"C",4,17,4],
    [25,28,"V",4,21,4], [5,34,"B",4,25,4], [17,40,"N",4,29,4], [16,46,"M",4,33,4],
    [54,52,",",4,37,4], [55,58,".",4,41,4], [56,64,"/",4,45,4], [176,59,"Hanja",4,49,4],
    [null,76,"RShift",4,53,11], [82,94,"Up",4,68,4], [null,5,"LCtrl",5,0,5], [null,11,"LWin",5,5,4],
    [null,17,"LAlt",5,9,4], [44,35,"Space",5,13,20], [null,53,"RAlt",5,33,4], [null,76,"Fn?",5,37,4],
    [101,65,"Menu",5,41,4], [null,77,"RCtrl",5,45,5], [80,89,"Left",5,62,4], [81,95,"Down",5,66,4],
    [79,101,"Right",5,70,4],
  ];

  /* One-tap presets: only optically verified mode ids + parameter bounds. */
  const PRESETS = [
    { id: 'cryo',     name: 'Cryo wave',      mode: 0x01, brightness: 3, speed: 2, direction: 0 },
    { id: 'cycle',    name: 'Rainbow cycle',  mode: 0x04, brightness: 4, speed: 1, direction: 0 },
    { id: 'breathe',  name: 'Soft breathe',   mode: 0x05, brightness: 2, speed: 2, direction: 0 },
    { id: 'vivid',    name: 'Vivid fixed',    mode: 0x03, brightness: 3, speed: 2, direction: 0 },
    { id: 'reactive', name: 'Reactive',       mode: 0x07, brightness: 4, speed: 2, direction: 0 },
    { id: 'bright',   name: 'Rainbow bright', mode: 0x08, brightness: 4, speed: 2, direction: 0 },
    { id: 'stealth',  name: 'Stealth / off',  mode: 0x02, brightness: 0, speed: 3, direction: 3 }
  ];

  function clamp(n, lo, hi) {
    n = Number(n);
    if (!Number.isFinite(n)) n = lo;
    return Math.max(lo, Math.min(hi, Math.round(n)));
  }

  function hexToRgb(hex) {
    let s = String(hex || '').trim().replace(/^#/, '');
    if (s.length === 3) s = s.split('').map(function (c) { return c + c; }).join('');
    if (!/^[0-9a-f]{6}$/i.test(s)) return [0, 0, 0];
    return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)];
  }

  function rgbToHex(r, g, b) {
    return '#' + [r, g, b].map(function (v) {
      return clamp(v, 0, 255).toString(16).padStart(2, '0');
    }).join('');
  }

  /* Pure mirror of k552.apply_effect_to_config (42-byte COL06 buffer incl. report id). */
  function applyEffectToConfig(cfgBytes, opts) {
    opts = opts || {};
    const cfg = Array.from(cfgBytes || []);
    while (cfg.length < CFG_LEN) cfg.push(0);
    if (opts.mode !== undefined && opts.mode !== null) cfg[1] = (Number(opts.mode) || 0) & 0xff;
    if (opts.brightness !== undefined && opts.brightness !== null) cfg[2] = clamp(opts.brightness, 0, 4);
    if (opts.speed !== undefined && opts.speed !== null) cfg[3] = clamp(opts.speed, 0, 5);
    if (opts.direction !== undefined && opts.direction !== null) cfg[4] = clamp(opts.direction, 0, 3);
    if (opts.randomColor !== undefined && opts.randomColor !== null) {
      cfg[5] = opts.randomColor ? 1 : 0;
      cfg[6] = 0; cfg[7] = 0; cfg[8] = 0;
    } else if (opts.color) {
      cfg[5] = clamp(opts.color[0], 0, 255);
      cfg[6] = clamp(opts.color[1], 0, 255);
      cfg[7] = clamp(opts.color[2], 0, 255);
    }
    return cfg.slice(0, CFG_LEN);
  }

  function parseConfig(cfgBytes) {
    const c = Array.from(cfgBytes || []);
    while (c.length < CFG_LEN) c.push(0);
    const mode = c[1] === 0xff ? 0 : c[1];
    return {
      reportId: c[0],
      mode: mode,
      modeInfo: MODE_BY_VALUE[mode] || null,
      brightness: clamp(c[2], 0, 4),
      speed: clamp(c[3], 0, 5),
      direction: clamp(c[4], 0, 3),
      color: [c[5], c[6], c[7]],
      raw: c
    };
  }

  /* Pack up to 126 [r,g,b] tuples into 3 x 126-byte COL07 payloads. */
  function buildRgbChunks(slots) {
    const padded = [];
    for (let i = 0; i < TOTAL_SLOTS; i++) {
      const s = slots && slots[i] ? slots[i] : [0, 0, 0];
      padded.push([s[0] & 0xff, s[1] & 0xff, s[2] & 0xff]);
    }
    const chunks = [];
    for (let chunk = 0; chunk < 3; chunk++) {
      const data = [];
      for (let i = chunk * KEYS_PER_WRITE; i < (chunk + 1) * KEYS_PER_WRITE; i++) {
        data.push(padded[i][0], padded[i][1], padded[i][2]);
      }
      chunks.push(data);
    }
    return chunks;
  }

  /* 505-byte COL05 report -> 126 {usage, aux} entries indexed by slot. */
  function parseKeymapReport(raw) {
    if (!raw || raw.length < KEYMAP_LEN) throw new Error('keymap report too short');
    const table = [];
    for (let k = 0; k < TOTAL_SLOTS; k++) {
      const o = 1 + 4 * k;
      table.push({ usage: raw[o + 2] || 0, aux: raw[o + 1] || 0 });
    }
    return table;
  }

  /* Inverse of parseKeymapReport (used by the simulated device). */
  function buildKeymapReport(slotUsage) {
    const raw = new Array(KEYMAP_LEN).fill(0);
    raw[0] = KEYMAP_REPORT;
    for (let k = 0; k < TOTAL_SLOTS; k++) {
      const usage = slotUsage && slotUsage[k] ? slotUsage[k] : 0;
      if (!usage) continue;
      raw[1 + 4 * k + 1] = 0x01;
      raw[1 + 4 * k + 2] = usage & 0xff;
    }
    return raw;
  }

  /* Default slot -> HID usage map recovered from the static layout (simulation). */
  function defaultSlotUsage() {
    const map = {};
    LAYOUT.forEach(function (e) { if (e[0] !== null) map[e[1]] = e[0]; });
    return map;
  }

  /* -------------------------------------------------------------------------
     BYK901 research profile (dragonize vendor-driver decompile, 2026-12).
     Not verified on this unit; kept alongside the legacy field map so the CLI
     and tests can probe both hypotheses. See RESEARCH-2026-12-23.md.
       report 10 [1] mode hw (1..9), [2] colour group (1..15), [3] speed
       raw (1..5), [4] brightness raw (0..5); report 11 (127 B) =
       [0x0B, group, 7/0 for matrix slots 0..124].
     ------------------------------------------------------------------------- */
  const BYK_MODES = [
    { hw: 1, name: 'Steady' }, { hw: 2, name: 'Shadow disappear' },
    { hw: 3, name: 'Breathing' }, { hw: 4, name: 'Gaming Special Key' },
    { hw: 5, name: 'Marquee effect' }, { hw: 6, name: 'Diagonal transformation' },
    { hw: 7, name: 'Retro snake' }, { hw: 8, name: 'Flowing light and color' },
    { hw: 9, name: 'Stars' }
  ];
  const BYK_CUSTOM_MODE = 4;
  const BYK_GROUP_COUNT = 15;
  const BYK_CUSTOM_GROUPS = [9, 10, 11, 12, 13, 14, 15]; // paint_groups 0x7f00
  const BYK_MATRIX = 0x7e;

  function parseBykConfig(cfgBytes) {
    const c = Array.from(cfgBytes || []);
    while (c.length < CFG_LEN) c.push(0);
    const look = BYK_MODES.find(function (m) { return m.hw === c[1]; });
    return {
      mode: c[1], modeName: look ? look.name : '0x' + c[1].toString(16).toUpperCase().padStart(2, '0'),
      group: c[2], speed: c[3], brightness: c[4], custom: c[1] === BYK_CUSTOM_MODE
    };
  }

  function applyBykEffect(cfgBytes, opts) {
    opts = opts || {};
    const c = Array.from(cfgBytes || []);
    while (c.length < CFG_LEN) c.push(0);
    if (opts.mode !== undefined && opts.mode !== null) c[1] = Number(opts.mode) & 0xff;
    if (opts.group !== undefined && opts.group !== null) c[2] = clamp(opts.group, 1, BYK_GROUP_COUNT);
    if (opts.speed !== undefined && opts.speed !== null) c[3] = clamp(opts.speed, 1, 5);
    if (opts.brightness !== undefined && opts.brightness !== null) c[4] = clamp(opts.brightness, 0, 5);
    return c.slice(0, CFG_LEN);
  }

  function buildBykGroupMask(group, slots) {
    const g = clamp(group, 1, BYK_GROUP_COUNT);
    const pkt = new Array(BYK_MATRIX + 1).fill(0);
    pkt[0] = KEY_RGB_REPORT; // 11
    pkt[1] = g;
    (slots || []).forEach(function (slot) {
      const n = Number(slot);
      if (Number.isInteger(n) && n >= 0 && n < BYK_MATRIX - 1) pkt[2 + n] = 7;
    });
    return pkt;
  }

  /* 42-byte factory-like config for the simulated device. */
  function defaultConfig() {
    const cfg = new Array(CFG_LEN).fill(0);
    cfg[0] = CFG_REPORT;
    cfg[1] = 0x02; // dark / factory default (optically verified)
    cfg[2] = 2; cfg[3] = 3; cfg[4] = 3;
    return cfg;
  }

  /* In-memory stand-in for the HID backend (no keyboard required). Mirrors the
     shape of the Electron IPC responses and the observed firmware quirks. */
  function createSimDevice() {
    let cfg = defaultConfig();
    const keymap = buildKeymapReport(defaultSlotUsage());
    const palette = [];
    for (let i = 0; i < TOTAL_SLOTS; i++) palette.push([0, 0, 0]);
    let chunkCursor = 0;
    return {
      readConfig: function () { return { ok: true, data: cfg.slice() }; },
      writeConfig: function (payload) {
        const p = Array.from(payload || []).slice(0, CFG_LEN - 1);
        while (p.length < CFG_LEN - 1) p.push(0);
        cfg = [CFG_REPORT].concat(p);
        return { ok: true };
      },
      readKeymap: function () { return { ok: true, data: keymap.slice() }; },
      streamChunk: function (chunk) {
        const c = Array.from(chunk || []);
        for (let i = 0; i < KEYS_PER_WRITE; i++) {
          const slot = (chunkCursor % 3) * KEYS_PER_WRITE + i;
          palette[slot] = [c[i * 3] || 0, c[i * 3 + 1] || 0, c[i * 3 + 2] || 0];
        }
        chunkCursor++;
        // firmware quirk observed in PROTOCOL.md §3: streaming in custom mode
        // flips the stored brightness byte to 0xFF
        if (cfg[1] === 0x14) cfg[2] = 0xff;
        return { ok: true };
      },
      getPalette: function () { return palette.map(function (p) { return p.slice(); }); },
      writeMask: function (packet) {
        const pkt = Array.from(packet || []);
        if (pkt.length !== KEY_RGB_LEN || pkt[0] !== KEY_RGB_REPORT) return { ok: false, error: 'bad BYK mask packet' };
        this.lastMask = pkt.slice();
        return { ok: true };
      },
      lastMask: null
    };
  }

  return {
    createSimDevice: createSimDevice,
    VID: VID, PID: PID,
    CFG_REPORT: CFG_REPORT, CFG_LEN: CFG_LEN,
    KEY_RGB_REPORT: KEY_RGB_REPORT, KEY_RGB_LEN: KEY_RGB_LEN, KEYS_PER_WRITE: KEYS_PER_WRITE,
    KEYMAP_REPORT: KEYMAP_REPORT, KEYMAP_LEN: KEYMAP_LEN, TOTAL_SLOTS: TOTAL_SLOTS,
    MODES: MODES, MODE_BY_VALUE: MODE_BY_VALUE, PRESETS: PRESETS, LAYOUT: LAYOUT,
    clamp: clamp, hexToRgb: hexToRgb, rgbToHex: rgbToHex,
    applyEffectToConfig: applyEffectToConfig, parseConfig: parseConfig,
    buildRgbChunks: buildRgbChunks, parseKeymapReport: parseKeymapReport,
    buildKeymapReport: buildKeymapReport, defaultSlotUsage: defaultSlotUsage,
    defaultConfig: defaultConfig,
    BYK_MODES: BYK_MODES, BYK_CUSTOM_MODE: BYK_CUSTOM_MODE, BYK_GROUP_COUNT: BYK_GROUP_COUNT,
    BYK_CUSTOM_GROUPS: BYK_CUSTOM_GROUPS, BYK_MATRIX: BYK_MATRIX,
    parseBykConfig: parseBykConfig, applyBykEffect: applyBykEffect,
    buildBykGroupMask: buildBykGroupMask
  };
});
