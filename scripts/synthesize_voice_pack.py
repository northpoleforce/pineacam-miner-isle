#!/usr/bin/env python3
"""
Reproducible VoxCPM2 Voice Pack Generator for PineaShow.

Generates:
  1. Board-side 48kHz / 16-bit / mono WAV files (with streaming WAV header repair)
  2. Mobile-web 32kbps MP3 files (when ffmpeg + libmp3lame is available)

Usage:
  export MAP_API_KEY="your_openbmb_map_api_key"
  python3 scripts/synthesize_voice_pack.py --output-dir ./audio/generated
  # Optional custom reference voice cloning for encouragement clips:
  python3 scripts/synthesize_voice_pack.py --output-dir ./audio/generated \
    --encourage-ref ./audio/custom/my_ref.wav --encourage-ref-text "参考语音对应的字幕"
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "pineashow"))

from knowledge import GENERAL_ENCOURAGE, STAGE_META
from map_client import MapClient

NAILONG_WAKE_TEXT = "来啦来啦！我是奶龙小助教，哪一关难住你啦？快问我吧！"
NAILONG_CHIME_TEXT = "奶龙在呢，请说！"


def maybe_to_mp3(wav_path: Path, mp3_path: Path) -> bool:
    if not shutil.which("ffmpeg"):
        return False
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    res = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(wav_path), "-ac", "1", "-ar", "24000", "-b:a", "32k", str(mp3_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0 and mp3_path.exists()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "audio" / "generated")
    parser.add_argument("--encourage-ref", type=Path, default=None, help="Optional authorized WAV for zero-shot encourage voice cloning")
    parser.add_argument("--encourage-ref-text", type=str, default="", help="Transcript matching --encourage-ref")
    parser.add_argument("--push-to-board", type=str, default="", help="Optional SSH host alias (e.g. pineacam) to upload WAV pack")
    args = parser.parse_args()

    client = MapClient()
    if not client.ready:
        raise SystemExit("ERROR: Set MAP_API_KEY in environment (or run on a MAP-bound PineaCAM board).")

    wav_root = args.output_dir / "wav"
    mp3_root = args.output_dir / "mobile_mp3"
    for sub in ("praise", "laugh", "encourage", "nailong_qa"):
        (wav_root / sub).mkdir(parents=True, exist_ok=True)

    def gen(rel_wav: str, text: str, style: str = "", ref_wav: str = None, ref_text: str = None):
        dest = wav_root / rel_wav
        print(f"[TTS] Generating {rel_wav} ...", flush=True)
        raw = client.tts_wav(text, ref_wav_path=ref_wav, ref_text=ref_text, style_prefix=style)
        dest.write_bytes(raw)
        mp3_dest = mp3_root / (Path(rel_wav).stem + ".mp3")
        ok_mp3 = maybe_to_mp3(dest, mp3_dest)
        print(f"      -> WAV {len(raw):,} B" + (f" | MP3 {mp3_dest.stat().st_size:,} B" if ok_mp3 else ""), flush=True)
        return dest

    # 1. Praise & Laugh SFX
    gen("praise/praise_kaimen.wav", "真棒！", style="(充满惊喜、极其清脆高亢的可爱赞叹语气)")
    gen("laugh/laugh_nailong.wav", "哈哈哈，齁齁齁哈哈哈哈！", style="(调皮搞怪、魔性爽朗的卡通大笑)")

    # 2. Nailong QA reference anchor + snappy 1.9s wakeup chime
    wake_ref = gen("nailong_qa/nailong_wakeup.wav", NAILONG_WAKE_TEXT, style="(清晰活泼、奶萌元气的卡通小恐龙童声)")
    gen("nailong_qa/nailong_chime.wav", NAILONG_CHIME_TEXT, ref_wav=str(wake_ref), ref_text=NAILONG_WAKE_TEXT)

    # 3. 8 Encouragement clips (zero-shot cloned from --encourage-ref or first generated anchor)
    enc_items = [GENERAL_ENCOURAGE[0]] + [
        (STAGE_META[i]["encourage_clip"], STAGE_META[i]["encourage_text"]) for i in sorted(STAGE_META)
    ] + [GENERAL_ENCOURAGE[1]]

    enc_ref_wav = str(args.encourage_ref) if args.encourage_ref and args.encourage_ref.exists() else None
    enc_ref_txt = args.encourage_ref_text.strip() or None
    for idx, (fname, line) in enumerate(enc_items):
        if enc_ref_wav:
            gen(f"encourage/{fname}", line, ref_wav=enc_ref_wav, ref_text=enc_ref_txt)
        elif idx == 0:
            anchor = gen(
                f"encourage/{fname}",
                line,
                style="(沉稳浑厚、磁性低沉、带着老父亲般幽默反差感的暖心鼓励男声)",
            )
            enc_ref_wav = str(anchor)
            enc_ref_txt = line
        else:
            gen(f"encourage/{fname}", line, ref_wav=enc_ref_wav, ref_text=enc_ref_txt)

    if args.push_to_board:
        host = args.push_to_board
        print(f"[Upload] Pushing WAV pack to {host}:/root/pineashow/audio/ ...", flush=True)
        for sub in ("praise", "laugh", "encourage", "nailong_qa"):
            subprocess.run(["ssh", host, f"mkdir -p /root/pineashow/audio/{sub}"], check=True)
            for wf in sorted((wav_root / sub).glob("*.wav")):
                subprocess.run(["scp", "-q", str(wf), f"{host}:/root/pineashow/audio/{sub}/"], check=True)
        print("[Upload] Done!", flush=True)

    print(f"ALL DONE! WAVs in {wav_root}, Mobile MP3s in {mp3_root}")


if __name__ == "__main__":
    main()
