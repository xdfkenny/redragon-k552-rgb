"""Bounded background watchdog: waits for ANY live camera, then machine-measures
the K552's LED rendering photometrically.

Liveness test: grab two frames ~1.2 s apart and diff them. Placeholder images
are synthetic and bit-identical between captures (diff == 0); a real sensor
always has temporal noise (diff > 0).

If a live camera appears, runs the 4-color per-key validation (black baseline,
red, green, blue, white), computes per-block channel deltas, writes
docs/visual_validation.md, restores the keyboard config, and exits.
Exits quietly after MAX_MINUTES if no live camera appears.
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
CAMS = ["GoPro Webcam", "OBS Virtual Camera"]
MAX_MINUTES = 45
POLL_SECONDS = 90
BW, BH = 96, 54
LOG = r"D:\keyboard reverse\docs\watchdog_log.txt"


def log(msg):
    line = f"[{datetime.datetime.now().isoformat(timespec='seconds')}] {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def open_col(tag):
    for d in pyhid.find_all_hid_devices():
        if d.vendor_id == VID and d.product_id == PID and tag in d.device_path.lower():
            h = kernel32.CreateFileW(d.device_path, 0xC0000000 | 0x40000000, 3, None, 3, 0, None)
            if h not in (INVALID, -1):
                return h
    return None


cfg_h = open_col("&col06")
rgb_h = open_col("&col07")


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


def grab_frame(path, cam):
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "dshow", "-rtbufsize", "100M", "-i", f"video={cam}",
         "-frames:v", "1", path],
        capture_output=True, timeout=30)
    return r.returncode == 0


def frame_grid(path):
    r = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-i", path, "-vf", f"scale={BW}:{BH}",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, timeout=30)
    raw = r.stdout
    if len(raw) < BW * BH * 3:
        return None
    idx = 0
    grid = []
    for y in range(BH):
        row = []
        for x in range(BW):
            row.append((raw[idx], raw[idx + 1], raw[idx + 2]))
            idx += 3
        grid.append(row)
    return grid


def grid_diff(a, b):
    tot = 0
    n = BW * BH * 3
    for y in range(BH):
        for x in range(BW):
            for c in range(3):
                tot += abs(a[y][x][c] - b[y][x][c])
    return tot / n


def is_live(cam):
    p1 = r"D:\keyboard reverse\docs\wd_a.png"
    p2 = r"D:\keyboard reverse\docs\wd_b.png"
    if not grab_frame(p1, cam):
        return False, None
    g1 = frame_grid(p1)
    if g1 is None:
        return False, None
    time.sleep(1.2)
    if not grab_frame(p2, cam):
        return False, None
    g2 = frame_grid(p2)
    if g2 is None:
        return False, None
    d = grid_diff(g1, g2)
    return d > 0.05, d  # synthetic placeholders are bit-identical: diff == 0


def measure():
    orig = read_cfg()
    log(f"starting measurement, orig config {orig.hex(' ')}")
    results = {}
    restored = False
    try:
        base = []
        custom_solid((0, 0, 0))
        time.sleep(2.0)
        for i in range(3):
            p = rf"D:\keyboard reverse\docs\wd_black_{i}.png"
            if grab_frame(p, LIVE_CAM):
                g = frame_grid(p)
                if g:
                    base.append(g)
        n = len(base)
        bm = [[tuple(sum(base[k][y][x][c] for k in range(n)) / n for c in range(3))
               for x in range(BW)] for y in range(BH)]
        base_mean = [sum(bm[y][x][c] for y in range(BH) for x in range(BW)) / (BW * BH)
                     for c in range(3)]
        log(f"baseline mean {tuple(round(v, 1) for v in base_mean)}")

        for name, rgb in (("red", (255, 0, 0)), ("green", (0, 255, 0)),
                          ("blue", (0, 0, 255)), ("white", (255, 255, 255))):
            custom_solid(rgb)
            time.sleep(2.0)
            grids = []
            for i in range(3):
                p = rf"D:\keyboard reverse\docs\wd_{name}_{i}.png"
                if grab_frame(p, LIVE_CAM):
                    g = frame_grid(p)
                    if g:
                        grids.append(g)
            n = len(grids)
            if not n:
                continue
            gm = [[tuple(sum(grids[k][y][x][c] for k in range(n)) / n for c in range(3))
                   for x in range(BW)] for y in range(BH)]
            gmean = [sum(gm[y][x][c] for y in range(BH) for x in range(BW)) / (BW * BH)
                     for c in range(3)]
            best = None
            for y in range(BH):
                for x in range(BW):
                    d = [gm[y][x][c] - bm[y][x][c] for c in range(3)]
                    mag = sum(abs(v) for v in d)
                    if best is None or mag > best[0]:
                        best = (mag, x, y, d)
            results[name] = {
                "mean_delta": [round(gmean[c] - base_mean[c], 2) for c in range(3)],
                "max_block": {"at": [best[1], best[2]], "mag": round(best[0], 1),
                              "dr_dg_db": [round(best[3][0], 1), round(best[3][1], 1), round(best[3][2], 1)]},
            }
            log(f"{name}: {results[name]}")
    finally:
        custom_solid((0, 0, 0))
        write_cfg(orig)
        time.sleep(0.8)
        final = read_cfg()
        if final and final[2] == 0xFF and final[1] != orig[1]:
            pass  # mode left custom; brightness marker only appears after leaving custom
        restored = final == orig
        log(f"restored={restored}")

    drdgdb = results.get("red", {}).get("max_block", {}).get("dr_dg_db", [0, 0, 0])
    dr, dg, db = drdgdb
    any_light = any(results.get(k, {}).get("max_block", {}).get("mag", 0) > 8
                    for k in ("red", "green", "blue", "white"))
    if not any_light:
        verdict = "INCONCLUSIVE: no pixel delta even with live camera - keyboard not in view"
        order = "undetermined"
    elif dr > dg and dr > db and dr > 8:
        verdict = "RENDERING CONFIRMED (measured)"
        order = "R,G,B confirmed"
    elif dg > dr and dg > db and dg > 8:
        verdict = "RENDERING CONFIRMED (measured)"
        order = "G,R,B - set_custom_colors must be flipped"
    elif db > dr and db > dg and db > 8:
        verdict = "RENDERING CONFIRMED (measured)"
        order = "B,G,R - set_custom_colors must be flipped"
    else:
        verdict = "weak/mixed deltas - manual inspection needed"
        order = "undetermined"

    out = [
        "# Visual validation results (photometric, webcam-measured by watchdog)",
        "",
        f"- date: {datetime.datetime.now().isoformat(timespec='seconds')}",
        f"- camera: {LIVE_CAM} (live-feed verified by temporal-noise test)",
        f"- grid {BW}x{BH}, 3 shots/phase averaged",
        f"- config restored: {restored}",
        "",
        "```json",
        json.dumps(results, indent=2),
        "```",
        "",
        f"## Verdict: {verdict}",
        f"## Byte order: {order}",
    ]
    with open(r"D:\keyboard reverse\docs\visual_validation.md", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    log(f"DONE. {verdict} | byte order: {order}")


LIVE_CAM = None
log("watchdog started; polling cameras for a LIVE feed "
    f"(max {MAX_MINUTES} min, every {POLL_SECONDS}s)")
deadline = time.time() + MAX_MINUTES * 60
while time.time() < deadline:
    for cam in CAMS:
        live, d = is_live(cam)
        log(f"{cam}: temporal_diff={d if d is not None else 'n/a'} -> {'LIVE' if live else 'placeholder/dead'}")
        if live:
            LIVE_CAM = cam
            measure()
            sys.exit(0)
    time.sleep(POLL_SECONDS)
log("no live camera appeared within the time window - exiting")
