# 部署、绑定与三场景路演运维指南

---

## 1. 松果CAM 连接与免密 SSH 配置

### 方式 A：USB Type-C 直连（零网络依赖，延迟 < 1.1 ms）
将松果CAM 用数据线连上电脑后，设备会自动虚拟出 CDC-NCM 网卡（常见网段 `10.100.227.1`，具体可在板子「设置 → 设备信息」查看，默认密码 `sipeed`）：

```bash
ssh-copy-id root@10.100.227.1
```

在 `~/.ssh/config` 中添加别名（建议同时配好 USB 与 Wi-Fi 两个别名）：
```sshconfig
Host pineacam
  HostName 10.100.227.1
  User root
  ServerAliveInterval 15

Host pineacam-wifi
  HostName <YOUR_BOARD_LAN_IP_OR_MDNS.local>
  User root
  ServerAliveInterval 15
```

### 方式 B：Wi-Fi 配网与 MAP 账号绑定
1. 在板子屏幕「设置 → Wi-Fi」连接路由器或手机热点（如无屏可写 `/boot/wifi.ssid` 与 `/boot/wifi.pass`）。
2. 访问 [OpenBMB MAP 平台](https://platform.modelbest.cn/) 手机号登录 → 点击 **「绑定松果CAM（Bind PineaCAM）」** → 在板子打开任意 ModelBest 应用扫码绑定即可获得设备签名凭证与试算额度。
3. **无 Wi-Fi 临时救场**：若现场没有 Wi-Fi，可在电脑端运行 `python3 scripts/usb_connect_proxy.py 18080`，配合 `ssh -R 18080:127.0.0.1:18080 pineacam` 让板子通过 USB 共享电脑网络。

---

## 2. 一键部署板端代码与离线语音模型

```bash
./scripts/deploy_to_board.sh
# 若走无线部署：PINEA_HOST=pineacam-wifi ./scripts/deploy_to_board.sh
```
脚本将自动完成：
1. 同步 `pineashow/*.py` 至板端 `/root/pineashow/` 并通过 `py_compile` 校验；
2. 安装 `sherpa-onnx==2.0.4` 与 `sherpa-onnx-core==2.0.4`（清华源加速）；
3. 拉取并解压 `sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01`（KWS 唤醒）与 `sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23`（流式中文 ASR）至 `/root/pineashow/models/`。

---

## 3. 生成或替换音频资产包

```bash
# 方式 1：使用 VoxCPM2 自动合成全套 48kHz WAV（板端）+ 32kbps MP3（手机端）
export MAP_API_KEY="你的个人 MAP API Key"
python3 scripts/synthesize_voice_pack.py --output-dir ./audio/generated --push-to-board pineacam

# 方式 2：若已手握自定义原声，按 audio/README.md 放入对应文件名后直接 scp 同步即可
```

---

## 4. 三种路演运行姿势

### 姿势 A：桌面电脑 + 桌上松果CAM（最稳推荐）
```bash
./scripts/start_pineashow.sh
```
打开《矿工岛》（本地或 `https://northpoleforce.top/miner-isle/`），点右上角 **📷 →「🔌 连本机隧道」**，绿点亮起即联通。

### 姿势 B：评委手机独立体验（无需松果CAM）
在公网服务器部署 `server/qa_gateway.py` 并通过 Nginx 同源反代（参考 [server/nginx-miner-isle.conf.example](../server/nginx-miner-isle.conf.example)）：
```bash
pip3 install -r requirements-gateway.txt
export MAP_API_KEY="你的个人 MAP API Key"
export NAILONG_REF_WAV="/path/to/nailong_wakeup.wav"
export QA_GATEWAY_PORT=8790
python3 server/qa_gateway.py
```

### 姿势 C：5G 评委手机跨网扫码遥控桌上实体松果CAM
在服务器启动 `qa_gateway.py` 后，带中继参数启动板端：
```bash
PINEASHOW_RELAY_WS="wss://your-domain.example/miner-isle/ws/pinea01?role=device" ./scripts/start_pineashow.sh
```
评委手机扫码访问 `https://your-domain.example/miner-isle/?room=pinea01` 即可跨网驱动桌上松果CAM 声光联动！

---

## 5. 常用排障与恢复命令

- **一键健康巡检**：
  ```bash
  ssh pineacam 'curl -s http://127.0.0.1:8787/api/status; echo ""; free -h'
  ```
  正常状态下 `visionReady`、`micReady`、`kwsReady`、`asrReady`、`mapReady` 应全部为 `true`，可用内存约 `180–210 MiB`。
- **查看实时语音与问答日志**：
  ```bash
  ssh pineacam 'tail -f /root/pineashow/pineashow.log'
  ```
- **退出 PineaShow 并恢复松果CAM 出厂桌面**：
  ```bash
  ./scripts/restore_launcher.sh
  ```
