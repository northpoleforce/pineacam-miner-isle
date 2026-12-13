# 🌲 PineaShow — 松果CAM（PineaCAM）多模态具身伴学桌宠

[![Hardware](https://img.shields.io/badge/Hardware-PineaCAM%20%2F%20MaixCAM2%201GiB-2ea44f)](https://openbmb.cn/docs/en/hardware/pineacam/introduction)
[![Models](https://img.shields.io/badge/OpenBMB%20MAP-MiniCPM5%20%7C%20MiniCPM--V%20%7C%20VoxCPM2-ff9237)](https://platform.modelbest.cn/)
[![Onboard AI](https://img.shields.io/badge/Edge%20AI-AX630C%20VNPU%20%2B%20sherpa--onnx-1f6feb)](docs/ARCHITECTURE.md)
[![Main Game](https://img.shields.io/badge/Game-Miner%20Isle%20%E7%9F%BF%E5%B7%A5%E5%B2%9B-f5b82e)](https://github.com/northpoleforce/miner-isle)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

> **让 1 GiB 内存的松果CAM（AX630C）变身能看懂表情、听懂语音唤醒、实时流式听题、自带声光梗剧场与体感交互的多模态具身桌宠。**  
> 专为 [《矿工岛 · Miner Isle》](https://github.com/northpoleforce/miner-isle)（[在线试玩](https://northpoleforce.top/miner-isle/)）打造，同时提供零侵入前端 SDK 与 5G 手机跨网遥控网关，可轻松复用到任意 Web 互动应用或教育硬件项目。

---

## ✨ 核心特性（9 项板载硬件全链路协同）

| 能力维度 | 端云分工 | 实机效果与亮点 |
|---|---|---|
| 🎭 **声光梗剧场（FR-01）** | 本地 48kHz WAV + 2.4" 触屏 + `B25` LED | 挂载游戏 6 大判对/判错点：答对播赞美音效 + 举爪动画 + 暖光双闪；答错播嘲讽大笑 + 震屏动画 + 高频爆闪（四级音频优先级仲裁） |
| 👁️ **端侧情绪守护（FR-02）** | AX630C **VNPU**（5 FPS `yolov8n_face + face_emotion`，仅 `12.96 ms`） | 5 秒视觉滑窗 × 游戏连错/停滞融合状态机 + 55 秒冷静期，自动播报 `VoxCPM2` 克隆的关卡专属暖心鼓励语料 |
| 🎤 **纯板端离线听觉 + 云端答疑（FR-03）** | A53 **CPU** 双线程 `maix.audio.Recorder` + `sherpa-onnx 2.0.4` + OpenBMB MAP | 离线 3.3M INT8 唤醒（**RTF 0.44**，室内多人对话 0 误唤醒）+ 14M 流式中文 ASR（**RTF 0.45**，屏幕实时滚动字幕）→ `MiniCPM5-15B-A2.5B` 结合当前关卡纠错答疑（`1.7s`）→ `VoxCPM2` 萌音播报 |
| 🤸 **物理体感防社死（FR-04）** | ST **`LSM6DSOW`** 6 轴 IMU (25 Hz) + `CW2015` 电量计 | 嘈杂展会**轻拍机身 2 下**唤醒、**倒扣机身**瞬间物理静音（翻回正面自动恢复）、点击屏幕随时触发/退出 |
| 📱 **评委手机端 + 5G 跨网遥控（FR-05）** | `web-sdk/` + `server/qa_gateway.py` | 攻克 iOS Safari / 微信手势音频解锁；无硬件手机走 `/api/qa` 实时合成（热缓存 `200.9 ms`）；现场评委 5G 手机扫 `?room=pinea01` 即可跨网遥控桌上实体松果CAM |

---

## 🏗️ 系统架构总览

```mermaid
flowchart LR
    WEB["桌面 / 手机浏览器\n(web-sdk/pineacam.js)"]
    GW["云端网关 server/qa_gateway.py\n/api/qa (缓存+限流) · /ws/{room} 中继"]

    subgraph BOARD["松果CAM 板端 pineashow/ (1 GiB = 447MB RAM + 512MB CMM)"]
        APP["app_main.py\nFastAPI + WS :8787"]
        VIS["vision_emotion.py\nVNPU 5 FPS 人脸情绪"]
        EAR["voice_ear.py\nCPU nice-5 拾音 + KWS + 流式 ASR"]
        IO["display_ui + hardware_io + audio_mgr\n2.4寸触屏 · B25灯 · IMU · ALSA仲裁"]
        APP <--> VIS & EAR & IO
    end

    MAP["OpenBMB MAP 云端\nMiniCPM5-15B-A2.5B · MiniCPM-V-4.7 · VoxCPM2"]

    WEB -- "本机隧道 ws://127.0.0.1:8787/ws" --> APP
    WEB -- "5G 跨网 ?room=pinea01" --> GW
    GW <--> APP
    WEB -. "无硬件手机独立模式" .-> GW
    GW --> MAP
    APP <--> MAP
```

---

## 📊 真机实测硬指标（MaixCAM2 1 GiB 实测）

| 指标项 | 实测数值 | 说明 |
|---|---:|---|
| **全功能并发内存占用** | **`229 / 447 MiB`** | 视觉 VNPU + KWS + 流式 ASR + 屏显 + IMU + FastAPI 全开后，**仍余 `201 MiB` 可用内存**，温度 `39.4–42.4°C` |
| **端侧 VNPU 人脸情绪级联** | **`12.96 ms` (77.2 FPS)** | `yolov8n_face` + `face_emotion`（CMM 71 MB），5 FPS 运行几乎零负担 |
| **纯板端离线唤醒 (KWS)** | **RTF `0.44`**（单核 A53） | `sherpa-onnx` 3.3M INT8，零 NPU 冲突，室内多人聊天零误唤醒 |
| **纯板端流式识别 (ASR)** | **RTF `0.45`**（单核 A53） | `sherpa-onnx` 14M 流式 Zipformer，边说边出实时字幕，停顿后 0ms 额外转写等待 |
| **云端问答推理 (`MiniCPM5-15B-A2.5B`)** | **`1.37–1.70 s`** | 512K 上下文 + 关卡知识库 + 语音同音字自动纠错 |
| **云端语音合成 (`VoxCPM2`)** | **TTFB `475 ms`** | 48kHz 高保真零样本音色克隆，已内置 `0xFFFFFFFF` 流式 WAV 头修复 |
| **手机云网关热点缓存** | **`200.9 ms`** | 首次实时合成 `5.27 s`，标准服务器 `ffmpeg` 11.8× 压为 32kbps MP3 |

---

## 🚀 快速开始（3 步跑通真机）

### 前置条件
1. 松果CAM（PineaCAM）已连网并在 [OpenBMB MAP 平台](https://platform.modelbest.cn/) 完成扫码绑定（或在 `.env` 配置 `MAP_API_KEY`）。
2. 本机已配置免密 SSH 别名 `pineacam`（USB 直连默认 `10.100.227.1`）或 `pineacam-wifi`（局域网 IP / mDNS）。

### 第 1 步：一键部署板端代码与离线语音模型
```bash
git clone https://github.com/northpoleforce/pineacam-miner-isle.git
cd pineacam-miner-isle

# 自动同步 pineashow/、在板端安装 sherpa-onnx-core 2.0.4 并下载 3.3M KWS + 14M 流式中文 ASR 模型
./scripts/deploy_to_board.sh
```

### 第 2 步：准备音频包（自动 `VoxCPM2` 合成或自定义替换）
> 出于开源合规与仓库轻量化原则，本仓库不含第三方版权音视频二进制文件。你可以用自带脚本一键通过 `VoxCPM2` 合法合成全套 48kHz WAV + 32kbps MP3 音频包，或按 [audio/README.md](audio/README.md) 放入你自己的参考原声：
```bash
cp .env.example .env
# 如在电脑端执行，在 .env 中填入 MAP_API_KEY；如在已绑定的松果CAM 上执行，可直接复用设备签名凭证
python3 scripts/synthesize_voice_pack.py --output-dir ./audio/generated
```

### 第 3 步：一键启动并建立本地安全隧道
```bash
# 停原厂桌面、拉起板端 PineaShow，并建立 127.0.0.1:8787 SSH 隧道（规避 HTTPS Mixed Content）
./scripts/start_pineashow.sh
# 无线 Wi-Fi 场景：PINEA_HOST=pineacam-wifi ./scripts/start_pineashow.sh
```
启动完成后：
- 直接对松果CAM 喊 **「奶龙奶龙」**、**轻拍机身 2 下** 或点屏幕下方 **「点我 / 问奶龙」**，等屏幕翻成 **「请说话！奶龙在听…」** 后即可提问！
- 打开《矿工岛》（本地或 `https://northpoleforce.top/miner-isle/`），点右上角 **📷 →「🔌 连本机隧道」** 立即开启声光联动！
- 如需恢复松果CAM 出厂桌面，点击屏幕右下角 **「退出」** 或运行 `./scripts/restore_launcher.sh`。

---

## 📁 仓库结构与文档导航

```text
pineacam-miner-isle/
├── pineashow/                  # 松果CAM 板端核心服务（8 模块，Python 3.13 + MaixPy）
├── server/                     # 手机端云网关（/api/qa 合成+缓存限流 & /ws/{room} 5G 中继）+ Nginx 配置模板
├── web-sdk/                    # 零依赖 ES6 前端桥接与手机底部抽屉 SDK（pineacam.js + pineacam.css）
├── scripts/                    # 部署、路演隧道、音色包可复现合成、USB 无网代理、原厂桌面恢复脚本
├── audio/                      # 音频包目录规范与自定义/克隆指南
├── tests/                      # 离线单元测试与网关双向 WSS 中继测试
└── docs/                       # 完整深度工程文档库
```

### 📚 深度文档索引
- 📘 **[松果CAM 硬件全栈工程手册](docs/HARDWARE_HANDBOOK.md)** — 一文贯通硬件核验、架构、Benchmark、排坑与路演 SOP
- 🏛️ **[系统架构与 1 GiB 内存/线程模型](docs/ARCHITECTURE.md)** — 异构分工、音频优先级仲裁、双信号情绪融合公式
- 🔌 **[WebSocket & HTTP 通信协议规范](docs/API_PROTOCOL.md)** — 完整 JSON 消息 Schema，便于接入任何第三方前端或游戏
- 🧯 **[松果CAM 真机 6 大硬核排坑实录](docs/HARDWARE_PITFALLS.md)** — 含 Axera `arecord -c 1` 奇偶零填充 Bug、ONNX 版本隔离、`VoxCPM2` 流式 WAV 头修复等一手实证
- 🛠️ **[部署、绑定与三场景路演运维指南](docs/DEPLOYMENT.md)** — USB/Wi-Fi 免密、无网 USB 代理、Nginx HTTPS/WSS 生产部署、5G 跨网遥控与故障排查
- 🔊 **[音频资产规范与自定义/克隆指南](audio/README.md)** — 板端 48kHz WAV 与手机端 32kbps MP3 合成及替换说明

---

## 🧪 本地开发与测试

```bash
# 1. 运行离线单元测试（WAV 流式头修复、知识库路由、Prompt 纠错、状态校验）
python3 -m unittest discover -s tests -v

# 2. 检查全部脚本与前端 SDK 语法
python3 -m py_compile pineashow/*.py server/*.py scripts/*.py
node --check web-sdk/pineacam.js
bash -n scripts/*.sh
```

---

## 🤝 关联项目与鸣谢

- 主项目：**[northpoleforce/miner-isle](https://github.com/northpoleforce/miner-isle)** — 《矿工岛 · Miner Isle》游戏化 Bittensor 学习指南
- 硬件与模型底座：[OpenBMB PineaCAM](https://openbmb.cn/docs/en/hardware/pineacam/introduction) · [MAP 开放平台](https://platform.modelbest.cn/) · [Sipeed MaixPy](https://wiki.sipeed.com/maixpy/) · [k2-fsa / sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)

## 📄 License

源码与文档基于 [MIT License](LICENSE) 开源。请确保你自行合成或替换的音频素材遵守当地法律法规及音色/版权授权规范。
