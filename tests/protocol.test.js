'use strict';
/* Unit tests for the shared K552 protocol/model (run: node --test tests/protocol.test.js). */
const test = require('node:test');
const assert = require('node:assert/strict');
const P = require('../app/protocol.js');

test('applyEffectToConfig clamps and writes the documented offsets', () => {
  const base = P.defaultConfig();
  const out = P.applyEffectToConfig(base, {
    mode: 0x06, brightness: 99, speed: -5, direction: 10, color: [300, -1, 128],
  });
  assert.equal(out.length, P.CFG_LEN);
  assert.equal(out[0], P.CFG_REPORT);
  assert.equal(out[1], 0x06);
  assert.equal(out[2], 4);
  assert.equal(out[3], 0);
  assert.equal(out[4], 3);
  assert.deepEqual(out.slice(5, 8), [255, 0, 128]);
  const clamped = Array.from(out);
  clamped[5] = 0; clamped[6] = 1; clamped[7] = 2;
  const out2 = P.applyEffectToConfig(clamped, { randomColor: true });
  assert.equal(out2[5], 1);
  assert.deepEqual(out2.slice(6, 9), [0, 0, 0]);
});

test('parseConfig reads mode + bounds from a raw 42-byte buffer', () => {
  const cfg = P.defaultConfig();
  cfg[2] = 0xff; // firmware quirk after streaming in custom mode
  const parsed = P.parseConfig(cfg);
  assert.equal(parsed.mode, 0x02);
  assert.equal(parsed.brightness, 4);
  assert.equal(parsed.modeInfo.key, 'dark');
  assert.equal(parsed.raw.length, 42);
});

test('buildRgbChunks packs 3 x 42-key RGB chunks with zero padding', () => {
  const slots = [];
  for (let i = 0; i < 42; i++) slots.push([255, 0, 0]);
  for (let i = 0; i < 10; i++) slots.push([0, 255, 0]);
  const chunks = P.buildRgbChunks(slots);
  assert.equal(chunks.length, 3);
  for (const ch of chunks) assert.equal(ch.length, P.KEYS_PER_WRITE * 3);
  assert.deepEqual(chunks[0].slice(0, 3), [255, 0, 0]);
  assert.deepEqual(chunks[1].slice(0, 3), [0, 255, 0]);
  assert.deepEqual(chunks[2], new Array(P.KEYS_PER_WRITE * 3).fill(0));
});

test('keymap report round-trips through build + parse', () => {
  const slotUsage = P.defaultSlotUsage();
  const raw = P.buildKeymapReport(slotUsage);
  assert.equal(raw.length, P.KEYMAP_LEN);
  assert.equal(raw[0], P.KEYMAP_REPORT);
  const table = P.parseKeymapReport(raw);
  assert.equal(table.length, P.TOTAL_SLOTS);
  for (const slot of Object.keys(slotUsage)) {
    assert.equal(table[Number(slot)].usage, slotUsage[slot], `slot ${slot}`);
    assert.equal(table[Number(slot)].aux, 0x01);
  }
  assert.equal(table[0].usage, 0);
  assert.throws(() => P.parseKeymapReport([1, 2, 3]));
});

test('layout keeps 89 keys over 88 unique slots with an intact TKL shape', () => {
  assert.equal(P.LAYOUT.length, 89);
  assert.equal(new Set(P.LAYOUT.map((e) => e[1])).size, 88);
  assert.ok(P.LAYOUT.every((e) => e.length === 6 && e[1] >= 0 && e[1] < P.TOTAL_SLOTS));
});

test('presets only use optically verified modes and in-range parameters', () => {
  assert.ok(P.PRESETS.length >= 6);
  for (const preset of P.PRESETS) {
    assert.ok(P.MODE_BY_VALUE[preset.mode], `${preset.id} mode`);
    assert.ok(preset.brightness >= 0 && preset.brightness <= 4);
    assert.ok(preset.speed >= 0 && preset.speed <= 5);
    assert.ok(preset.direction >= 0 && preset.direction <= 3);
  }
});

test('colour helpers convert between hex and rgb', () => {
  assert.deepEqual(P.hexToRgb('#ff00aa'), [255, 0, 170]);
  assert.deepEqual(P.hexToRgb('0f8'), [0, 255, 136]);
  assert.deepEqual(P.hexToRgb('nope'), [0, 0, 0]);
  assert.equal(P.rgbToHex(255, 0, 170), '#ff00aa');
});

test('simulated device mirrors IPC responses and the custom-mode brightness quirk', () => {
  const sim = P.createSimDevice();
  assert.deepEqual(sim.readConfig(), { ok: true, data: P.defaultConfig() });
  const keymap = sim.readKeymap();
  assert.equal(keymap.ok, true);
  assert.equal(keymap.data.length, P.KEYMAP_LEN);

  // 41-byte payload (no report id — the transport adds it)
  const payload = new Array(41).fill(0);
  payload[0] = 0x04; payload[1] = 4; payload[2] = 1; payload[3] = 2;
  assert.deepEqual(sim.writeConfig(payload), { ok: true });
  const parsed = P.parseConfig(sim.readConfig().data);
  assert.equal(parsed.mode, 0x04);
  assert.equal(parsed.brightness, 4);
  assert.equal(parsed.speed, 1);
  assert.equal(parsed.direction, 2);

  // stream a red palette while in custom mode -> brightness byte flips to 0xFF
  const custom = new Array(41).fill(0);
  custom[0] = 0x14;
  sim.writeConfig(custom);
  for (const chunk of P.buildRgbChunks([[255, 0, 0]])) {
    assert.deepEqual(sim.streamChunk(chunk), { ok: true });
  }
  assert.equal(sim.readConfig().data[2], 0xff);
  assert.deepEqual(sim.getPalette()[0], [255, 0, 0]);
  assert.deepEqual(sim.getPalette()[1], [0, 0, 0]); // unpainted slot after the first
});

test('BYK901 research profile decodes report 10 and builds report-11 group masks', () => {
  const cfg = P.defaultConfig();
  const b = P.parseBykConfig(cfg);
  assert.equal(b.mode, 2);
  assert.equal(b.modeName, 'Shadow disappear');
  assert.equal(b.group, 2);
  assert.equal(b.speed, 3);
  assert.equal(b.brightness, 3);
  assert.equal(b.custom, false);

  const out = P.applyBykEffect(cfg, { mode: 4, group: 99, speed: 0, brightness: 9 });
  assert.deepEqual(out.slice(1, 5), [4, 15, 1, 5]);
  assert.equal(out[0], P.CFG_REPORT);
  assert.equal(out.length, P.CFG_LEN);
  assert.equal(P.parseBykConfig(out).custom, true);

  const pkt = P.buildBykGroupMask(9, [6, 9, 15, 999, -1]);
  assert.equal(pkt.length, 127);
  assert.equal(pkt[0], P.KEY_RGB_REPORT);
  assert.equal(pkt[1], 9);
  assert.equal(pkt[2 + 6], 7);
  assert.equal(pkt[2 + 15], 7);
  assert.equal(pkt[2 + 0], 0);
  assert.equal(pkt.filter((x) => x === 7).length, 3);

  const sim = P.createSimDevice();
  assert.deepEqual(sim.writeMask(pkt.slice(0, 3)), { ok: false, error: 'bad BYK mask packet' });
  assert.deepEqual(sim.writeMask(pkt), { ok: true });
  assert.equal(sim.lastMask[2 + 9], 7);
});
