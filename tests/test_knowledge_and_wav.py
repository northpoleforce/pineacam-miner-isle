"""Offline unit tests for PineaShow core logic (WAV repair, KB prompt assembly, encourage routing, display wrapping)."""
import io
import struct
import sys
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pineashow"))

from display_ui import _wrap_cn
from knowledge import STAGE_META, build_qa_messages, pick_encourage_clip
from map_client import fix_streaming_wav


class TestPineaShowCore(unittest.TestCase):
    def test_fix_streaming_wav_repairs_0xffffffff_headers(self):
        # Build a valid 16-bit mono WAV then corrupt RIFF & data chunk sizes with 0xFFFFFFFF (VoxCPM2 SSE bug)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(b"\x01\x02" * 480)
        raw = bytearray(buf.getvalue())
        struct.pack_into("<I", raw, 4, 0xFFFFFFFF)
        di = raw.find(b"data")
        struct.pack_into("<I", raw, di + 4, 0xFFFFFFFF)

        repaired = fix_streaming_wav(bytes(raw))
        with wave.open(io.BytesIO(repaired), "rb") as w:
            self.assertEqual(w.getframerate(), 48000)
            self.assertEqual(w.getnchannels(), 1)
            self.assertEqual(w.getnframes(), 480)
            self.assertEqual(len(w.readframes(w.getnframes())), 960)

    def test_stage_meta_covers_all_6_islands(self):
        self.assertEqual(set(STAGE_META.keys()), {0, 1, 2, 3, 4, 5})
        for idx, meta in STAGE_META.items():
            self.assertTrue(meta["encourage_clip"].endswith(".wav"), idx)
            self.assertGreater(len(meta["core"]), 10, idx)

    def test_pick_encourage_clip_alternates_stage_and_general(self):
        clip0, text0 = pick_encourage_clip(stage=2, index=0)
        self.assertEqual(clip0, "mie_04_stage3.wav")
        self.assertIn("Yuma", text0)

        clip1, _ = pick_encourage_clip(stage=2, index=1)
        self.assertIn(clip1, {"mie_01_general.wav", "mie_08_call_nailong.wav"})

    def test_build_qa_messages_includes_context_and_homophone_rule(self):
        msgs = build_qa_messages("为什么照关身司新抄始了", {"view": "stage", "stage": 0, "stageErrors": 2})
        self.assertEqual(len(msgs), 2)
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("语音同音字智能纠错", msgs[0]["content"])
        self.assertIn("第 1 岛", msgs[1]["content"])
        self.assertIn("本关累计已试错次数: 2", msgs[1]["content"])

    def test_wrap_cn_respects_max_chars_and_lines(self):
        lines = _wrap_cn("一二三四五六七八九十" * 4, max_chars=10, max_lines=3)
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(len(ln) <= 10 for ln in lines))


if __name__ == "__main__":
    unittest.main()
