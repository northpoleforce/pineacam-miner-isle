# WebSocket & HTTP 通信协议规范（v1.0）

PineaShow 板端服务（默认 `:8787`）与云端手机网关（默认 `:8790`）采用统一的轻量 JSON 协议，便于《矿工岛 · Miner Isle》或任何第三方 Web/桌面/移动端应用快速接入。

---

## 1. 连接端点

| 场景 | 协议端点 | 说明 |
|---|---|---|
| **板端本地直连 / SSH 隧道** | `ws://127.0.0.1:8787/ws` | 桌面电脑配合 `./scripts/start_pineashow.sh` 使用，兼容 HTTPS 页面零 Mixed Content |
| **板端局域网直连** | `ws://<BOARD_IP>:8787/ws` | 适用于 HTTP 本地页或内网客户端 |
| **5G 跨网中继（板端出站）** | `wss://<DOMAIN>/miner-isle/ws/<room>?role=device` | 板端主动建连 `server/qa_gateway.py` |
| **5G 跨网中继（手机接入）** | `wss://<DOMAIN>/miner-isle/ws/<room>?role=client` | 评委手机 URL 带 `?room=<room>` 自动连入 |

---

## 2. WebSocket 消息格式

### 2.1 前端 → 板端（Client to Device）

#### ① 游戏事件与上下文同步（`game.event`）
```json
{
  "type": "game.event",
  "event": "game.praise",
  "ts": 1765612800000,
  "payload": {
    "view": "stage",
    "stage": 0,
    "stageErrors": 1,
    "streakErrors": 0,
    "stageChanged": false,
    "summary": "第 1 岛 限时交付通关！",
    "lastOutcome": "均衡芯 420ms 在 500ms 截单线下获胜"
  }
}
```
支持的 `event` 枚举：
- `game.praise` / `game.praise_epic`：触发赞美音效 + 屏幕欢呼 + `B25` 暖光双闪 + 清零情绪连错计数
- `game.laugh`：触发嘲讽大笑 + 屏幕震动爆笑 + `B25` 高频爆闪 + 递增连错权重
- `context.sync`：同步当前页面视图、关卡编号（`0`–`5`）及错题数，供奶龙答疑与灭建国关卡台词路由使用
- `encourage.trigger`：手动触发一次鼓励播报（用于试音/演示）
- `qa.trigger`：远程触发松果CAM 播放唤醒音并开启板端麦克风流式听题

#### ② 文字提问直达板端播报（`qa.ask`）
```json
{
  "type": "qa.ask",
  "question": "为什么C占35%薄荷反而掉分？",
  "context": { "view": "stage", "stage": 2, "stageErrors": 1 }
}
```

#### ③ 远程静音控制（`hardware.mute`）与心跳（`ping`）
```json
{ "type": "hardware.mute", "muted": true }
```
```json
{ "type": "ping" }
```

---

### 2.2 板端 → 前端（Device to Client）

#### ① 硬件健康与状态推送（`hardware.status` / `pong`）
连接建立瞬间及静音状态切换时主动推送：
```json
{
  "type": "hardware.status",
  "payload": {
    "online": true,
    "device": "PineaCAM (maixcam2)",
    "muted": false,
    "flippedMuted": false,
    "emotion": "neutral",
    "frustration": 0.0,
    "facePresent": false,
    "visionReady": true,
    "micReady": true,
    "kwsReady": true,
    "asrReady": true,
    "mapReady": true,
    "clients": 1,
    "batteryPct": 100,
    "batteryV": 4.16,
    "cpuTempC": 40.4
  }
}
```

#### ② 情绪鼓励触发通知（`encourage.fired`）
```json
{
  "type": "encourage.fired",
  "payload": {
    "emotion": "sad",
    "score": 0.78,
    "clip": "mie_02_stage1.wav",
    "text": "别急眼，听叔一句劝！限时交付不是越慢越准就行，盯着截单时间选矿机，稳住你能行！"
  }
}
```

#### ③ 语音答疑状态流转（`qa.state`）与回答回传（`qa.answer`）
`state` 取值依次为：`waking`（提示音播报中）→ `listening`（麦克风已就绪）→ `thinking`（大模型推理中）→ `idle`（未识别超时返回）。
```json
{ "type": "qa.state", "payload": { "state": "listening" } }
```
```json
{
  "type": "qa.answer",
  "payload": {
    "question": "为什么这关深思芯超时了",
    "answer": "500ms 截单线下深思芯 680ms 超时直接 0 分，换 420ms 的均衡芯就能稳过！",
    "source": "pineacam_board"
  }
}
```

---

## 3. HTTP REST 接口

### 3.1 板端 HTTP API（`:8787`）
- `GET /api/status`：返回 `hardware.status` 同构 JSON（用于健康检查）
- `POST /api/event`：与 WS `game.event` 等价，`{"event": "game.praise", "payload": {...}}`
- `POST /api/qa`：`{"question": "...", "context": {...}, "speak": true}`
- `POST /api/mute`：`{"muted": true}`

### 3.2 云端手机网关 HTTP API（`server/qa_gateway.py`，`:8790`）
同时挂载于 `/api/*` 与 `/miner-isle/api/*`：
- `GET /api/health`：返回 `{"ok": true, "mapReady": true, "rooms": {...}}`
- `POST /api/qa`：
  - 请求体：`{"question": "为什么C占35%薄荷反而掉分？", "context": {"view": "stage", "stage": 2}, "needAudio": true}`
  - 响应体：
    ```json
    {
      "ok": true,
      "question": "为什么C占35%薄荷反而掉分？",
      "answer": "因为κ=0.5按权益加权中位数裁剪...",
      "audioB64": "<Base64 encoded 32kbps MP3 or 16kHz WAV>",
      "audioMime": "audio/mpeg",
      "latencyMs": 5272,
      "source": "cloud_api",
      "cached": false
    }
    ```
  - 保护策略：相同 `(question, stage, view, needAudio)` 命中磁盘缓存（~`200 ms` 瞬返）；默认单 IP 每分钟上限 `18` 次（超限返回 `HTTP 429`）。
