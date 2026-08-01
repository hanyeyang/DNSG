# DNSG

一个帮你记录电脑使用情况的工具：追踪前台应用/网页、生成每日与每周报表，并可用 DeepSeek 生成 AI 日报总结。

---

## ⚠️ 系统与环境要求（务必先看）

1. **仅支持 macOS**：项目依赖 `osascript`、`lsappinfo` 以及 macOS Launch Agent 来做后台追踪与开机自启，其他系统无法运行。
2. **Python 3.9+**：macOS 自带 `/usr/bin/python3` 即可，无需额外安装；不要用太老的版本。
3. **第三方依赖**（装到用户目录即可）：
   ```
   pip3 install Flask requests python-dotenv
   ```
   或 `pip3 install -r requirements.txt`。
4. **端口 5050**：仪表盘运行在 `http://127.0.0.1:5050`，请确保该端口未被占用。

---

## 📁 项目必须放在「非保护目录」（最容易踩的坑）

> **强烈建议把项目放在普通目录，例如 `~/ni`（即 `/Users/hyy/ni`）。**

**不要放在 `桌面(Desktop)`、`文档(Documents)`、`下载(Downloads)` 这类目录！**

原因：macOS 对这些目录有 TCC 保护，开机自启的后台进程（launchd）**没有权限读取/执行其中的脚本**，会直接报：

```
/bin/bash: .../start.sh: Operation not permitted
getcwd: cannot access parent directories: Operation not permitted
```

结果就是「开机自启失效」，服务起不来、页面打不开。把项目挪回 `~/ni` 这类普通目录即可解决。

---

## 🚀 安装与开机自启

1. 把项目放在 `~/ni`（`/Users/hyy/ni`）。
2. 准备自启配置（已随仓库提供的 `com.ni.tracker.plist` 会放在 `~/Library/LaunchAgents/`）：
   - `RunAtLoad`：登录时自动启动。
   - `KeepAlive`：进程崩溃会自动重启。
3. 加载自启（在终端执行一次）：
   ```bash
   launchctl unload ~/Library/LaunchAgents/com.ni.tracker.plist 2>/dev/null
   launchctl load ~/Library/LaunchAgents/com.ni.tracker.plist
   ```
4. 打开仪表盘：浏览器访问 `http://127.0.0.1:5050`（或双击 `ni.webloc`）。

> 说明：`server.py` 启动时会自动拉起追踪器（`tracker.py`），无需手动分别启动。

---

## 🔑 API Key 配置（DeepSeek）

AI 总结功能通过 DeepSeek 的大模型接口生成，需要你**自己**的 DeepSeek API Key。

> **关于密钥安全（说清楚）：** 本仓库**不含任何密钥**——代码从本地 `.env` 读取 key（`server.py` 里是 `os.getenv("DEEPSEEK_API_KEY", "")`），而 `.env` 已被 `.gitignore` 排除、从未进过 git。所以：
> - 别人把代码下载下来，得到的是**零密钥**的源码，只能填自己的 key，动不了你的；
> - 这条提醒是给**开发者 / 贡献者**的：千万别把自己的 key 硬编码进 `server.py` 再提交，否则一 push 就泄露。

1. 复制模板并填入你的 Key：
   ```bash
   cp .env.example .env
   ```
2. 编辑 `.env`，填入：
   ```
   DEEPSEEK_API_KEY=sk-你的密钥
   ```
3. `server.py` 会通过 `python-dotenv` 自动读取 `.env`，不填则 AI 总结功能返回友好提示、不影响其他功能。

> **当前仅支持 DeepSeek**：代码固定调用 `https://api.deepseek.com/v1/chat/completions`，模型为 `deepseek-v4-flash`。若想换用 OpenAI / 通义 / 其他大模型，需要自行修改 `server.py` 里的 API 地址与模型名——不是换个 key 就能通用的。

---

## 🔒 隐私说明

- `data/`（使用记录）、`.env`（密钥）、`logs/`、`*.bak` 等已被 `.gitignore` 排除，**不会上传到 GitHub**。
- 提交前请确认没有把密钥硬编码进 `server.py`（历史上曾因此重建过仓库）。

---

## ❓ 常见问题 / 排错

**Q：页面打不开 / 显示 500？**
- 先确认服务进程在跑：`lsof -ti:5050`。
- 若没跑，按上面「安装与开机自启」重新 `launchctl load`，或临时手动启动：
  ```bash
  cd ~/ni
  python3 server.py
  ```
- 若日志出现 `Operation not permitted`，99% 是项目放进了 Desktop 等受保护目录 —— 挪回 `~/ni`。

**Q：重启电脑后不会自动打开？**
- 检查自启配置是否加载：`launchctl list | grep com.ni.tracker`。
- 未加载就重新 `launchctl load` 一次；仍无效多半是项目路径在受保护目录（见上）。

**Q：改完代码不生效？**
- 前端（`templates/index.html`）改动刷新浏览器即可（已开启自动重载）。
- 后端（`server.py` / `tracker.py`）改动需重启服务。
