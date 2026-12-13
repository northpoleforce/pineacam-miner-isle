# Contributing to PineaShow (`pineacam-miner-isle`)

欢迎为松果CAM 多模态具身伴侣贡献新外设驱动、新动画表情、音色模板或网关能力！

## 开发规范

1. **严守 1 GiB 内存红线**：任何新增板端模块必须实测 OS RSS 与 Axera CMM 占用，确保全功能并发后剩余可用 OS 内存 $\ge 150\text{ MiB}$。
2. **禁止在板端混用 `arecord -c 1`**：Axera 编解码器采集须统一走 `maix.audio.Recorder(sample_rate=16000, channel=1, format=FMT_S16_LE, block=False)`，播放统一走 `aplay -D plughw:0,1`。
3. **前端 SDK 兼容性**：`web-sdk/pineacam.js` 保持零外部依赖与 ES6 兼容（不使用 `?.` 或 `??`），确保老版本微信 X5 / iOS Safari 正常加载，320px/390px 窄屏零横向溢出。
4. **安全与合规**：严禁提交任何 `.env`、个人 API Key、设备私钥（`device_p256.pem` / `binding.json`）、个人 Wi-Fi 密码或未获授权的第三方版权音频二进制。

## 提交前检查

```bash
python3 -m py_compile pineashow/*.py server/*.py scripts/*.py
python3 -m unittest discover -s tests -v
node --check web-sdk/pineacam.js
bash -n scripts/*.sh
```
