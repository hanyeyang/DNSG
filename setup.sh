#!/bin/bash
# DNSG 一键安装脚本（仅支持 macOS）
# 用法：把整个 dnsg 文件夹发给对方，对方在文件夹里执行  bash setup.sh
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
echo "🔧 DNSG 安装中…"
echo "   安装目录：$SCRIPT_DIR"

# 1) 检查 macOS
if [ "$(uname)" != "Darwin" ]; then
  echo "❌ 本工具仅支持 macOS，当前系统不是 Mac。"
  exit 1
fi

# 2) 找 python3
if ! command -v python3 >/dev/null 2>&1; then
  echo "❌ 没找到 python3。请先安装 Python："
  echo "   - 打开终端运行：xcode-select --install（装命令行工具，自带 python3）"
  echo "   - 或从 https://www.python.org 下载安装"
  exit 1
fi
PYTHON_BIN="$(command -v python3)"
echo "✅ 使用 Python：$PYTHON_BIN"

# 3) 安装依赖（Flask、requests）
echo "📦 安装依赖（Flask、requests）…"
if "$PYTHON_BIN" -m pip install -r "$SCRIPT_DIR/requirements.txt" 2>/dev/null \
   || pip3 install -r "$SCRIPT_DIR/requirements.txt"; then
  echo "✅ 依赖就绪"
else
  echo "❌ 依赖安装失败，请检查网络或 Python 环境后重试。"
  exit 1
fi

# 4) 生成 .env（不覆盖已有）
ENV_FILE="$SCRIPT_DIR/.env"
if [ ! -f "$ENV_FILE" ]; then
  cp "$SCRIPT_DIR/.env.example" "$ENV_FILE"
  echo "⚠️ 已生成 .env，请打开填入你自己的智谱 GLM key："
  echo "     编辑 $ENV_FILE ，把 GLM_API_KEY=你的密钥 填好"
  echo "   不填也能记录和查看看板，只是 AI 总结用不了。"
else
  echo "✅ .env 已存在，跳过"
fi

# 5) 生成 launchd 开机自启 plist（按本机真实路径替换占位符）
PLIST_SRC="$SCRIPT_DIR/com.dnsg.tracker.plist.template"
PLIST_DST="$HOME/Library/LaunchAgents/com.dnsg.tracker.plist"
if [ -f "$PLIST_SRC" ]; then
  sed -e "s|__PYTHON_BIN__|$PYTHON_BIN|g" \
      -e "s|__INSTALL_DIR__|$SCRIPT_DIR|g" \
      "$PLIST_SRC" > "$PLIST_DST"
  echo "✅ 已生成开机自启配置：$PLIST_DST"
fi

# 6) 启动服务（先停掉可能残留的旧进程，再加载并立即启动）
echo "🚀 启动服务…"
pkill -f "$SCRIPT_DIR/server.py" 2>/dev/null || true
launchctl unload "$PLIST_DST" 2>/dev/null || true
if launchctl load "$PLIST_DST" 2>/dev/null; then
  launchctl kickstart -k "gui/$(id -u)/com.dnsg.tracker" 2>/dev/null || true
  echo "✅ 已设为开机自启并启动"
else
  echo "⚠️ 开机自启配置已写入，但当前环境无法加载（常见于受限终端）。"
  echo "   手动启动：cd '$SCRIPT_DIR' && $PYTHON_BIN server.py"
fi

echo ""
echo "🌐 首次运行若弹出「辅助功能」授权，请点允许（用于读取窗口标题）。"

# 7) 自动打开看板：双击文件夹里的 DNSG.webloc 快捷方式
WEBLOC="$SCRIPT_DIR/DNSG.webloc"
if [ -f "$WEBLOC" ]; then
  sleep 2
  echo "🚀 正在打开看板…（以后想打开，双击文件夹里的 DNSG.webloc 即可）"
  open "$WEBLOC" 2>/dev/null || echo "  浏览器未自动打开？手动访问 http://127.0.0.1:5050"
else
  echo "🌐 请在浏览器打开：http://127.0.0.1:5050"
fi
