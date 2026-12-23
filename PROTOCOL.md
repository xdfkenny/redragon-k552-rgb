# Redragon K552 (K552W-KR) RGB Protocol — Reverse Engineering Notes

**Device:** Redragon K552 Kumara RGB, white (K552W-KR, Korean layout revision)
**USB:** VID `0x258A` (SinoWealth Electronic) PID `0x002A`, bcdDevice varies
**MCU:** SinoWealth SH68F90A (a.k.a. BYK916) — same platform as NuPhy Air60 per
Scrollog's SMK project; Redragon boards are OEM'd by Delux ("DEL" unit id in
the official software).
**USB config:** 2 interfaces — `MI_00` boot keyboard, `MI_01` composite vendor
HID (8 top-level collections).

Everything below was **verified live on the device** (writes persisted and
read back, state changes applied) unless marked *(inferred)*.

---

## 1. HID topology (interface 1, usage page 0xFF00 vendor collections)

| Collection | Report ID | Size (bytes incl. ID) | Access       | Purpose |
|-----------|-----------|----------------------|--------------|---------|
| COL01 | – | IN=2 | read | System Control (power keys) |
| COL02 | – | IN=3 | read | Consumer (media keys) |
| COL03 | 5 | 6 | device silent (err 31) | unknown |
| COL05 | **9** | **505** | **read** | key→LED-slot map |
| COL06 | **10** | **42** | **read+write** | lighting config (live) |
| COL07 | **11** | **127** | **write-only** | per-key RGB stream (42 keys/chunk) |
| COL08 | 12 | 1921 | device silent (err 31) | probably macros |

On Windows the vendor collections expose **no output reports and no usage
page 0xFF1C** (the EVision/Sonix protocol family used by other Redragon
revisions — e.g. 0C45:5004 or 320F:5000 — is *different*). The official
2017-2019 "K552 Control" software writes via `WriteFile` (HidServ.dll), which
cannot work against this descriptor on modern Windows; feature reports are
the working transport here.

---

## 2. Lighting config — COL06, report 10 (42 bytes)

Layout: `[0]=0x0A` (report id), then a config block.

| Offset | Field | Values | Notes |
|--------|-------|--------|-------|
| 0 | report id | `0x0A` | |
| 1 | **mode** | see table | written value applies live |
| 2 | **brightness** | 0..4 | 0=off; `0xFF` marker appears after streaming report-11 data / leaving custom mode |
| 3 | **speed** | 0..5 | 0=fastest, 3=normal, 5=slowest |
| 4 | direction | 0..3 | observed `0x03` |
| 5..41 | zeroed | — | **this revision accepts only bytes 1–4**; bytes 5+ are zeroed by the firmware on every write (verified with marker-byte pattern) — the EVision V2 color/random-color fields do not exist here |

### Mode codes (byte 1)

Evidence key: **EV2** = identical code table to OpenRGB's
`EVisionV2KeyboardController`; **live** = written to this unit and persisted;
**OPTICAL** = rendered appearance confirmed on camera (GoPro feed,
2026-11-18 session).

| Code | Observed appearance (optical) | Evidence |
|------|-------------------------------|----------|
| 0x01 | soft multi-color pastel gradient across columns (wave-type animation) | EV2; live; **OPTICAL** |
| 0x02 | **dark** — no visible light at brightness 4, two snapshots 2 s apart (off-type, sparse/lightning, or keypress-gated — unconfirmed) | EV2; live; **OPTICAL (dark)** — factory default here |
| 0x03 | vivid fixed per-key rainbow distribution | EV2; live; **OPTICAL** |
| 0x04 | cycling rainbow | EV2; live; **OPTICAL** |
| 0x05 | soft pastel distribution (weaker than 3 — breathing family, caught mid-fade) | EV2; live; **OPTICAL** |
| 0x06 | fixed per-key rainbow (static with default palette) | EV2; live; **OPTICAL** |
| 0x07 | keys dark with sparse purple decaying glows (reactive/ripple family, idle) | EV2; live; **OPTICAL** |
| 0x08 | bright per-key rainbow distribution | EV2; live; **OPTICAL** |
| 0x0A..0x12 | more effects | EV2 (not probed individually) |
| 0x14 | **custom (per-key)** — renders DARK on this unit: the saved custom palette is empty and the report-11 stream does **not** modify it (see §3) | live; **OPTICAL (dark)** |
| 0xFF | direct / software-controlled | EV2 |

Key rules learned (live + optical):
- Config writes apply **only bytes 1–4** (mode/brightness/speed/direction);
  the firmware **zeroes bytes 5+** of the 42-byte report — the mode *color*
  field of the EV2 layout does not exist in this revision's config write.
- Modes 3/5/6/8 render from a **saved per-key palette** (the default rainbow
  distribution). That palette is not modifiable via report 10, report 11
  streams, or the keymap report's spare bytes (all tested; see §8).
- Entering mode `0x14` via config write works; streaming colors flips
  brightness to `0xFF`, and a second config write inside custom mode *does*
  stick (`brightness=4` verified), yet the palette still renders empty.

Note: config writes while in custom mode are **ignored** (write returns OK but
state doesn't change until re-written shortly after / mode left).

---

## 3. Per-key RGB — COL07, report 11 (127 bytes, write-only)

```
byte 0     : report id 0x0B
bytes 1..126: RGB triplets for 42 consecutive LED slots (R,G,B byte order)
```

- Write 3 chunks sequentially to cover all **126 slots** (3 × 42).
- Enter **mode 0x14** (custom) via the config report first; the streamed
  colors then render. Leaving custom mode restores onboard effects.
- GET_FEATURE on this report fails (err 31) — it is write-only.
- Exact chunk addressing (auto-advancing write cursor vs page counter) not yet
  disambiguated visually — sequential 42-key chunks are the working usage.
- Byte order: implemented as **R,G,B**, matching OpenRGB's `EVisionV2KeyboardController::SetLedsDirect`
  (`buffer[j+0]=R, +1=G, +2=B`) — an implementation human-validated upstream on
  real SinoWealth-keyboard hardware — plus the SignalRGB EVision plugin for the
  same family.
- **Custom-mode rendering (optically tested 2026-11-18 with live GoPro feed):**
  the report-11 stream is *accepted* (write OK, brightness flips to `0xFF`)
  but the palette renders **empty/dark** even after re-asserting
  `brightness=4` inside custom mode, and even after pinning the colorset
  selector byte (config byte 26 = 0). Conclusion: on this firmware the saved
  per-key palette is **not** loaded through report 11 — it is written through
  the official checksummed-packet protocol (output reports, blocked on this
  HID descriptor under Windows). The per-key custom path via raw feature
  reports is therefore a **dead end on this revision**; onboard modes remain
  fully controllable (report 10).
- **Vendor software non-functional on this system (2026-11-18):** the user's
  installed `C:\Program Files (x86)\Redragon K552RGB-1 K552RGB-2 Mechanical
  Keyboard\` (exe dated 2021-05, ships the byte-identical `HidServ.dll`
  md5 `0464773a…`) launches and exits silently within seconds — no window,
  no device interaction. This explains why the saved custom palette on the
  unit is empty: the vendor tooling cannot reach this keyboard on modern
  Windows, and per-key custom color was never usable via stock software.

---

## 4. Key→slot map — COL05, report 9 (505 bytes, read-only)

```
byte 0      : report id 0x09
bytes 1..504: 126 records × 4 bytes [byte0][byte1][usage][0x00]
```

- **Record index = LED slot number** (0..125). Slot k is addressed by RGB
  triplets at position k of the report-11 stream.
- `usage` = HID keyboard usage of the key lighting that slot.
- `byte1` = aux value, nonzero (0x01,0x02,0x04,0x08,0x10,0x20,0x40) on ~7
  records — modifier/secondary slots (LCtrl/LShift rows, Fn, RCtrl/RAlt,
  Korean special keys).
- Custom codes: `0x01`=LCtrl?, `0x02`=LShift?, `0x08`=LWin?, `0x04`=RWin?,
  `0x10`=RShift?, `0x20`=Fn?, `0x40`=RAlt?, `0xB0` = Korean Hanja/convert,
  `0x87` = Han/Ro key — consistent with the **KR** (Korean) layout.
- Slots 102..124 carry **numpad usages** (0x53..0x63) — placeholder addresses
  on this TKL board.
- Column-major order: `,Tab,Caps,Shift,Ctrl | Esc,1,Q,A,Z,Win | F1,2,W,S,X | …`

---

## 5. Official software internals ("K552 Control", 2017-2019)

- `HidServ.dll` exports `Init/RequestWrite/RequestWriteOne/RequestGetFeature/…`,
  resolves dynamically via `LoadLibraryW("HidServ.dll")` + `GetProcAddress`.
- Packet checksum (exe `0x4355E0`): 16-bit **table-driven** checksum over the
  12-byte header + payload, table at exe `0x655FA8`, chained
  `Σ table[byte]` with even/odd accumulators.
- Command header: `0F 00 00 00 | 45 0C 04 51 | <cmd-specific dword>`
  e.g. lighting = `1C FF 92 00`.
- Unit ids seen: "DEL" (Delux), "TATS" (→STATUS), "SNOC" (→CONS),
  "LRTC" (→CTRL).
- Response validation in exe: `resp[3] == cmd` and `resp[7] ∉ {0xFE, 0xFF}`,
  ≤3 retries with 10 ms sleep — the same `[3]=cmd echo, [7]=status` layout as
  the EVision V2 family, though this firmware doesn't use that transport.

## 6. Prior art used

- OpenRGB `EVisionKeyboardController` / `EVisionV2KeyboardController`
  (protocol shape: `[rid][chk16][cmd][len][off16][status][data]`, commands
  0x01-0x13, mode table, brightness 0-4, speed 0-5).
- SignalRGB plugin `taqee/signalrgb-redragon-k552-rgb2` (320F:5000 revision —
  usage page 0xFF1C — confirmed our device is the *other* family).
- LeandroSQ/redragon-rgb-controller (0C45:5004 Sonix revision).
- Scrollog/smk-reddragon-k552-brb (MCU identification: SH68F90A/BYK916).
- drix10/keystroke-llm notes (258a:002a in same protocol family, 128-slot
  buffer, 10 Hz keepalive on the EVision-style transport).

## 7. Tools in this workspace

| Path | Purpose |
|------|---------|
| `k552.py` | Controller library + CLI (info/mode/brightness/speed/color/custom/keymap) |
| `scripts/01..18_*.py` | Step-by-step RE scripts (enumerate, probe, disasm, sweeps) |
| `docs/` | Probe dumps: `keymap_report9.bin`, `probe_results.txt`, `caps_dump.txt`, … |
| `prior-art/` | Downloaded reference sources |
| `downloads/k552control/` | Official software (untrusted, inspection only) |

## 8. Optional optical confirmation + remaining unknowns

**Evidence status:** the protocol is established by live firmware validation
plus convergence with upstream-validated implementations of the same family
(OpenRGB EVision V2, SignalRGB EVision plugins). Mode appearances for codes
0x01–0x08 and 0x14 were **optically confirmed on camera** (GoPro live feed +
computer-use screenshots, 2026-11-18). Remaining unknowns:

- [x] **Raw-USB investigation (2026-11-18, usbipd-win + WSL2 + pyusb):** the
      keyboard was attached to a Linux VM and probed with raw control
      transfers on interface 1. Complete matrix: GET/SET_REPORT on **report
      ID 4 STALL in every direction/size** (feature & output, 42/64/65 B) —
      the EVision-V2 "report ID 4" protocol claimed by third parties for
      258a:002a does **not** exist in this firmware build. GET_FEATURE(10)
      only responds at exactly 42 bytes. Config report stores only bytes
      1–4 (bytes 5–41 forced to zero, marker-verified across 5–41).
      Keymap experiments were reverted (verified byte-identical restore).
- [ ] **Per-key custom palette**: the saved palette (mode 0x14) is written by
      the vendor protocol, which needs output reports (absent from this
      descriptor) — unreachable from Windows with stock firmware. Paths
      forward: SMK/QMK firmware replacement, or decoding the vendor 64-byte
      lighting payload builders from the vendor exe AND finding a transport
      (e.g. Linux host via usbipd, replaying SET_REPORT with the ids the
      firmware accepts: 5/9/10/11/12 — untested against vendor packets).
- [ ] Mode `0x02` appearance is dark at brightness 4 — could be an off-type,
      sparse/lightning, or keypress-gated effect (needs physical keypresses
      while watching).
- [ ] Modes `0x07`/`0x08` full behavior needs physical keypresses (only idle
      state observed).
- [ ] Chunk addressing on report 11 (auto-advancing cursor vs page byte)
- [ ] Reports 5 / 12 (COL03/COL08) — firmware returns err 31 on read; SET
      direction untested with meaningful payloads.
- [ ] Macros area (report 12 / COL08, 1921 B) — unexplored

If a human at the keyboard wants to test keypress-gated modes, run:

```
python k552.py mode 7     (or 2)   then type on the keyboard and watch
```


---

## 9. CUSTOM FIRMWARE (SMK) EXPERIMENT — 2026-11-18

Tested flashing [Scrollog's SMK firmware](https://github.com/Scrollog/smk-reddragon-k552-brb)
(SDCC-built, targets SH68F90A) built for the `redragon-k552` target
(enumerates as `1209:5552` "SMK Keyboard").

### What happened

1. Stock firmware backed up FIRST via sinowisp (see §5): firmware
   (MD5 `cbd196b7e04e4f500883f6bed39b3c81`, 61440 B), bootloader
   (MD5 `3e0ebd0c440af5236d7ff8872343f85d` — the *common* SinoWealth ISP
   bootloader shared with NuPhy Air60/Aula F75/E-Yooso Z11 etc.), full 64 KiB.
2. Flashed a SMK build → booted as `1209:5552`, RGB effects ran (verified on
   camera), **but typing was broken** (keys shifted: Enter→3, ñ→h): the
   fork's `kbdef.h` matrix row mapping (R0=P7_0, R1=P7_1, R2=P7_2, R3=P7_3,
   R4=P5_3, R5=P5_4) did not match this unit's matrix, and an experimental
   re-mapping (R0=P7_1, R1=P7_2, R2=P7_3, R5=P7_0) also produced wrong
   typing. The true matrix row→pin map must be decoded from the stock
   firmware binary before a correct SMK build is possible.
3. **Stock restored over USB** (see procedure below). Typing verified
   normal by the user.

### USB firmware switching — both directions work WITHOUT hardware

| Direction | Procedure |
|-----------|-----------|
| stock → SMK | `sinowisp write --force --platform sh68f90 --vendor_id 0x258a --product_id 0x002a --isp_iface_num 1 --isp_report_id 5 smk.hex` (the running stock firmware implements the ISP flash protocol on SET_FEATURE(col03, report 5) in normal mode) |
| SMK → stock | send `HidD_SetFeature(col01, report 5, [05 75 00 00 00 00])` to the SMK COL01 collection — SMK's `isp_jump()` (usb.c: EP0_OUT_BUF[0]==0x05 && [1]==0x75) jumps to the bootloader with A=0x5A (forced ISP mode); **immediately** run `sinowisp write -r 120 ... k552_stock_firmware.hex` — the bootloader re-initializes USB as 258a:002a after a few seconds and sinowisp's retry loop catches it |

The stock firmware backup is at `backups/k552_stock_firmware_20251118.hex`
(+ bootloader and full-flash dumps). Keep these safe.

### Caveats

- The SMK build used here had DEBUG instrumentation and the stock keymap
  matrix question unresolved. A correct SMK build needs the true matrix
  row→pin mapping (decode from the stock firmware binary, `k552_stock_full.hex`).
- After switching to stock, brightness may read 4 (settings carried in
  flash) — reset with a config write if you want the 1 default.

---

## 10. PER-KEY CUSTOM — FINAL VERDICT (2026-11-18, optical)

Exhaustive test of every remaining hypothesis with camera verification:

| Hypothesis | Test | Result |
|---|---|---|
| Config bytes 5–41 store colors/mode-color | marker bytes at offsets 5–14 and 15–41, read-back | **all forced to zero** — config writable area = bytes 1–4 only |
| Keymap record byte0/byte1 = per-key palette (mode 0x14) | wrote 255 across all 126 records in custom mode; camera check | **dark — no render**; keymap bytes are not a color channel (writes persist, restore verified) |
| Keymap byte0/byte1 = green channel variant | byte1=255 across all records | same dark result |
| Vendor lighting protocol inside feature reports 11/12 | SET untested with vendor frames (frames not decoded — exe callers are virtual-dispatched) | open, but requires decoding the vendor 64-byte payload format from the exe (callers of send fn 0x43EE40 use vtable dispatch — needs deeper RE) |

**Verdict:** the per-key palette for mode 0x14 lives in an internal store the
stock firmware does not expose through any tested HID surface. True per-key
custom requires either (a) SMK/QMK custom firmware (needs the stock
binary's matrix row map decoded first — see §9), or (b) implementing the
vendor 64-byte lighting packets over a transport that accepts them.

Current delivered state: onboard modes/brightness/speed/direction fully
controllable (Electron app + k552.py); stock firmware fully backed up and
restorable; USB firmware switching (stock↔SMK) documented and verified.

---

## 11. RESEARCH UPDATE — 2026-12-23 (external prior art; NOT verified on this unit)

Full notes and links: [`RESEARCH-2026-12-23.md`](RESEARCH-2026-12-23.md). While the keyboard
was away, newer public reverse-engineering was reviewed; two items matter:

1. **dragonize vendor-driver model (`BYK901`, `K552-KR`, 258a:002a).**
   <https://github.com/vitormoreiradesenvolvedor/dragonize> models our exact id as a
   BYK901 OemDrv keyboard (`src/models_data.rs` `KB75`, build `c755de9a`) and reports a
   field map that *differs* from §2:

   | byte (after id) | §2 map | dragonize BYK901 map |
   |---|---|---|
   | `[1]` | mode `0x01..0x14` | mode hw `1..9` (Steady, Shadow disappear, Breathing, **4 = Gaming Special Key (custom)**, Marquee effect, Diagonal transformation, Retro snake, Flowing light and color, Stars) |
   | `[2]` | brightness 0–4 | colour group 1–15 |
   | `[3]` | speed 0–5 | speed raw 1–5 |
   | `[4]` | direction 0–3 | brightness raw 0–5 |

   Report 11 in that model is **not** an RGB stream but a 127-byte group mask sent only in
   hw mode 4 on a custom group: `[0x0B, group (1..15), 7 if matrix slot m lit else 0 × 125]`
   (paintable wire groups 9..15, `paint_groups 0x7f00`; default group 0 keys = Esc, W, A, S,
   D, arrows). Report 12 is a 1920-byte macro area (`0xc0`-byte records, 3 bytes/event,
   10 buffers). The model comes from decompiled drivers/emulation, the project is in a
   testing phase, and its only hardware-tested keyboard is a mouse — but the byte sizes
   (42 / 127 / 1921) match our collections exactly. Our GoPro optical table in §2
   disagrees, so this is a **hypothesis to test**, not a replacement.

2. **SMK firmware v2** — the old §9 link moved to
   <https://github.com/Scrollog/redragon-k552-smk-firmware>
   (upstream <https://github.com/carlossless/smk> now lists `redragon-k552`).
   Docs: `docs/keyboards/redragon-k552.md`, `redragon-k552-app.md`; Windows app
   <https://github.com/Scrollog/redragon-k552-smk-app> (keys, Fn layers, effects,
   **per-key colours**, macros). Version 2 is on a real **K552 ABNT2** (SH68F90A/BYK916):
   firmware/flash read-back, SignalRGB colours, lock LEDs verified on hardware; app
   commands/layers/macros tested in their emulator. Pins: rows P7.0–P7.3, P5.3, P5.4;
   columns P5.0–P5.2, P3.5–P3.0, P2.5–P2.0, P1.5/P1.4; LED rows P6.x/P4.x/P0.x (see docs).
   **Our unit is K552W-KR (Korean layout), not ABNT2** — do not flash the ABNT2 build
   blindly; a KR layout + fresh verified backup would be required for a port.

Our new offline-testable helpers live in `k552.py` (`byk-info`, `byk-light`, `byk-game`,
`writecfg`, all with `--sim`) and `app/protocol.js` (`parseBykConfig`, `applyBykEffect`,
`buildBykGroupMask`), with tests in `tests/`.
