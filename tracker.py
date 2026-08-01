#!/usr/bin/env python3
"""后台追踪当前活跃应用的使用时长，并嗅探“正在做什么”：浏览器前台标签页的 URL+标题、
以及任意应用前台窗口的内容（如 B 站客户端视频名、文档名等），记录到 activities（macOS）。"""

import json
import re
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
PID_FILE = Path(__file__).parent / ".tracker.pid"
BROWSERS = ("Safari", "Google Chrome", "Chrome", "Chromium", "Brave Browser", "Microsoft Edge", "Firefox")


# 浏览器 -> AppleScript（读取前台标签页 URL + 标题）
BROWSER_SCRIPTS = {
    "Safari": 'tell application "Safari"\n  return (URL of front document) & "|||" & (name of front document)\nend tell',
    "Google Chrome": 'tell application "Google Chrome"\n  return (URL of active tab of front window) & "|||" & (title of active tab of front window)\nend tell',
    "Chrome": 'tell application "Google Chrome"\n  return (URL of active tab of front window) & "|||" & (title of active tab of front window)\nend tell',
    "Microsoft Edge": 'tell application "Microsoft Edge"\n  return (URL of active tab of front window) & "|||" & (title of active tab of front window)\nend tell',
    "Arc": 'tell application "Arc"\n  return (URL of active tab of front window) & "|||" & (title of active tab of front window)\nend tell',
    "Brave Browser": 'tell application "Brave Browser"\n  return (URL of active tab of front window) & "|||" & (title of active tab of front window)\nend tell',
}

# 需要抓 URL 的浏览器集合
BROWSER_NAMES = set(BROWSER_SCRIPTS.keys())


def extract_domain(url):
    """从 URL 中提取主机名（去掉 www. 前缀）."""
    if not url:
        return ""
    m = re.search(r"https?://([^/?#]+)", url, re.I)
    if not m:
        return ""
    host = m.group(1)
    if host.startswith("www."):
        host = host[4:]
    return host


def capture_browser_tab(browser):
    """读取指定浏览器的前台标签页 URL + 标题。无权限/失败时返回 None."""
    script = BROWSER_SCRIPTS.get(browser)
    if not script:
        return None
    try:
        result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=5)
        if result.returncode == 0 and "|||" in result.stdout:
            url, title = result.stdout.strip().split("|||", 1)
            return {"url": url.strip(), "title": title.strip()}
    except Exception:
        pass
    return None


def get_front_window_title():
    """通过 System Events 取前台窗口标题（只需辅助功能权限，无需逐个 App 授权）。
    可覆盖：B 站客户端视频标题、各类文档名、Safari/Chrome 的页面标题等。"""
    try:
        result = subprocess.run(
            ["osascript", "-e",
             'tell application "System Events" to tell (first process whose frontmost is true) to get name of front window'],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            t = result.stdout.strip()
            if t and len(t) > 1:
                return t
    except Exception:
        pass
    return None


def capture_activity(current_app):
    """捕获“当前正在做什么”：浏览器 -> URL+标题；其他 App -> 前台窗口标题。"""
    if current_app in BROWSER_NAMES:
        info = capture_browser_tab(current_app)
        if info and info.get("url"):
            return {
                "type": "web",
                "title": info["title"],
                "url": info["url"],
                "domain": extract_domain(info["url"]),
            }
        # 退化：拿不到 URL（未授权自动化控制该浏览器）就退而取窗口标题
        title = get_front_window_title()
        if title:
            return {"type": "web", "title": title, "url": "", "domain": ""}
    # 非浏览器 / 没拿到内容：取前台窗口标题（如 B 站客户端视频名、文档名）
    title = get_front_window_title()
    if title:
        return {"type": "app", "title": title, "url": "", "domain": ""}
    return None


# 注：B 站浏览记录(content_views) 已废弃；B 站客户端视频名经 capture_activity 的窗口标题进入 activities。


# Bundle ID → 规范应用名。飞书、微信等均为 Electron 内核，显示名会串台，
# 用 bundle ID 才能稳定区分（com.feishu.* = 飞书，com.tencent.xinWeChat = 微信）。
BUNDLE_APP_MAP = {
    "com.feishu.lark.macx": "Feishu",
    "com.feishu.lark.xxx": "Feishu",
    "com.lark.pc": "Feishu",
    "com.tencent.xinWeChat": "WeChat",
    "com.tencent.WeWorkMac": "WeCom",
    "com.tencent.qq": "QQ",
}


def _bundle_to_app(bid):
    """把 bundle ID 解析成规范应用名（模糊匹配，避免版本号变化导致失效）。"""
    if not bid:
        return None
    b = bid.lower()
    if "feishu" in b or "lark" in b:
        return "Feishu"
    if "xinwechat" in b or "wechat" in b:
        return "WeChat"
    if "wework" in b:
        return "WeCom"
    if b == "qq" or b.endswith(".qq"):
        return "QQ"
    return BUNDLE_APP_MAP.get(bid)


def _resolve_app_from_block(block):
    """从 `lsappinfo front` 的输出稳定解析前台应用。

    飞书、微信都是 Electron 应用，显示名极易串台；这里始终优先用 bundle ID 判定，
    杜绝把飞书记成微信。整段只解析『当前前台这一个 app』，不做跨 app 正则。
    """
    if not block:
        return None
    disp = None
    mm = re.search(r'"LSDisplayName"\s*=\s*"([^"]+)"', block)
    if mm:
        disp = mm.group(1)
    bid = None
    bm = re.search(r'"CFBundleIdentifier"\s*=\s*"([^"]+)"', block)
    if bm:
        bid = bm.group(1)
    # bundle ID 最可靠，优先采用
    bname = _bundle_to_app(bid)
    if bname:
        return bname
    if disp and disp != "Electron":
        return disp
    if disp:
        return disp
    if bid:
        return bid.split(".")[-1].capitalize()
    return None


def get_active_app():
    # 主用 lsappinfo front：无需辅助功能授权、launchd 后台下可用，
    # 且能通过 bundle ID 稳定区分 Electron 应用（飞书 / 微信不会串台）
    try:
        out = subprocess.run(["lsappinfo", "front"], capture_output=True, text=True, timeout=5).stdout
        name = _resolve_app_from_block(out)
        if name:
            return name
    except Exception:
        pass
    # 兜底 osascript（需要辅助功能授权；返回通用名 Electron 时不采纳，避免误记）
    try:
        result = subprocess.run(
            ["osascript", "-e",
             'tell application "System Events" to get name of first application process whose frontmost is true'],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0:
            n = result.stdout.strip()
            if n and n != "Electron":
                return n
    except Exception:
        pass
    return None


def get_today_file():
    DATA_DIR.mkdir(exist_ok=True)
    return DATA_DIR / f"usage_{datetime.now().strftime('%Y-%m-%d')}.json"


def load_today_data():
    filepath = get_today_file()
    if filepath.exists():
        with open(filepath) as f:
            return json.load(f)
    now = datetime.now()
    return {
        "date": now.strftime("%Y-%m-%d"),
        "start_time": now.isoformat(),
        "apps": {},
        "timeline": [],
        "activities": [],
    }


def save_data(data):
    with open(get_today_file(), "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def strip_activities_from_file(date_str):
    """把指定日期文件里的 activities / content_views 清掉，仅保留应用时长统计。"""
    f = DATA_DIR / f"usage_{date_str}.json"
    if not f.exists():
        return
    try:
        d = json.loads(f.read_text(encoding="utf-8"))
        changed = False
        for k in ("activities", "content_views"):
            if k in d:
                d.pop(k)
                changed = True
        if changed:
            f.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def strip_activities_from_past():
    """启动时清理今天之前所有文件里的 activities / content_views（节省内存）。"""
    today = datetime.now().strftime("%Y-%m-%d")
    for f in DATA_DIR.glob("usage_*.json"):
        m = re.search(r"usage_(\d{4}-\d{2}-\d{2})\.json", f.name)
        if m and m.group(1) < today:
            strip_activities_from_file(m.group(1))


def get_idle_seconds():
    """读取系统空闲秒数（无键盘/鼠标输入时长），来自 IOHIDSystem 的 HIDIdleTime。"""
    try:
        out = subprocess.run(["ioreg", "-c", "IOHIDSystem"],
                             capture_output=True, text=True, timeout=5).stdout
        m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
        if m:
            return int(m.group(1)) / 1_000_000_000.0
    except Exception:
        pass
    return 0.0


def main():
    if PID_FILE.exists():
        old_pid = PID_FILE.read_text().strip()
        try:
            subprocess.run(["kill", "-0", old_pid], check=True, timeout=3)
            print(f"⚠️  追踪器已在运行 (PID: {old_pid})")
            return
        except Exception:
            PID_FILE.unlink(missing_ok=True)

    PID_FILE.write_text(str(os.getpid()))
    print("🖥️  应用使用追踪器已启动")
    print(f"   数据目录: {DATA_DIR}\n")

    data = load_today_data()
    # 启动时清理历史文件里的 activities/content_views（仅保留当天，节省内存）
    strip_activities_from_past()
    # 已记录的“正在做什么”去重集合（同一网页/内容只记一次）
    activity_keys = set((a.get("url") or a.get("title")) for a in data.get("activities", []))
    last_save = time.time()
    current_app = None
    app_start_time = time.time()
    app_switch_time = time.time()
    check_count = 0
    idle_state = False
    idle_start = 0.0
    had_activity_today = False
    IDLE_MIN = 300       # 空闲 >=5 分钟算“离开电脑”
    IDLE_MAX = 14400     # 空闲 >4 小时视为长离/睡眠，不追问

    try:
        while True:
            active_app = get_active_app()
            now = time.time()
            idle_sec = get_idle_seconds()
            if active_app and idle_sec < IDLE_MIN:
                had_activity_today = True

            # 空闲时段检测：两段使用之间离开电脑（排除夜间睡眠）。
            # 只记录、不弹窗；留待用户点“生成每日总结”时再填写，避免打断使用。
            if not idle_state and idle_sec >= IDLE_MIN and had_activity_today:
                idle_state = True
                idle_start = now
            elif idle_state and idle_sec < IDLE_MIN:
                idle_state = False
                dur = now - idle_start
                end_hour = datetime.now().hour
                if IDLE_MIN <= dur <= IDLE_MAX and 7 <= end_hour <= 23:
                    label = ""
                    labeled = False
                else:
                    # 超过上限或落在深夜，视为长离/睡眠，不向用户追问
                    label = "长时间离开" if dur > IDLE_MAX else "深夜未使用"
                    labeled = True
                data.setdefault("idle_periods", []).append({
                    "start": datetime.fromtimestamp(idle_start).isoformat(),
                    "end": datetime.now().isoformat(),
                    "duration": int(dur),
                    "label": label,
                    "labeled": labeled,
                })
                save_data(data)
                print(f"    💤 离开电脑 {int(dur)}s（待填写）")

            # 跨天：把昨天的 activities/content_views 从文件里清掉（仅保留当天）
            today_str = datetime.now().strftime("%Y-%m-%d")
            if data.get("date") != today_str:
                strip_activities_from_file(data.get("date"))
                data = load_today_data()
                activity_keys = set((a.get("url") or a.get("title")) for a in data.get("activities", []))
                current_app = None
                app_start_time = now
                idle_state = False
                had_activity_today = False

            if active_app and active_app != current_app:
                if current_app:
                    elapsed = now - app_start_time
                    data["apps"][current_app] = data["apps"].get(current_app, 0) + elapsed
                    # 记录时间轴：前一个应用的结束
                    data.setdefault("timeline", []).append({
                        "time": datetime.now().strftime("%H:%M:%S"),
                        "app": current_app,
                        "duration": round(elapsed),
                    })

                current_app = active_app
                app_start_time = now
                app_switch_time = now
                print(f"  📱 {datetime.now().strftime('%H:%M:%S')} → {current_app}")

            # 每 ~6 秒捕获“正在做什么”（浏览器 URL / 应用窗口内容）
            check_count += 1
            if check_count >= 2:
                check_count = 0
                act = capture_activity(current_app) if current_app else None
                if act:
                    # 去重：同一网页(同 URL)或同一内容(同标题)只记一次；
                    # 同一应用里不同的网页 / 不同内容则各自保留。
                    key = act.get("url") or act.get("title")
                    if key and key not in activity_keys:
                        entry = {
                            "time": datetime.now().strftime("%H:%M:%S"),
                            "app": current_app,
                            "type": act["type"],
                            "title": act["title"],
                            "url": act.get("url", ""),
                            "domain": act.get("domain", ""),
                        }
                        data.setdefault("activities", []).append(entry)
                        activity_keys.add(key)
                        kind = "🌐" if act["type"] == "web" else "📝"
                        label = act.get("domain") or act["title"][:30]
                        print(f"    {kind} {current_app}: {label}")

            # 每分钟落盘
            if now - last_save >= 60:
                if current_app:
                    elapsed = now - app_start_time
                    data["apps"][current_app] = data["apps"].get(current_app, 0) + elapsed
                    app_start_time = now
                save_data(data)
                last_save = now

            time.sleep(3)

    except KeyboardInterrupt:
        if current_app:
            elapsed = time.time() - app_start_time
            data["apps"][current_app] = data["apps"].get(current_app, 0) + elapsed
            data.setdefault("timeline", []).append({
                "time": datetime.now().strftime("%H:%M:%S"),
                "app": current_app,
                "duration": round(elapsed),
            })
        save_data(data)
        print("\n👋 追踪器已停止，数据已保存。")
    except Exception as e:
        # 记录崩溃原因，避免静默退出后无从排查（server.py 会丢弃 tracker 的 stderr）
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        try:
            log_path = Path(__file__).parent / "logs" / "tracker.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(log_path, "a") as f:
                f.write(f"[{ts}] TRACKER CRASHED: {e}\n")
                f.write(traceback.format_exc() + "\n")
        except Exception:
            pass
        print(f"\n💥 追踪器异常退出: {e}")
        raise
    finally:
        PID_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    import os
    main()
