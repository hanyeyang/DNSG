#!/bin/bash
cd "$(dirname "$0")"
rm -f .tracker.pid

# 启动追踪器（后台）
python3 tracker.py &
TRACKER_PID=$!
echo "追踪器已启动 (PID: $TRACKER_PID)"

# 等待追踪器写入第一条数据
sleep 3

# 启动网页服务（前台）
echo "仪表盘: http://127.0.0.1:5050"
python3 server.py
