# DNSG（仅支持 macOS）

> ⚠️ 本工具只能在 Mac 上运行，Windows 和 Linux 用不了。

一个记录你每天用电脑情况的本地小工具：自动追踪你在用什么软件/网页，生成每日、每周报表，还能用 AI 写总结。

## 怎么用（三步）

1. **装依赖（只需一次）**：程序运行需要先装几个现成的"零件库"。在终端运行：
   `pip3 install -r requirements.txt`
   （装的是 Flask、requests、python-dotenv 三个库，以后不用再装。）
2. **启动**：把程序跑起来，它会开始记录并开一个本地网页：
   `cd ~/DNSG && python3 server.py`
3. **打开看结果**：浏览器访问 http://127.0.0.1:5050

## 开机自动运行（可选）

不想每次手动启动？让 Mac 登录时自动开：
`launchctl load ~/Library/LaunchAgents/com.dnsg.tracker.plist`
（开启后，每次开机/登录自动启动，程序崩了也会自动重启。）

## 提醒

- ⚠️ 项目必须放在普通目录（如 `~/DNSG`），**不要放桌面/文档**，否则开机自启会被系统拦住。
- AI 总结需要 DeepSeek key：复制 `.env.example` 为 `.env` 并填入（当前仅支持 DeepSeek）。
- 离开电脑时（两段使用之间），会弹出窗口请你标注刚才在做什么，AI 总结会结合这些标注。
- 使用记录和密钥存于 `data/` 和 `.env`，已被忽略，不会上传到 GitHub。
- 改后端代码后需重启服务；改前端刷新页面即可。
