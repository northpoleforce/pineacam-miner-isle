"""Unit & integration tests for server/qa_gateway.py (audio downsampling fallback + health + WSS room relay)."""
import io
import os
import sys
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

try:
    from fastapi.testclient import TestClient
    import qa_gateway
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


@unittest.skipUnless(HAS_FASTAPI, "fastapi not installed in current Python environment")
class TestQaGateway(unittest.TestCase):
    def test_health_endpoints(self):
        client = TestClient(qa_gateway.app)
        for path in ("/api/health", "/miner-isle/api/health"):
            r = client.get(path)
            self.assertEqual(r.status_code, 200)
            body = r.json()
            self.assertTrue(body["ok"])
            self.assertIn("rooms", body)

    def test_wav_to_mobile_audio_returns_valid_bytes(self):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(b"\x10\x00" * 4800)  # 0.1s @ 48kHz
        out_bytes, mime = qa_gateway.wav_to_mobile_audio(buf.getvalue())
        self.assertGreater(len(out_bytes), 500)
        self.assertIn(mime, ("audio/mpeg", "audio/wav"))

    def test_ws_room_bidirectional_relay(self):
        client = TestClient(qa_gateway.app)
        with client.websocket_connect("/miner-isle/ws/testroom?role=device") as dev:
            p1 = dev.receive_json()
            self.assertEqual(p1["type"], "room.presence")
            with client.websocket_connect("/miner-isle/ws/testroom?role=client") as cli:
                p2 = cli.receive_json()
                p3 = dev.receive_json()
                self.assertEqual(p3["payload"]["devices"], 1)
                self.assertEqual(p3["payload"]["clients"], 1)

                # Client -> Device
                cli.send_json({"type": "game.event", "event": "game.praise"})
                self.assertEqual(dev.receive_json()["event"], "game.praise")

                # Device -> Client
                dev.send_json({"type": "encourage.fired", "payload": {"text": "test"}})
                self.assertEqual(cli.receive_json()["type"], "encourage.fired")


if __name__ == "__main__":
    unittest.main()
