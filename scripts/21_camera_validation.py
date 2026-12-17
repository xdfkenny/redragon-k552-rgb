"""Photometric validation: measure the K552's LED output with the webcam.

Writes black/red/green/blue/white per-key frames to the keyboard, captures
webcam frames per phase with ffmpeg, and diffs mean channel values per
region. If the keyboard is in view, this machine-measures:
  1) that per-key custom colors actually RENDER (delta vs black baseline)
  2) the RGB byte order (write 255,0,0 -> red-dominant pixel delta => R first)

Results -> docs/visual_validation.md. Config restored at the end.
"""
import ctypes
import datetime
import json
import subprocess
import sys
import time
from ctypes import wintypes

import pywinusb.hid as pyhid

hid = ctypes.WinDLL("hid")
kernel32 = ctypes.WinDLL("kernel32")
VID, PID = 0x258A, 0x002A
INVALID = -1
CAM = "GoPro Webcam"
BW, BH = 96, 54  # analysis grid (px after scale)


def open_col(tag):
    for d in pyhid.find_all_hid_devices():
        if d.vendor_id == VID and d.product_id == PID and tag in d.device_path.lower():
            h = kernel32.CreateFileW(d.device_path, 0xC0000000 | 0x40000000, 3, None, 3, 0, None)
            if h not in (INVALID, -1):
                return h
    return None


cfg_h = open_col("&col06")
rgb_h = open_col("&col07")
if not cfg_h or not rgb_h:
    print("K552 not found")
    sys.exit(1)


def read_cfg():
    b = ctypes.create_string_buffer(42)
    b[0] = bytes([10])
    return b.raw[:42] if hid.HidD_GetFeature(cfg_h, b, 42) else None


def write_cfg(data):
    payload = bytes(data)
    if payload and payload[0] == 10:
        payload = payload[1:]
    b = ctypes.create_string_buffer(bytes([10]) + payload, 42)
    return bool(hid.HidD_SetFeature(cfg_h, b, 42))


def write_rgb(payload):
    b = ctypes.create_string_buffer(bytes([11]) + bytes(payload), 127)
    return bool(hid.HidD_SetFeature(rgb_h, b, 127))


def custom_solid(rgb, brightness=4):
    write_cfg([0x14, brightness, 3, 3])
    time.sleep(0.15)
    data = []
    for _ in range(42):
        data += list(rgb)
    for _ in range(3):
        write_rgb(data)
        time.sleep(0.05)


def grab_frame(path):
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "dshow", "-rtbufsize", "100M", "-i", f"video={CAM}",
         "-frames:v", "1", path],
        capture_output=True, timeout=30)
    return r.returncode == 0


def frame_grid(path):
    """Return BWxBHx3 mean RGB grid as list of lists [y][x][3]."""
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-i", path, "-vf", f"scale={BW}:{BH}",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, timeout=30)
    raw = r.stdout
    if len(raw) < BW * BH * 3:
        return None
    grid = [[None] * BW for _ in range(BH)]
    idx = 0
    for y in range(BH):
        for x in range(BW):
            grid[y][x] = (raw[idx], raw[idx + 1], raw[idx + 2])
            idx += 3
    return grid


def mean_color(frames):
    """frames: list of grids -> overall mean + best (max-delta) block deltas
    computed against the first argument list being baseline."""
    n = len(frames)
    tot = [0, 0, 0]
    for g in frames:
        for row in g:
            for px in row:
                for c in range(3):
                    tot[c] += px[c]
    cnt = n * BW * BH
    return tuple(t / cnt for t in tot)


def block_means(grids):
    n = len(grids)
    out = [[None] * BW for _ in range(BH)]
    for y in range(BH):
        for x in range(BW):
            s = [0, 0, 0]
            for g in grids:
                px = g[y][x]
                for c in range(3):
                    s[c] += px[c]
            out[y][x] = tuple(v / n for v in s)
    return out


def capture_phase(name, rgb, shots=3):
    print(f"  phase {name}: setting frame + capturing {shots} webcam shots...")
    custom_solid(rgb)
    time.sleep(2.0)  # auto-exposure settle
    grids = []
    for i in range(shots):
        p = rf"D:\keyboard reverse\docs\cam_{name}_{i}.png"
        if grab_frame(p):
            g = frame_grid(p)
            if g:
                grids.append(g)
        time.sleep(0.3)
    return grids


def main():
    orig = read_cfg()
    print("original config:", orig.hex(" "))
    results = {}
    try:
        # warm up the camera
        print("warming up camera...")
        if not grab_frame(r"D:\keyboard reverse\docs\cam_warmup.png"):
            print("FAILED to open webcam - aborting (keyboard untouched)")
            custom_solid((0, 0, 0))
            write_cfg(orig)
            sys.exit(2)
        base_grids = capture_phase("black", (0, 0, 0))
        base_grid = block_means(base_grids)
        base_mean = mean_color(base_grids)
        print(f"  baseline mean RGB: {tuple(round(v, 1) for v in base_mean)}")

        for name, rgb in (("red", (255, 0, 0)), ("green", (0, 255, 0)),
                          ("blue", (0, 0, 255)), ("white", (255, 255, 255))):
            grids = capture_phase(name, rgb)
            gm = block_means(grids)
            gmean = mean_color(grids)
            # per-block delta vs baseline, find max-delta block and its channels
            best = None
            for y in range(BH):
                for x in range(BW):
                    d = [gm[y][x][c] - base_grid[y][x][c] for c in range(3)]
                    mag = sum(abs(v) for v in d)
                    if best is None or mag > best[0]:
                        best = (mag, x, y, d)
            results[name] = {
                "mean_rgb": [round(v, 2) for v in gmean],
                "mean_delta": [round(gmean[c] - base_mean[c], 2) for c in range(3)],
                "max_block_delta": {"at": [best[1], best[2]],
                                    "mag": round(best[0], 1),
                                    "dr_dg_db": [round(best[3][0], 1), round(best[3][1], 1), round(best[3][2], 1)]},
            }
            print(f"  {name}: meanΔ={results[name]['mean_delta']} "
                  f"maxBlockΔ={results[name]['max_block_delta']}")
    finally:
        print("\nrestoring original config...")
        custom_solid((0, 0, 0))
        write_cfg(orig)
        time.sleep(0.8)
        final = read_cfg()
        if final[2] == 0xFF:
            cfg = bytearray(final)
            cfg[2] = orig[2]
            write_cfg(cfg)
            time.sleep(0.5)
            final = read_cfg()
        print("restored:", final.hex(" "), "== original:", final == orig)
        restored = final == orig

    # interpretation
    red = results.get("red", {})
    md = red.get("max_block_delta", {})
    dr, dg, db = md.get("dr_dg_db", [0, 0, 0])
    white_mag = results.get("white", {}).get("max_block_delta", {}).get("mag", 0)
    any_light = max(results.get(k, {}).get("max_block_delta", {}).get("mag", 0) for k in ("red", "green", "blue", "white")) > 8
    if not any_light:
        verdict = "INCONCLUSIVE: no pixel delta detected - keyboard not in camera view (or colors did not render)"
        byte_order = "undetermined"
    elif dr > dg and dr > db and dr > 8:
        verdict = "RENDERING CONFIRMED: red write -> red-dominant pixel delta in view"
        byte_order = "R,G,B confirmed (write 255,0,0 measured as red pixels)"
    elif dg > dr and dg > db and dg > 8:
        verdict = "RENDERING CONFIRMED but byte order is G,R,B (write 255,0,0 measured as green pixels)"
        byte_order = "G,R,B - FLIP set_custom_colors"
    elif db > dr and db > dg and db > 8:
        verdict = "RENDERING CONFIRMED but byte order is B,G,R (write 255,0,0 measured as blue pixels)"
        byte_order = "B,G,R - FLIP set_custom_colors"
    else:
        verdict = "weak/mixed deltas - inspect numbers manually"
        byte_order = "undetermined"

    out = [
        "# Visual validation results (photometric, webcam-measured)",
        "",
        f"- date: {datetime.datetime.now().isoformat(timespec='seconds')}",
        f"- camera: {CAM}, grid {BW}x{BH}, 3 shots/phase averaged",
        f"- config restored: {restored}",
        "",
        "## Measured deltas vs all-black baseline",
        "",
        "```json",
        json.dumps(results, indent=2),
        "```",
        "",
        f"## Verdict: {verdict}",
        f"## Byte order: {byte_order}",
    ]
    with open(r"D:\keyboard reverse\docs\visual_validation.md", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(f"\nVERDICT: {verdict}")
    print(f"BYTE ORDER: {byte_order}")
    print("saved -> docs/visual_validation.md")


if __name__ == "__main__":
    main()
