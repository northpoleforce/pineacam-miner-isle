# 系统架构与 1 GiB 端云资源编排设计

本文深入说明 **PineaShow** 如何在 **AXERA AX630C（2×Cortex-A53 + 3.2T NPU + 447 MiB Linux RAM + 512 MiB CMM）** 的极致嵌入式边界下，实现视觉情绪、离线听觉、屏显动画、体感交互与云端大模型零冲突并发。

---

## 1. 异构算力分配铁律

MaixCAM2（1 GiB 版本）存在两道硬件硬红线：
1. **Linux OS RAM 与 CMM 物理隔离**：447 MiB OS 内存给 Linux / Python / ONNX CPU；512 MiB CMM 专供摄像头 ISP、屏幕显存、编解码与 NPU 权重。
2. **AI-ISP VNPU 与 Full NPU 互斥**：默认 `maix_npu_ai_isp=1` 启用虚拟双核 NPU（VNPU），允许摄像头 + 视觉模型并发；若切到 `ai_isp=0`（Full NPU）跑离线大模型（如 `SenseVoice`），则无法保留日常高帧率 AI-ISP 管线，且 1 GiB 内存无法加载端侧 LLM。

因此本架构严格划分三条隔离计算通道：
- **通道 1 · AX630C VNPU（管眼睛）**：`yolov8n_face.mud` + `face_emotion.mud`，实测单帧级联耗时 `12.96 ms`，CMM 仅占 `71 MB`，降频到 `5 FPS` 常驻运行，几乎零发热。
- **通道 2 · Cortex-A53 单核 CPU（管耳朵 + 交互 IO）**：`sherpa-onnx 2.0.4` 3.3M INT8 KWS（RTF `0.44`）与 14M INT8 流式中文 ASR（RTF `0.45`）固定 `OMP_NUM_THREADS=1`、`num_threads=1`，双引擎合驻总 RSS 仅 `143.1 MiB`，完全不碰 NPU/CMM。
- **通道 3 · OpenBMB MAP 云端（管大脑 + 高保真声带）**：仅在用户真正提问或触发视觉问答时，通过 HTTPS 调用 `MiniCPM5-15B-A2.5B`（512K 上下文）、`MiniCPM-V-4.7-35B-A3B` 与 `VoxCPM2`（48kHz 音色克隆）。

---

## 2. 并发线程模型与防抖仲裁

```mermaid
stateDiagram-v2
    [*] --> Idle: 上电待机 (VNPU 5 FPS + KWS 监听)
    Idle --> Praise: 收到 game.praise / praise_epic
    Idle --> Laugh: 收到 game.laugh
    Idle --> Encourage: 情绪融合分 >= 0.72 且冷静期 >= 55s
    Idle --> Waking: 语音「奶龙奶龙」/ 轻拍2下 / 触摸唤醒
    Praise --> Idle: 2.8s 动效结束
    Laugh --> Idle: 3.0s 动效结束
    Encourage --> Idle: 9.5s 鼓励结束
    Waking --> Listening: 1.92s 提示音完 + 排空 280ms 回声尾音
    Listening --> Thinking: 原生断句 / 1.45s 文本稳定
    Listening --> Idle: 5.5s 无语音超时
    Thinking --> Speaking: MiniCPM5 / MiniCPM-V 返回 + VoxCPM2 合成
    Speaking --> Idle: 播报完毕并重置 KWS 状态
    Idle --> Muted: 倒扣机身 (az > +7.5) / 一键静音
    Muted --> Idle: 翻回正面 (az < +4.0) / 解除静音
```

### 2.1 双线程采集隔离（`voice_ear.py`）
- **采集线程 `pinea-mic-rx`**：启动时调用 `os.nice(-5)` 提权，以 `12 ms` 节拍读取非阻塞 `maix.audio.Recorder(sample_rate=16000, channel=1, format=FMT_S16_LE, block=False)`，写入有界队列 `queue.Queue(maxsize=150)`。
- **推理线程 `pinea-voice-ear`**：从队列消费 100ms（3200 字节）音频块；当扬声器正在播报或处于静音/问答态时立即排空队列并标记 `was_gated=True`，恢复时重建 KWS 流，从根源杜绝自唤醒。

### 2.2 音频四级抢占仲裁（`audio_mgr.py`）
所有播报均经独立 `aplay -q -D plughw:0,1` 子进程异步执行（避免 `maix.audio.Player.play()` 持 GIL 冻住采集与 UI 线程）：
- `PRIO_MUTE = 0`（最高：立即 `terminate/kill` 当前播放）
- `PRIO_QA = 1`（奶龙问答保护态，不被普通游戏音效打断）
- `PRIO_GAME_SFX = 2`（游戏表扬/嘲讽，内置 `0.35s` 防连点抖动，可抢占鼓励长音频）
- `PRIO_ENCOURAGE = 3`（灭建国鼓励，低优先级，不打断答疑或高频答题）

### 2.3 双信号情绪融合公式（`vision_emotion.py`）
- 维护 5 秒滑动窗口（最多 25 帧，记录 `angry / disgust / fear / sad` 且置信度 $\ge 0.42$ 占比 $R_{\text{neg}}$）。
- 结合前端同步的连错次数与当前关卡停留时长计算游戏沮丧分 $S_{\text{game}} \in [0, 1]$：
  $$\text{frustration} = 0.62 \cdot R_{\text{neg}} + 0.38 \cdot S_{\text{game}}$$
- 触发须同时满足：`since_enc >= 55s`、`since_praise >= 12s`，且满足高置信视觉持续低落或连错交叉验证，彻底防止误触发。

---

## 3. 安全边界与生命周期防护

- **防 OTA 中途抢占**：`app_main.py` 启动时将自身 PID 写入 `/maixapp/modelbest/run/busy`，优雅退出时仅当内容匹配本 PID 才删除。
- **防硬件资源泄漏**：退出时按 `audio -> light -> imu -> ear -> vision(cam.close) -> display(disp.close)` 顺序释放 `AX_POOL` 与音频句柄，确保恢复 `launcher.service` 无需重启板子。
- **零密钥静态前端**：所有公网 `MiniCPM5` / `VoxCPM2` 调用全部由服务端 `server/qa_gateway.py` 代理，浏览器端零 API Key 暴露。
