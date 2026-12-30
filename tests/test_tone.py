"""Runs against a simulated pedal; no hardware or network needed."""
import importlib.machinery
import importlib.util
import os
import socket
import tempfile
import threading
import unittest
from pathlib import Path

path = str(Path(__file__).resolve().parents[1] / "tone")
loader = importlib.machinery.SourceFileLoader("tone", path)
spec = importlib.util.spec_from_loader("tone", loader)
tone = importlib.util.module_from_spec(spec)
loader.exec_module(tone)


class FakePedal:
    def __init__(self):
        self.presets = {i: bytes([i]) + f"Preset {i}".encode().ljust(16, b"\0") + bytes(216) + bytes(range(12))
                        for i in range(1, 201)}
        self.index, self.lose_writes, self.sent = 6, False, []

    def open(self):
        ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        threading.Thread(target=self.serve, args=(ours,), daemon=True).start()
        return tone.Pedal(theirs.detach())

    def serve(self, s):
        buf = b""
        with s:
            while r := s.recv(65):
                assert len(r) == 65 and r[0] == 0
                buf += r[2:2 + r[1]]
                n = int.from_bytes(buf[2:4], "little")
                if len(buf) < n + 6:
                    continue
                assert tone.crc16(buf[2:-2]) == int.from_bytes(buf[-2:], "big")
                cmd, p, buf = buf[4], buf[5:-2], b""
                self.sent.append(cmd)
                try:
                    self.answer(s, cmd, p)
                except BrokenPipeError:
                    return

    def answer(self, s, cmd, p):
        def reply(c, data):
            for r in tone.reports(tone.frame(c, data)):
                s.send(r[1:])
        if cmd == tone.READ_ALL:
            for i in range(1, 201):
                reply(tone.PRESET, self.presets[i])
        elif cmd == tone.READ_CURRENT:
            reply(tone.CURRENT, bytes([self.index, 0]) + self.presets[self.index][17:])
        elif cmd == tone.SELECT:
            self.index = p[0]
        elif cmd == tone.STORE:
            if not self.lose_writes:
                self.presets[p[0]] = p
            reply(tone.STORED, p[:1])


def example(**amp):
    modules = {s["name"]: {"on": False, "model": s["models"][0]["name"], "params": {}} for s in tone.CATALOG}
    modules["AMP"] = {"on": True, "model": "J800", "params": {"GAIN": 60, "MST": 80, **amp}}
    return {"preset_name": "Motörhead Ace of Spades", "matched": "x", "summary": "x", "confidence": "high",
            "modules": modules}


class Tests(unittest.TestCase):
    def setUp(self):
        self.pedal = FakePedal()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tone.DATA = Path(tmp.name)

    def play(self, designer=lambda _: example()):
        tone.play("song", self.pedal.open, designer)

    def test_documented_frame(self):
        self.assertEqual(tone.frame(tone.SELECT, b"\x02").hex(), "aa550200960280" + "98")

    def test_saves_only_current_preset_and_undoes(self):
        before = dict(self.pedal.presets)
        self.play()
        new = self.pedal.presets[6]
        self.assertEqual(tone.preset_name(new), "Motorhead Ace of")
        amp = new[17 + 48:17 + 72]
        self.assertEqual((amp[0], amp[2], amp[4], amp[14]), (1, 6, 60, 100))
        self.assertEqual(new[tone.EXP_AT:], before[6][tone.EXP_AT:])
        self.assertEqual({**self.pedal.presets, 6: before[6]}, before)
        tone.undo(self.pedal.open)
        self.assertEqual(self.pedal.presets, before)
        self.assertTrue((tone.DATA / "original-presets.json").exists())

    def test_switching_while_waiting_keeps_the_original_target(self):
        def designer(_):
            self.pedal.index = 9
            return example()
        untouched = self.pedal.presets[9]
        self.play(designer)
        self.assertEqual(self.pedal.presets[9], untouched)
        self.assertEqual(self.pedal.index, 6)

    def test_acknowledged_but_lost_write_is_reported(self):
        self.pedal.lose_writes = True
        with self.assertRaises(tone.ToneError):
            self.play()

    def test_failed_lookup_writes_nothing(self):
        def designer(_):
            raise tone.ToneError("offline")
        with self.assertRaises(tone.ToneError):
            self.play(designer)
        self.assertNotIn(tone.STORE, self.pedal.sent)

    def test_values_are_clamped(self):
        old = self.pedal.presets[1]
        for given, expected in ((999, 100), (-5, 0), ("junk", 50), (float("inf"), 100), (float("nan"), 50)):
            self.assertEqual(tone.build(example(GAIN=given), old)[17 + 48 + 4], expected)

    def test_negative_ranges_are_offset(self):
        t = example(GAIN=85)  # no loudness boost
        t["modules"]["EQ"] = {"on": True, "model": "MOOER G", "params": {"100Hz": -16, "250Hz": 3, "630Hz": 13}}
        eq = tone.build(t, self.pedal.presets[1])[17 + 5 * 24:]
        self.assertEqual((eq[4], eq[6], eq[8]), (0, 19, 29))

    def test_quiet_tones_are_raised_and_hot_ones_are_not(self):
        old = self.pedal.presets[1]
        clean = tone.build(example(GAIN=30), old)
        eq = clean[17 + 5 * 24:]
        self.assertEqual((clean[17 + 48 + 14], eq[0], eq[4]), (100, 1, 16 + 6))
        self.assertEqual(clean[17 + 48 + 4], 30)  # not dirtier
        self.assertEqual(tone.level(clean), clean)
        t = example()
        t["modules"]["AMP"]["model"] = "TRI REC DS"
        hot = tone.build(t, old)
        self.assertEqual((hot[17 + 48 + 14], hot[17 + 5 * 24]), (90, 0))

    def strummer(self, start, db_per_step=1.0):
        """Loudness that follows the average EQ setting of the preset in use."""
        def average():
            w = tone.unpack(self.pedal.presets[self.pedal.index])
            bands = tone.eq_bands(w)
            return sum(w[b] - 16 for b in bands) / len(bands) if w[tone.AT["EQ"]] else 0
        first = average()
        return lambda: start + (average() - first) * db_per_step

    def test_match(self):
        self.play()
        tone.match(pedal=self.pedal.open, listen=lambda: -20.0)  # first use sets the reference
        self.pedal.index = 7
        before = self.pedal.presets[7]
        # The real pedal need not give exactly 1 dB per step.
        for start, per_step in ((-27.0, 1.0), (-12.0, 1.0), (-28.0, 0.6), (-26.0, 1.5)):
            listen = self.strummer(start, per_step)
            tone.match(pedal=self.pedal.open, listen=listen)
            self.assertLessEqual(abs(listen() + 20), 1.5)
            tone.undo(self.pedal.open)
            self.assertEqual(self.pedal.presets[7], before)

    def test_match_puts_the_preset_back_when_loudness_does_not_follow(self):
        tone.match(pedal=self.pedal.open, listen=lambda: -20.0)
        before = dict(self.pedal.presets)
        with self.assertRaises(tone.ToneError):
            tone.match(pedal=self.pedal.open, listen=lambda: -30.0)
        self.assertEqual(self.pedal.presets, before)
        self.assertEqual(tone.history(), [])

    def test_match_keeps_the_eq_shape_at_its_limit(self):
        t = example()
        t["modules"]["EQ"] = {"on": True, "model": "MOOER G", "params": {"100Hz": 10, "250Hz": -4}}
        body = tone.build(t, self.pedal.presets[1])
        shifted, moved = tone.shift_eq(body, 30)
        a, b = tone.unpack(body), tone.unpack(shifted)
        self.assertEqual({b[i] - a[i] for i in tone.eq_bands(a)}, {moved})
        self.assertEqual(max(b[i] for i in tone.eq_bands(b)), 32)

    def test_every_model_encodes(self):
        for slot in tone.CATALOG:
            for m in slot["models"]:
                t = example()
                t["modules"][slot["name"]] = {"on": True, "model": m["name"], "params": {}}
                self.assertEqual(len(tone.build(t, self.pedal.presets[1])), tone.BODY)

    def test_dangerous_commands_are_refused(self):
        with self.pedal.open() as p:
            for cmd in (0x8B, 0xBA, 0xB5):
                with self.assertRaises(ValueError):
                    p.send(cmd)


if __name__ == "__main__":
    unittest.main()
