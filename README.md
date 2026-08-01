# DNSG

记录电脑使用情况（macOS 专用，纯本地运行）。

## 使用

1. 装依赖：`pip3 install -r requirements.txt`
2. 启动：`cd ~/ni && python3 server.py`
3. 打开：浏览器访问 http://127.0.0.1:5050

## 开机自启

```bash
launchctl load ~/Library/LaunchAgents/com.ni.tracker.plist
```

## 提醒

- ⚠️ 项目必须放在普通目录（如 `~/ni`），**不要放桌面/文档**，否则开机自启会被系统拦截。
- AI 总结需要 DeepSeek key：复制 `.env.example` 为 `.env` 并填入（当前仅支持 DeepSeek）。
- 使用记录和密钥存于 `data/` 和 `.env`，已被忽略，不会上传到 GitHub。
- 改后端代码后需重启服务；改前端刷新页面即可。
