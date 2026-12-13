# 音频资产目录规范与自定义/音色克隆指南

出于开源合规与仓库轻量化最佳实践，本 GitHub 仓库**不包含任何第三方版权音视频或个人语音二进制文件**。

## 1. 板端音频目录结构（`/root/pineashow/audio/`）

| 路径 | 推荐格式 | 用途 |
|---|---|---|
| `praise/praise_kaimen.wav` | 48kHz / 16-bit / Mono WAV（~0.6–2s） | 答对 / 通关赞美音效 |
| `laugh/laugh_nailong.wav` | 48kHz / 16-bit / Mono WAV（~1.5–2.5s） | 答错 / 超时嘲讽大笑音效 |
| `encourage/mie_01_general.wav` … `mie_08_call_nailong.wav` | 48kHz / 16-bit / Mono WAV（~6–10s） | 情绪低落 / 连错时播放的 8 条分关卡鼓励语料 |
| `nailong_qa/nailong_wakeup.wav` | 48kHz / 16-bit / Mono WAV（~4–6s） | `VoxCPM2` 奶龙答疑零样本音色克隆锚点 |
| `nailong_qa/nailong_chime.wav` | 48kHz / 16-bit / Mono WAV（~1.5–2s） | 唤醒后的干脆应答提示音（「奶龙在呢，请说！」） |
| `refs/ref_encourage.wav`（可选） | 48kHz / 16-bit / Mono WAV（2–5s） | 如需对鼓励语料做自定义参考音色克隆时放入 |

## 2. 一键使用 `VoxCPM2` 合成全套合法体验音频包

```bash
export MAP_API_KEY="你的 OpenBMB MAP API Key"
# 可选：--encourage-ref path/to/your_authorized_voice.wav --encourage-ref-text "参考音频对应文字"
python3 scripts/synthesize_voice_pack.py --output-dir ./audio/generated --push-to-board pineacam
```

脚本会自动生成全套板端 48kHz WAV（并内置流式 WAV 头修复）以及手机网页端 32kbps 超轻 MP3（总计 ~250–310 KB）。

## 3. 替换为自己的合规音频

如你拥有已授权的自定义音频，可使用 `ffmpeg` 转为统一板端格式后覆盖对应路径：
```bash
ffmpeg -y -i your_clip.mp3 -ac 1 -ar 48000 -sample_fmt s16 praise_kaimen.wav
scp praise_kaimen.wav pineacam:/root/pineashow/audio/praise/praise_kaimen.wav
```
