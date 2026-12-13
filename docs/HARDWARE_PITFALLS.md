# 松果CAM（PineaCAM / MaixCAM2 1 GiB）真机 6 大硬核排坑实录

本文记录我们在真实松果CAM 设备上从零打通到全链路上线过程中遇到的 **6 个最隐蔽、最致命的工程坑**，全部附有真机抓包/原始数据证据与最终验证有效的解法。

---

## 坑 #1：Axera ALSA `arecord -c 1` 奇偶零填充 2× 速畸变（导致唤醒与识别 100% 失效）

- **现象**：使用 `arecord -q -D plughw:0,0 -f S16_LE -r 16000 -c 1 -t raw` 持续采集 16kHz 单声道 PCM，离线唤醒词从未触发，手动触发录音后 `sherpa-onnx` ASR 连续 5 次返回空串 `''`，且 KWS 线程占用高达 **70.1% CPU**。
- **真机取证**：直接打印原始 `int16` 采样点与采集速率：
  ```text
  arecord ambient: first12=[17, 0, 40, 0, 60, 0, 27, 0, -5, 0, -45, 0]
  2.01s 播放期间 arecord 吐出 128,640 字节（相当于 4.02s 的 16kHz 单声道！）
  ```
  原来 Axera I2S 硬件采集底层是双通道交错（左声道麦克风、右声道恒 0），ALSA `plughw:0,0` 在 `-c 1` 时未正确抽取左声道，而是将 `[L0, 0, L1, 0, ...]` 按 32,000 samples/s 吐出，导致所有语音被零填充拉长 2 倍、频谱镜像畸变！
- **对比验证**：切换至官方同款 `maix.audio.Recorder(sample_rate=16000, channel=1, format=audio.Format.FMT_S16_LE, block=False)` 后：
  ```text
  maixRec ambient: bytes=32000 (1.04s), first12=[-569, -250, 64, 378, 646, 697, ...]
  ```
- **根治方案**：彻底移除 `arecord`，在 `pineashow/voice_ear.py` 中使用 `maix.audio.Recorder` + 独立 `nice -5` 采集线程 + 队列解耦，同时将 `webrtcvad` 硬截断升级为 `sherpa-onnx` 14M 流式 ASR 原生端侧断句（`enable_endpoint_detection=True`），CPU 直接减半，真实人声逐字清晰识别。

---

## 坑 #2：`sherpa-onnx 2.0.4` 与系统 `libonnxruntime.so 1.22` 版本冲突

- **现象**：在板端执行 `pip3 install --no-deps sherpa-onnx` 后导入报错：
  ```text
  ImportError: /usr/local/lib/libonnxruntime.so: version `VERS_1.28.2' not found
  ```
- **根因**：系统 `/usr/local/lib/libonnxruntime.so` 为预装 `1.22.0`（切勿覆盖，避免破坏系统其他组件）；`sherpa-onnx 2.0.4` 声明依赖 `sherpa-onnx-core`，加 `--no-deps` 跳过了它自带的新版运行时。
- **根治方案**：安装匹配的 `sherpa-onnx-core==2.0.4`（`pip3 install sherpa-onnx==2.0.4 sherpa-onnx-core==2.0.4`），其自带的 `libonnxruntime.so` 隔离在 `site-packages/sherpa_onnx/lib/` 中，与系统库完全互不干扰。

---

## 坑 #3：`VoxCPM2` SSE 流式 WAV 头部 `0xFFFFFFFF` 占位符导致 `MemoryError`

- **现象**：将 `POST /v1/audio/speech` 返回的所有 `speech.audio.delta` Base64 拼成 WAV 后，用 Python 标准库 `wave.open()` 读取 `w.readframes(w.getnframes())` 瞬间触发 `MemoryError`。
- **根因**：流式 SSE 生成开始时服务端尚不知音频总时长，因此在 RIFF header 第 4 字节和 `data` 块长度处写入流式占位符 `0xFFFFFFFF`（约 4 GB）。
- **根治方案**：在 `pineashow/map_client.py` 中实现 `fix_streaming_wav(raw)`，按实际总字节数回填 `RIFF` size（`len(buf) - 8`）与 `data` chunk size（`len(buf) - (di + 8)`）。

---

## 坑 #4：1 GiB 内存边界与 VNPU / Full NPU 互斥

- **现象**：尝试运行预装的 `local_chat` / `local_vlm` / `speech` GUI 均被代码硬校验 `hw_total >= 4GB` 拦截；强行调用 `MeloTTS` 触发段错误。
- **根因**：松果CAM 本批次实装 **1 GiB RAM**（`447 MiB` OS + `512 MiB` CMM），且默认开启 `ai_isp=1`（VNPU）。
- **根治方案**：严格实行三核异构分工——VNPU 跑 12.96ms 视觉情绪、A53 单核 CPU 跑 143MB `sherpa-onnx` 离线听觉、OpenBMB MAP 云端跑 `MiniCPM5` / `MiniCPM-V` / `VoxCPM2`。实测全功能同开后常驻占用仅 `229 MiB`，仍留 **`201 MiB`** 安全余量。

---

## 坑 #5：iOS Safari / 微信内置浏览器的 3 个移动端音频暗坑

1. **异步回调首次播放无声**：必须在页面首次 `pointerdown / touchstart` 同步栈内执行 `AudioContext.resume()` 并播放 1 帧静音 buffer 预解锁。
2. **`decodeAudioData` 双重触发**：同时传回调与接 Promise 的写法在现代 Chrome/Safari 中会触发两次 `playBuf`，造成音效重叠卡顿——须加 `settled` 布尔幂等锁。
3. **iOS 输入框自动放大**：`<input>` 的 `font-size < 16px` 会触发 Safari 自动页面缩放导致底部抽屉错位——强制 `font-size: 16px` 并使用 `max-height: 75dvh`。

---

## 坑 #6：HTTPS Mixed Content、精简容器缺 `libmp3lame` 与 `pkill -f` 自杀

1. **HTTPS 拦截局域网 `ws://`**：桌面端用 SSH 本地端口转发 `127.0.0.1:8787`（浏览器对回环地址豁免 Mixed Content）；5G 评委手机走同源 HTTPS/WSS 房间中继 `/ws/{room}`。
2. **精简 Linux 环境缺 `libmp3lame`**：`server/qa_gateway.py` 内置双级转码——优先调用 `ffmpeg` 压制 32kbps MP3（体积缩小 11.8×），若无 MP3 编码器则纯 Python stdlib 降采样为 16kHz 单声道 WAV，零外部依赖崩溃风险。
3. **单行 SSH 脚本 `pkill -f app_main.py` 杀掉自己**：同一条 SSH 命令里既含 `pkill -f` 又含后续 `python3 app_main.py` 时，会匹配到远程 `bash -c` 进程导致 SSH 退出码 255。统一改为写入与清理 `/root/pineashow/pineashow.pid` 文件管理进程生命周期。
