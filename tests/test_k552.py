"""Unit tests for Redragon K552 protocol packet builders and parsers."""
import unittest

import k552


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


if __name__ == "__main__":
    unittest.main()
