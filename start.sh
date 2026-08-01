#!/bin/bash
cd "$(dirname "$0")"

# 只启动网页服务；追踪器由 server.py 在 __main__ 里自动拉起，避免重复进程
echo "仪表盘: http://127.0.0.1:5050"
python3 server.py
