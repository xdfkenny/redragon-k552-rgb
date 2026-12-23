"""Unit tests for Redragon K552 protocol packet builders and parsers."""
import subprocess
import sys
import unittest
from pathlib import Path

import k552

ROOT = Path(__file__).resolve().parent.parent


class TestK552Protocol(unittest.TestCase):
    def test_hex_rgb(self) -> None:
        self.assertEqual(k552.hex_rgb("#ff00aa"), (255, 0, 170))
        self.assertEqual(k552.hex_rgb("00ff10"), (0, 255, 16))
        with self.assertRaises(ValueError):
            k552.hex_rgb("fff")

    def test_apply_effect_clamps_values(self) -> None:
        base = bytes([k552.CFG_REPORT]) + bytes(k552.CFG_LEN - 1)
        out = k552.apply_effect_to_config(
            base,
            mode=k552.MODES["static"],
            brightness=99,
            speed=-5,
            direction=10,
            color=(300, -1, 128),
        )
        self.assertEqual(len(out), k552.CFG_LEN)
        self.assertEqual(out[1], 0x06)
        self.assertEqual(out[2], 4)
        self.assertEqual(out[3], 0)
        self.assertEqual(out[4], 3)
        self.assertEqual((out[5], out[6], out[7]), (255, 0, 128))

    def test_apply_effect_random_color_clears_rgb(self) -> None:
        base = bytearray(k552.CFG_LEN)
        base[6], base[7], base[8] = 10, 20, 30
        out = k552.apply_effect_to_config(base, random_color=True)
        self.assertEqual(out[5], 1)
        self.assertEqual(tuple(out[6:9]), (0, 0, 0))

    def test_build_rgb_chunks_packs_three_chunks(self) -> None:
        slots = [(255, 0, 0)] * 42 + [(0, 255, 0)] * 10
        chunks = k552.build_rgb_chunks(slots)
        self.assertEqual(len(chunks), 3)
        for ch in chunks:
            self.assertEqual(len(ch), k552.KEYS_PER_WRITE * 3)
        self.assertEqual(chunks[0][:3], bytes([255, 0, 0]))
        self.assertEqual(chunks[1][:3], bytes([0, 255, 0]))
        self.assertEqual(chunks[2], bytes(k552.KEYS_PER_WRITE * 3))

    def test_parse_keymap_report(self) -> None:
        raw = bytearray(k552.KEYMAP_LEN)
        raw[0] = k552.KEYMAP_REPORT
        # slot 0: aux=0x01, usage=0x04 ('A')
        raw[1 + 1] = 0x01
        raw[1 + 2] = 0x04
        table = k552.parse_keymap_report(raw)
        self.assertEqual(len(table), k552.TOTAL_SLOTS)
        self.assertEqual(table[0], (0x04, 0x01))
        with self.assertRaises(ValueError):
            k552.parse_keymap_report(b"\x09\x00")


class TestPresetsAndSimulator(unittest.TestCase):
    def test_presets_reference_valid_modes_and_bounds(self) -> None:
        self.assertGreaterEqual(len(k552.PRESETS), 6)
        modes = set(k552.MODES.values())
        for name, p in k552.PRESETS.items():
            self.assertIn(p["mode"], modes, name)
            self.assertIn(p["brightness"], range(5), name)
            self.assertIn(p["speed"], range(6), name)
            self.assertIn(p["direction"], range(4), name)
            self.assertTrue(p["label"])

    def test_preset_effect_returns_effect_kwargs(self) -> None:
        self.assertEqual(k552.preset_effect("cycle"),
                         {"mode": 0x04, "brightness": 4, "speed": 1, "direction": 0})
        with self.assertRaises(ValueError):
            k552.preset_effect("nope")

    def test_sim_device_round_trip(self) -> None:
        sim = k552.SimK552()
        raw = sim.read_config()
        self.assertEqual(len(raw), k552.CFG_LEN)
        self.assertEqual(raw[1], 0x02)  # factory default is dark
        self.assertEqual((raw[2], raw[3], raw[4]), (2, 3, 3))

        sim.set_effect(**k552.preset_effect("vivid"))
        self.assertEqual(sim.read_config()[1:5], bytes([0x03, 3, 2, 0]))

        keymap = sim.keymap_table()
        self.assertEqual(len(keymap), k552.TOTAL_SLOTS)
        self.assertEqual(keymap[9][0], 0x04)   # slot 9 = A
        self.assertEqual(keymap[6][0], 0x29)   # slot 6 = Esc

        self.assertTrue(sim.set_custom_colors([(255, 0, 0)] * k552.TOTAL_SLOTS))
        cfg = sim.read_config()
        self.assertEqual(cfg[1], k552.MODES["custom"])
        self.assertEqual(cfg[2], 0xFF)  # quirk: streaming flips the stored brightness
        self.assertEqual(sim.palette[0], (255, 0, 0))
        self.assertEqual(sim.palette[-1], (255, 0, 0))

    def test_sim_keymap_layout_is_sparse_and_well_formed(self) -> None:
        raw = k552.build_sim_keymap()
        self.assertEqual(len(raw), k552.KEYMAP_LEN)
        self.assertEqual(raw[0], k552.KEYMAP_REPORT)
        table = k552.parse_keymap_report(raw)
        mapped = [row for row in table if row[0]]
        self.assertEqual(len(mapped), len(k552.DEFAULT_SLOT_USAGE))
        self.assertGreaterEqual(len(mapped), 80)

    def test_cli_sim_runs_without_hardware(self) -> None:
        r = subprocess.run(
            [sys.executable, str(ROOT / "k552.py"), "--sim", "preset", "cycle"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("[sim]", r.stdout)
        self.assertIn("preset cycle", r.stdout)
        self.assertIn("mode 0x04", r.stdout)

        listing = subprocess.run(
            [sys.executable, str(ROOT / "k552.py"), "presets"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(listing.returncode, 0, listing.stderr)
        self.assertIn("cryo", listing.stdout)
        self.assertIn("stealth", listing.stdout)


class TestByk901ResearchProfile(unittest.TestCase):
    """Alternative report-10/11 field map from the vendor driver decompile (see RESEARCH-2026-12-23.md)."""

    def test_parse_and_apply_byk_fields(self) -> None:
        cfg = k552.SimK552.default_config()
        b = k552.parse_byk_config(cfg)
        self.assertEqual((b["mode"], b["mode_name"], b["group"], b["speed"], b["brightness"]), (2, "Shadow disappear", 2, 3, 3))
        self.assertFalse(b["custom"])
        out = k552.apply_byk_effect(cfg, mode=4, group=99, speed=0, brightness=9)
        self.assertEqual(out[1:5], bytes([4, 15, 1, 5]))
        self.assertTrue(k552.parse_byk_config(out)["custom"])
        self.assertEqual(out[0], k552.CFG_REPORT)
        self.assertEqual(len(out), k552.CFG_LEN)

    def test_group_mask_report_11(self) -> None:
        pkt = k552.build_byk_group_mask(9, [6, 9, 15, 999, -1])
        self.assertEqual(len(pkt), 127)
        self.assertEqual((pkt[0], pkt[1]), (k552.KEY_RGB_REPORT, 9))
        self.assertEqual(pkt[2 + 6], 7)
        self.assertEqual(pkt[2 + 9], 7)
        self.assertEqual(pkt[2 + 15], 7)
        self.assertEqual(pkt[2 + 0], 0)
        self.assertEqual(sum(1 for x in pkt[2:] if x == 7), 3)
        empty = k552.build_byk_group_mask(0, [])
        self.assertEqual(empty[1], 1)  # clamped to 1..15
        sim = k552.SimK552()
        self.assertTrue(sim.write_game_mask(pkt))
        self.assertEqual(sim.last_mask[2 + 9], 7)
        with self.assertRaises(ValueError):
            sim.write_game_mask(pkt[:10])

    def test_resolve_byk_slots_matches_default_custom_keys(self) -> None:
        table = k552.parse_keymap_report(k552.build_sim_keymap())
        slots = k552.resolve_byk_slots(table, ["esc", "w", "a", "s", "d", "up", "left", "down", "right"])
        # dragonize KB75 gaoshou_keys group 0: Esc, W, A, S, D + arrows
        self.assertEqual(sorted(slots), [6, 9, 14, 15, 21, 89, 94, 95, 101])
        self.assertEqual(sorted(k552.resolve_byk_slots(table, ["0x04", "slot:6"])), [6, 9])
        with self.assertRaises(ValueError):
            k552.resolve_byk_slots(table, ["definitely-not-a-key"])

    def test_cli_byk_commands_sim(self) -> None:
        def run(*args):
            return subprocess.run([sys.executable, str(ROOT / "k552.py"), "--sim", *args],
                                  capture_output=True, text=True, check=False)

        info = run("byk-info")
        self.assertEqual(info.returncode, 0, info.stderr)
        self.assertIn("BYK901", info.stdout)
        self.assertIn("Shadow disappear", info.stdout)

        light = run("byk-light", "--mode", "4", "--group", "9", "--speed", "1", "--brightness", "5")
        self.assertEqual(light.returncode, 0, light.stderr)
        self.assertIn("ok - BYK901 mode 4 (Gaming Special Key) group 9 speed 1 brightness 5", light.stdout)

        game = run("byk-game", "9", "esc", "w", "a", "s", "d")
        self.assertEqual(game.returncode, 0, game.stderr)
        self.assertIn("lit 5 slot(s)", game.stdout)
        self.assertIn("report 11", game.stdout)

        restore_hex = "0a0409050500" + "00" * 36
        restore = run("writecfg", restore_hex)
        self.assertEqual(restore.returncode, 0, restore.stderr)
        self.assertIn("read-back matches: True", restore.stdout)


if __name__ == "__main__":
    unittest.main()
