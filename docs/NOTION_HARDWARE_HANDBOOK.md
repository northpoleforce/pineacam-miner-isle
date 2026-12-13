# 松果CAM（PineaCAM）硬件工程与端云协同全栈手册（Notion 专属版）

> [!NOTE]
> **Notion 页面属性（Page Properties）**
> - **文档定位**：硬件专项工程手册（架构设计 · 真机规格核验 · 端云实测基准 · 排坑实录 · 路演运维 SOP）
> - **硬件平台**：松果CAM（PineaCAM / Sipeed MaixCAM2 · **AXERA AX630C · 1 GiB RAM**）
> - **系统与套件**：Ubuntu 22.04 LTS (`aarch64` / Kernel 4.19.125 / Python 3.13 / MaixPy 4.12.6) + `modelbest-suite 1.1.7`
> - **独立硬件仓库**：`https://github.com/northpoleforce/pineacam-miner-isle`
> - **联动主项目**：[《矿工岛 · Miner Isle》](https://github.com/northpoleforce/miner-isle) · 在线试玩：`https://northpoleforce.top/miner-isle/`
> - **验收状态**：✅ **全链路真机实测通过**（声光剧场 / VNPU 5 FPS 情绪守护 / 纯板端离线 KWS+流式 ASR / `MiniCPM5-15B-A2.5B` + `VoxCPM2` / 手机端云网关与 5G WSS 跨网遥控）

---

## 目录

1. [硬件定位与端云协同设计哲学](#一硬件定位与端云协同设计哲学)
2. [真机硬件规格核验（宣传 vs 实机真相）](#二真机硬件规格核验宣传-vs-实机真相)
3. [端云系统架构、并发线程模型与 1 GiB 内存预算](#三端云系统架构并发线程模型与-1-gib-内存预算)
4. [全模态能力实测基准（Benchmark）](#四全模态能力实测基准benchmark)
5. [真机研发 6 大硬核排坑实录（工程经验沉淀）](#五真机研发-6-大硬核排坑实录工程经验沉淀)
6. [物理交互矩阵与三场景路演 SOP](#六物理交互矩阵与三场景路演-sop)
7. [独立开源硬件仓库结构与复现指南](#七独立开源硬件仓库结构与复现指南)

---

## 一、硬件定位与端云协同设计哲学

**松果CAM（PineaCAM）** 并非一块普通的嵌入式摄像头开发板，也不是只能听令播报的纯云端音箱。在《矿工岛 · Miner Isle》项目中，我们将其榨干为一台**具备“眼、耳、嘴、脸、灯、触、体感”七维感知执行能力的多模态具身伴学桌宠（PineaShow）**，核心工程设计遵循 **「三核异构分工」** 原则：

$$\text{PineaShow} = \underbrace{\textbf{VNPU 管眼睛}}_{\text{5 FPS 人脸+情绪 (12.96ms)}} + \underbrace{\textbf{CPU 管耳朵与执行}}_{\text{离线 KWS + 流式 ASR + 屏/灯/IMU}} + \underbrace{\textbf{OpenBMB MAP 云端管大脑与声带}}_{\text{MiniCPM5-15B-A2.5B + MiniCPM-V-4.7 + VoxCPM2}}$$

- **为什么不把所有模型塞进板端？** 实测本机为 **1 GiB 版 MaixCAM2**（`447 MiB` Linux OS RAM + `512 MiB` Axera CMM），且开启 AI-ISP 后仅可使用 VNPU（与 Full NPU 大模型互斥）。强行跑端侧 LLM/TTS 会直接 OOM 或段错误。
- **为什么不把所有感知都扔到云端？** 持续把 24 小时音视频流推到云端既烧流量/Token 又有隐私风险。我们将**人脸情绪检测放在板端 VNPU**、**「奶龙奶龙」唤醒与中文提问转写放在板端 CPU (`sherpa-onnx`)**、**高频梗音效与鼓励语料放板端本地 48kHz WAV 零延迟播报**，仅在真正触发智能答疑或按需看画面时请求云端 `MiniCPM5` / `MiniCPM-V-4.7` / `VoxCPM2`，实现 **低延迟、低成本、强隐私、高节目效果** 的工程最优解。

```mermaid
flowchart TB
    subgraph Client["前端与评委入口（桌面浏览器 / 微信 / iOS Safari / Android Chrome）"]
        WEB["《矿工岛 · Miner Isle》前端 + pineacam.js\n6 大判对/判错钩子 · 关卡上下文同步 · 手机底部抽屉"]
    end

    subgraph Relay["可选云端网关（qa_gateway.py · 同源挂载于 HTTPS 站点）"]
        API["POST /api/qa\n热点缓存 (200ms) + 单 IP 限流\nMiniCPM5 + VoxCPM2 (32kbps MP3 / 16kHz WAV)"]
        WSS["WSS /ws/{room}\n5G 手机评委 ↔ 桌上松果CAM 跨网遥控中继"]
    end

    subgraph Board["松果CAM 板端（AX630C · Ubuntu 22.04 · 447MB RAM + 512MB CMM）"]
        direction TB
        SRV["app_main.py (FastAPI + WS :8787)\n状态仲裁与任务编排"]
        VIS["vision_emotion.py (VNPU 5 FPS)\nyolov8n_face + face_emotion + 沮丧融合状态机"]
        EAR["voice_ear.py (CPU 双线程)\nnice -5 maix.audio.Recorder → 3.3M KWS + 14M 流式 ASR"]
        IO["display_ui.py + hardware_io.py + audio_mgr.py\n2.4寸触屏动画 · B25补光灯 · LSM6DSOW IMU · ALSA仲裁"]
        MAPC["map_client.py + knowledge.py\nECDSA P-256 绑定签名 · 关卡知识库 · 同音字纠错"]
        SRV <--> VIS
        SRV <--> EAR
        SRV <--> IO
        SRV <--> MAPC
    end

    subgraph Cloud["OpenBMB MAP 云端（api.modelbest.cn）"]
        LLM["MiniCPM5-15B-A2.5B (512K)\n关卡上下文答疑 + 同音纠错"]
        VLM["MiniCPM-V-4.7-35B-A3B\n按需实景看图问答"]
        TTS["VoxCPM2 (48kHz SSE)\n灭建国原声克隆 + 奶龙萌音合成"]
    end

    WEB -- "本地 USB/Wi-Fi 隧道 ws://127.0.0.1:8787/ws" --> SRV
    WEB -- "5G 跨网 ?room=pinea01" --> WSS
    WSS <--> SRV
    WEB -. "无硬件手机独立模式" .-> API
    API --> LLM & TTS
    MAPC <--> LLM & VLM & TTS
```

---

## 二、真机硬件规格核验（宣传 vs 实机真相）

> [!IMPORTANT]
> 下表全部基于真实松果CAM 板端 `sysfs`、`dmesg`、`amixer` 与实测脚本核验，**标红差异点直接决定了软件架构选型**。

| 硬件维度 | 常见印象 / 泛化参数 | 本机实测核验真相 | 工程落地关键影响 |
|---|---|---|---|
| **主控 SoC / CPU** | AXERA AX630C | `2×Cortex-A53 @ 1.2 GHz` (`aarch64`) + RISC-V E907；全负载温度 `39.4–42.4°C` | 音频采集线程需 `nice -5` 提权；ONNX 推理固定 `num_threads=1` 留足一核给系统与屏显 |
| **NPU 算力与模式** | 3.2 TOPS@INT8 / 12.8 TOPS@INT4 | `npu0 @ 800 MHz`，默认 `maix_npu_ai_isp=1` 走双核虚拟 NPU (**VNPU**) | VNPU 与 Full NPU 互斥；必须让视觉走 VNPU、语音走 CPU 才能零冲突并发 |
| **物理内存（关键差异）** | 容易误认为 4GB MaixCAM2 | **总计 1 GiB** = **Linux OS `447 MiB`** + **Axera CMM `512 MiB`** | 禁止跑需 4GB 的端侧 LLM GUI；必须严控 Python 进程常驻 RSS `< 250 MiB` |
| **板载存储** | 32 GB eMMC | 实装 **64 GB (`58.2 GiB` 可用约 50 GB)** | 可充裕存放多套 48kHz WAV 音频库、离线 KWS/ASR 模型与日志 |
| **摄像头模组** | 最高 8 MP | 实装 **`ov_os04d10` (4 MP, 2560×1440)**，支持 AI-ISP | 640×480 RGB888 达 `59.3 FPS`；1080p/2K 须用 `FMT_YVU420SP` (NV21) |
| **屏幕与触控** | 2.4 寸 IPS 触屏 | `640×480` (`st7701_lct024bsi20`) + `hyn_ts` 电容触控 + 中文字体 `SourceHanSansCN-Regular.otf` | 显示与摄像头均全局独占；需停用 `launcher.service` 并写 `/maixapp/modelbest/run/busy` 防 OTA 抢占；屏幕标题禁放彩色 Emoji 防缺字框 |
| **音频硬件（关键避坑）** | 双麦 + 1W 扬声器 | `card 0: Axera Audio`（`plughw:0,0` 采集，`plughw:0,1` 播放） | **播放用 `aplay -D plughw:0,1`；采集严禁 `arecord -c 1`，必须用 `maix.audio.Recorder(16000, block=False)`！**（详见第五章坑 #1） |
| **6 轴 IMU（关键差异）** | 常见 Maix 文档写 QMI8658 | 实装 **ST `LSM6DSOW`** (`Device ID 0x6c`, I2C-1 `0x6b`) | 须调用 `imu.IMU("default")` 自动适配；正放桌面 `az ≈ -9.8 m/s²`，倒扣 `az > +7.5 m/s²` |
| **电源与 RTC** | 外部 USB 供电 | 内置锂电池 + **`CW2015` 电量计**（`/sys/class/power_supply/cw2015-battery/`）+ **`PCF8563` RTC** | 拔线亦可移动路演演示；接口实时上报电量百分比与电压 |
| **可控补光灯** | 摄像头补光 | 引脚 **`B25`** (`GPIOB25` / `PWM6`) | 改造为四态节目灯光（表扬双闪 / 嘲讽爆闪 / 鼓励慢呼吸 / 聆听常亮） |
| **无线与 USB 网卡** | Wi-Fi 6 + Type-C | 爱科微 **AIC8800** (Wi-Fi 6 + BT 5.4) + USB **CDC-NCM (`10.100.227.1`)** + RNDIS | USB 直连 Ping `< 1.1 ms`；支持免密 SSH 与本地端口转发 |
| **PMOD 扩展 IO** | 20 IO | 实测 **26 路可复用引脚**（5 I2C / 5 UART / 3 SPI / 3 PWM / 12-bit ADC） | `UART4 (A21/A22)` 默认被 Maix Comm 占用；外接舵机/继电器推荐用 `A30/A31` (PWM6/7) 或 `I2C6/7` |

---

## 三、端云系统架构、并发线程模型与 1 GiB 内存预算

### 3.1 板端多并发线程拓扑

```mermaid
flowchart LR
    MAIN["主线程 · Uvicorn AsyncIO\nHTTP :8787 + Local WS + Outbound WSS"]
    DISP["线程 1 · PetStageDisplay\n8 FPS 640×480 动画绘制 + 触摸事件"]
    VIS["线程 2 · VisionEmotionWatcher\n5 FPS VNPU yolov8n_face + face_emotion"]
    MIC["线程 3 · pinea-mic-rx (nice -5)\nmaix.audio.Recorder 12ms 轮询 → PCM Queue"]
    EAR["线程 4 · pinea-voice-ear\n3.3M KWS 监听 ↔ 14M 流式 ASR"]
    IMU["线程 5 · ImuGestureMonitor\n25 Hz LSM6DSOW 轻拍/倒扣检测"]
    LED["线程 6 · MoodLight\nB25 补光灯四态节奏驱动"]
    AUD["子进程 · AudioManager\n非阻塞 aplay 优先级抢占播放"]
    QA["按需线程 · QA Worker\nMiniCPM5 / MiniCPM-V + VoxCPM2"]

    MIC -- "16kHz PCM Queue" --> EAR
    EAR -- "唤醒/流式字幕/终稿" --> MAIN & DISP & QA
    VIS -- "5s 沮丧滑窗" --> MAIN & DISP & AUD
    IMU -- "轻拍唤醒 / 倒扣静音" --> EAR & AUD & DISP
    MAIN --> AUD & DISP & LED & QA
    QA --> AUD & DISP & MAIN
```

### 3.2 1 GiB 内存与 512 MiB CMM 实机压测对照

| 资源模块 | 计算单元 | 预估占用 | 真机实测占用 | 备注 |
|---|---|---:|---:|---|
| Linux OS + Wi-Fi 6 + SSH + Uvicorn/FastAPI | CPU | ~95 MiB | ~94 MiB | 基础底盘（停 `tailscaled` 可再省 36 MiB） |
| 摄像头 640×480 + 2.4" IPS 屏 + `yolov8n_face` + `face_emotion` | ISP + VNPU | ~55 MiB OS / ~115 MiB CMM | ~50 MiB OS / **71–115 MiB CMM** | 5 FPS 级联耗时仅 `12.96 ms`，CMM 充裕 |
| `sherpa-onnx 2.0.4`（3.3M KWS + 14M 流式中文 ASR 合驻） | A53 CPU (1 核) | ~130 MiB | **~97 MiB 增量**（纯语音双引擎合驻总 RSS `143.1 MiB`） | 单核零 NPU 冲突，加载后常驻零冷启动延迟 |
| **全功能并发运行总计** | 异构全开 | ~280 MiB | **`229–243 MiB / 447 MiB`** | ✅ **真机实测常驻剩余可用内存 `192–201 MiB`，温度 `39.4–42.4°C`，零 OOM 风险** |

### 3.3 核心仲裁与防误判机制

1. **音频四级优先级仲裁（`audio_mgr.py`）**：
   - `PRIO_MUTE (0) > PRIO_QA (1) > PRIO_GAME_SFX (2) > PRIO_ENCOURAGE (3)`
   - 高优先级（如奶龙答疑或倒扣静音）立即终止低优先级播报；同级游戏音效内置 `0.35s` 防抖防连点爆音。
2. **多模态沮丧融合公式（`vision_emotion.py`）**：
   $$\text{frustration} = 0.62 \times R_{\text{neg\_5s}} + 0.38 \times S_{\text{game\_streak}}$$
   - 仅当冷静期 $\ge 55\text{s}$ 且距离上次答对表扬 $\ge 12\text{s}$，并满足「持续负向表情占比 $\ge 72\%$（$\ge 16$ 帧）」或「连错 $\ge 2$ 次且负向表情 $\ge 40\%$」或「融合分 $\ge 0.72$」才触发**灭建国原声克隆鼓励**，杜绝“认真思考微微皱眉就被打断”的尴尬。
3. **语音回声自激隔离（`voice_ear.py`）**：
   - 只要扬声器在播报（`audio.is_playing`）或正在处理问答（`_qa_busy`），语音线程持续清空采集队列并重置 KWS 流状态；唤醒提示音结束后再排空 `280 ms` 房间混响尾音，才切换屏幕为 **「请说话！奶龙在听...」** 开启流式识别。

---

## 四、全模态能力实测基准（Benchmark）

### 4.1 端侧本地 AI 实测基准（零云端费用）

| 能力 / 模型 | 硬件引擎 | 实测耗时 / RTF | 实测效果与结论 |
|---|---|---|---|
| **YOLO11n (640×480)** | VNPU (`ai_isp=1`) | `10.50 ms` (**95.2 FPS**) | CMM 79 MB，极速本地哨兵检测 |
| **`yolov8n_face` + `face_emotion`** | VNPU (`ai_isp=1`) | **`12.96 ms`** (**77.2 FPS**) | CMM 71 MB，5 FPS 持续情绪守护几乎零负载 |
| **DepthAnything v2 ViT-S** | VNPU (`ai_isp=1`) | `44.98 ms` (22.2 FPS) | CMM 111 MB，流畅单目深度感知 |
| **PP-OCRv3/v4** | VNPU (`ai_isp=1`) | `65.84 ms` (15.2 FPS) | 须 `BGR888`；复杂排版不如云端 `MiniCPM-OCR-1.0` |
| **离线 KWS (`zipformer-3.3M INT8`)** | A53 CPU (1 核) | **RTF 0.44**（2.56s 音频 1.12s 算完） | 对「奶龙奶龙」高命中，实测室内多人聊天环境 **0 误唤醒** |
| **离线流式 ASR (`zipformer-zh-14M INT8`)** | A53 CPU (1 核) | **RTF 0.45**（3.84s 音频 1.74s 算完） | 边说边解码、屏幕实时字幕，原生断句 + 1.45s 稳定兜底 |

### 4.2 OpenBMB MAP 云端模型实测基准（个人设备绑定 ECDSA P-256 直连）

| 模型 ID | 实测端到端延迟 | 规格 / 关键观测 | 在本系统中的角色 |
|---|---:|---|---|
| **`MiniCPM5-15B-A2.5B`** (512K MoE) | **`1372–1700 ms`** | 原生 Function Call + 强中文理解；结合 `knowledge.py` 可自动纠偏板端 ASR 同音错字 | 奶龙 AI 助教核心大脑 |
| **`MiniCPM-V-4.7-35B-A3B`** (256K MoE) | **`948 ms`** | 仅比 1B 慢 `16 ms`，识别准确度碾压 1B，零幻觉 | 用户喊“看看我 / 看屏幕”时按需抓拍识图 |
| **`MiniCPM-OCR-1.0`** | **`1025 ms`** | 同图实测 100% 零错字并自动输出 Markdown 结构与符号 | 进阶扩展：拍题/拍文档识字 |
| **`VoxCPM2`** (限免) | **TTFB `475 ms` / 总 `906 ms`** | 48kHz 16-bit 高保真 + 零样本音色克隆；SSE 流式返回 | 预克隆 8 条灭建国鼓励 + 实时合成奶龙萌音答疑 |
| **手机端云网关 `/api/qa`** | 首次 `5272 ms` / **缓存 `200.9 ms`** | 含 `MiniCPM5` + `VoxCPM2` + 32kbps MP3 (11.8× 压缩) | 无硬件评委手机独立体验 |

---

## 五、真机研发 6 大硬核排坑实录（工程经验沉淀）

> [!CAUTION]
> 以下 6 个坑全部在真实硬件与真机联调中亲手踩出并彻底根治，建议直接作为团队松果CAM 开发红线规范。

| # | 现象与致命问题 | 真机排查证据 | 最终根治方案 |
|---|---|---|---|
| **1** | **唤醒后说话全报「未识别」，且进程飙到 99% CPU** | 抓 `arecord -D plughw:0,0 -c 1` 原始波形为 **`[17, 0, 40, 0, 60, 0, ...]`**——Axera ALSA 单声道存在奇偶零填充且 2× 速 32kHz 畸变，人声变半音调噪点！ | 彻底弃用 `arecord`，改用官方同款 **`maix.audio.Recorder(16000, channel=1, block=False)`** + 独立 `nice -5` 采集线程 + 实时流式 ASR 原生断句（CPU 直降一半，真麦克风逐字识别） |
| **2** | **`import sherpa_onnx` 报 `VERS_1.28.2 not found`** | 系统 `/usr/local/lib/libonnxruntime.so` 为 `1.22.0`，`pip --no-deps` 漏装了 `sherpa-onnx-core` | 安装 `sherpa-onnx-core 2.0.4`，其自带匹配 `libonnxruntime.so` 隔离在 `site-packages/sherpa_onnx/lib/`，零污染系统库 |
| **3** | **解析 `VoxCPM2` 返回 WAV 触发 `MemoryError`** | SSE 流式 WAV 头部的 `RIFF/data size` 为流式占位符 `0xFFFFFFFF` | 封装 `fix_streaming_wav()` 按实际字节长度回填第 4 字节和 `data` 块长度字段 |
| **4** | **1 GiB 版板子运行端侧语音/大模型 GUI 闪退或段错误** | 实测物理内存为 `447 MiB OS + 512 MiB CMM`，`local_chat` 硬校验 `>= 4GB`，`MeloTTS` 段错误 | 坚持异构分工：VNPU 跑 12.96ms 轻量情绪、CPU 跑 143MB `sherpa-onnx` 听觉、云端跑 `MiniCPM5` + `VoxCPM2` |
| **5** | **iOS Safari / 微信手机端异步播放静音或卡顿重播** | 微信禁止异步回调首次播音；现代浏览器 `decodeAudioData(buf, cb)` 会同时触发回调与 Promise；`<input>` 字体 `<16px` 会触发 iOS 自动放大 | 首次 `pointerdown/touchstart` 同步解锁全局 `AudioContext` + `settled` 幂等锁防双播 + 输入框 `font-size: 16px` + 320px/390px 零溢出 |
| **6** | **HTTPS 网页连局域网板子被 Mixed Content 拦截；远程重启脚本误杀 SSH** | 线上 HTTPS 站点禁止直连 `ws://192.168.x.x`；单行 SSH 里 `pkill -f app_main.py` 匹配到了自身 `bash -c` | 桌面用 `127.0.0.1:8787` SSH 隧道（Chrome/Safari 豁免回环地址），5G 评委用同源 WSS `/ws/{room}` 中继；脚本改用 PID 文件管理进程 |

---

## 六、物理交互矩阵与三场景路演 SOP

### 6.1 全物理交互一览

| 交互动作 | 触发载体 | 板端响应（声 + 屏 + 灯） |
|---|---|---|
| **答对题目 / 通关** | 前端 6 大判对钩子 | 播纯正「猫猫大开门·真棒」(0.65s) + 举爪猫猫 `^ ^` + `B25` 暖光双闪 |
| **答错题目 / 超时** | 前端 6 大判错钩子 | 播纯正「奶龙·雷霆大笑」(1.69s) + 震屏大笑 `> <` + `B25` 高频嘲讽爆闪 |
| **皱眉沮丧 / 连错停滞** | VNPU 5 FPS 人脸情绪 × 游戏信号 | 播「灭建国」对应关卡克隆鼓励（8 条轮换）+ 紫金老父亲界面 + 温柔慢呼吸灯 + 推送网页字幕 |
| **喊「奶龙奶龙」/ 轻拍机身 2 下 / 点屏幕「问奶龙」** | `sherpa-onnx` KWS / `LSM6DSOW` IMU / 电容触屏 | ①「奶龙在呢，请说！」(1.92s，屏显应答中) → ② 屏翻「请说话！奶龙在听…」 → ③ 实时滚动识别字幕 → ④ `MiniCPM5` + `VoxCPM2` 奶龙萌音作答 |
| **倒扣机身 / 点屏幕「一键静音」** | `LSM6DSOW` `az > +7.5` / 电容触屏 | 立即截断全部播放与灯光，切换 `Zzz 静音` 界面；翻回正面自动恢复 |

### 6.2 三场景一键路演 SOP

- **场景 A（桌面直连最稳推荐）**：插 USB 线或同 Wi-Fi → 终端运行 `./scripts/start_pineashow.sh`（自动停原厂桌面、启板端服务并建 `127.0.0.1:8787` 隧道）→ 浏览器打开《矿工岛》点右上角 **📷 →「🔌 连本机隧道」**。
- **场景 B（评委手机独立体验）**：评委直接微信/Safari 扫码访问 `https://northpoleforce.top/miner-isle/` → 自动懒加载 307 KB 整活 MP3 并在右下角提供 3 个关卡快捷问题胶囊 + 奶龙底部抽屉（后端挂 `server/qa_gateway.py` 即可实时合成奶龙萌音，离线自动降级速答）。
- **场景 C（5G 手机跨网遥控桌上真机）**：服务器运行 `qa_gateway.py` → 板端带参数启动 `PINEASHOW_RELAY_WS="wss://northpoleforce.top/miner-isle/ws/pinea01?role=device" ./scripts/start_pineashow.sh` → 评委手机扫 `https://northpoleforce.top/miner-isle/?room=pinea01` 即可跨网驱动桌上松果CAM！
- **恢复出厂桌面**：点松果CAM 屏幕右下角 **「退出」** 或运行 `./scripts/restore_launcher.sh`。

---

## 七、独立开源硬件仓库结构与复现指南

为遵循软硬解耦与开源最佳实践，硬件端全部源码、网关、前端 SDK、复现脚本、自动化测试与 CI 已独立沉淀为仓库 **[northpoleforce/pineacam-miner-isle](https://github.com/northpoleforce/pineacam-miner-isle)**：

```text
pineacam-miner-isle/
├── pineashow/                  # 松果CAM 板端 8 模块主程序（视觉/语音/屏显/IMU/LED/音频/MAP）
├── server/                     # 手机端云网关（MiniCPM5 + VoxCPM2 + 缓存限流）& WSS 房间中继 + Nginx 模板
├── web-sdk/                    # 零依赖 ES6 前端桥接与手机端底部抽屉 SDK（pineacam.js + pineacam.css）
├── scripts/                    # 一键部署、一键路演隧道、音色包可复现合成脚本、USB 无网代理、恢复原厂桌面
├── audio/                      # 音频资产目录规范与自定义原声/克隆指南（不含版权二进制）
├── tests/                      # 离线单元测试与网关双向 WSS 中继自动化验证
├── docs/                       # Notion 硬件专属手册 + 架构/协议/排坑/部署专题文档
└── .github/workflows/ci.yml    # GitHub Actions 自动语法校验与测试流水线
```

> **快速复现 3 步走**：① 克隆仓库并配好免密 `ssh pineacam` → ② 运行 `./scripts/deploy_to_board.sh` 自动同步代码、安装 `sherpa-onnx-core` 并拉取离线语音模型 → ③ 配置 `MAP_API_KEY`（或使用板端绑定凭证）运行 `python3 scripts/synthesize_voice_pack.py` 生成音频包，再执行 `./scripts/start_pineashow.sh` 即刻开玩！
