# Changelog

All notable changes to **PineaShow (`pineacam-miner-isle`)** are documented in this file.

## [1.0.0] - 2026-12-13

### Added
- **On-board PineaShow Server (`pineashow/`)**:
  - `app_main.py`: FastAPI + WebSocket (`:8787`) + optional outbound WSS room relay client for 5G mobile control.
  - `voice_ear.py`: Dual-thread high-priority (`nice -5`) `maix.audio.Recorder` capture + `sherpa-onnx 2.0.4` offline 3.3M INT8 KWS (`奶龙奶龙`) + 14M streaming Chinese ASR with native endpoint detection and live screen partial subtitles.
  - `vision_emotion.py`: 5 FPS AX630C VNPU `yolov8n_face + face_emotion` watcher (`12.96 ms/frame`) with dual-signal frustration fusion and 55s cooldown.
  - `display_ui.py` & `hardware_io.py` & `audio_mgr.py`: 2.4" 640×480 IPS expressive pet stage, 3-button touchscreen bar, `B25` 4-mode mood light, ST `LSM6DSOW` double-tap wake & face-down mute, `CW2015` battery/thermal telemetry, and 4-level priority ALSA player.
  - `map_client.py` & `knowledge.py`: OpenBMB MAP dual-auth client (ECDSA P-256 device binding + Bearer key), `VoxCPM2` SSE `0xFFFFFFFF` WAV header repair, and Miner Isle authoritative KB with ASR homophone auto-correction.
- **Cloud Mobile Gateway (`server/qa_gateway.py`)**:
  - Same-origin `/api/qa` endpoint (`MiniCPM5-15B-A2.5B` + `VoxCPM2` 32kbps MP3 with pure-Python 16kHz WAV fallback, hot-question disk cache, per-IP rate limiting) and bidirectional `/ws/{room}` WSS relay.
- **Frontend Mobile-First SDK (`web-sdk/`)**:
  - Zero-dependency `pineacam.js` & `pineacam.css` with iOS/WeChat gesture-unlocked `AudioContext`, idempotent `decodeAudioData` playback, 320px/390px responsive bottom sheet, and quick-connect tunnel modal.
- **Documentation & Tooling**:
  - Dedicated Notion hardware engineering handbook, architecture guide, API protocol spec, 6-pitfall hardware postmortem, deployment SOP, reproducible voice-pack synthesis script, and GitHub Actions CI.
