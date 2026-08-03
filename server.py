#!/usr/bin/env python3
"""网页仪表盘：展示每日电脑使用数据 + GLM AI 日报总结."""

import glob
import json
import os

def _load_env_file():
    """读取项目目录下的 .env，不依赖 python-dotenv 库（更稳妥）。"""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip().strip('"').strip("'")
                    if k and os.getenv(k) is None:
                        os.environ[k] = v
        except Exception:
            pass


_load_env_file()
import re
import requests
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from flask import Flask, render_template, jsonify, request, send_file

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True  # 改 HTML 后无需重启即生效


@app.after_request
def add_no_cache(response):
    response.cache_control.no_cache = True
    response.cache_control.no_store = True
    response.cache_control.must_revalidate = True
    response.cache_control.max_age = 0
    return response
DATA_DIR = Path(__file__).parent / "data"
ICON_CACHE = DATA_DIR / "app_icons"
GLM_API_KEY = os.getenv("GLM_API_KEY", "")
GLM_API_URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"

WEB_APP_ICONS = {
    "哔哩哔哩": "https://www.tapafun.com/wp-content/uploads/2024/11/bilibili.png",
    "Bilibili": "https://www.tapafun.com/wp-content/uploads/2024/11/bilibili.png",
    "百度网盘": "https://pic.nximg.cn/file/20200623/29702690_172940768908_2.jpg",
    "BaiduNetdisk": "https://pic.nximg.cn/file/20200623/29702690_172940768908_2.jpg",
    "微信读书": "https://s1.aigei.com/src/img/png/a9/a97aaaeaf26b4c50ab56c99f282544c5.png?imageMogr2/auto-orient/thumbnail/!282x282r/gravity/Center/crop/282x282/quality/85/%7CimageView2/2/w/282&e=2051020800&token=P7S2Xpzfz11vAkASLTkfHN7Fw-oOZBecqeJaxypL:sNWwq4cJEUKO1N4UsNfYRyxzLEA",
    "WeRead": "https://s1.aigei.com/src/img/png/a9/a97aaaeaf26b4c50ab56c99f282544c5.png?imageMogr2/auto-orient/thumbnail/!282x282r/gravity/Center/crop/282x282/quality/85/%7CimageView2/2/w/282&e=2051020800&token=P7S2Xpzfz11vAkASLTkfHN7Fw-oOZBecqeJaxypL:sNWwq4cJEUKO1N4UsNfYRyxzLEA",
}

# 进程名 -> 真实 .app 包名（用于提取系统原生图标）。
# 追踪器记录的是进程名（如 BaiduNetdisk），而 /Applications 里是中文包名，需映射才能 mdfind 到图标。
ICON_NAME_MAP = {
    "BaiduNetdisk": "百度网盘",
    "Doubao": "豆包",
    "cc-switch": "CC Switch",
    "Code": "Visual Studio Code",
}

APP_NAME_ZH = {
    "Music": "音乐",
    "Finder": "访达",
    "System Settings": "系统设置",
    "System Preferences": "系统设置",
    "Terminal": "终端",
    "Notes": "备忘录",
    "Calendar": "日历",
    "Mail": "邮件",
    "Messages": "信息",
    "FaceTime": "FaceTime 通话",
    "Photos": "照片",
    "Preview": "预览",
    "Maps": "地图",
    "Contacts": "通讯录",
    "Reminders": "提醒事项",
    "Voice Memos": "语音备忘录",
    "Calculator": "计算器",
    "Dictionary": "词典",
    "Activity Monitor": "活动监视器",
    "Console": "控制台",
    "Keychain Access": "钥匙串访问",
    "Disk Utility": "磁盘工具",
    "TextEdit": "文本编辑",
    "Stickies": "便条",
    "GarageBand": "库乐队",
    "Pages": "文稿",
    "Numbers": "表格",
    "Keynote": "演示文稿",
    "WeChat": "微信",
    "DingTalk": "钉钉",
    "Lark": "飞书",
    "Feishu": "飞书",
    "Tencent Meeting": "腾讯会议",
    "Alipay": "支付宝",
    "NeteaseMusic": "网易云音乐",
    "NetEase Music": "网易云音乐",
    "Safari": "Safari 浏览器",
    "Google Chrome": "Chrome 浏览器",
    "Chrome": "Chrome 浏览器",
    "Microsoft Edge": "Edge 浏览器",
    "Firefox": "Firefox 浏览器",
    "Arc": "Arc 浏览器",
    "Passwords": "密码",
    "HZVPN": "HZ 加速器",
    # 国内应用（进程名为英文，显示为中文）
    "BaiduNetdisk": "百度网盘",
    "Doubao": "豆包",
    "Douyin": "抖音",
    "WeCom": "企业微信",
    "QQ": "QQ",
    "Taobao": "淘宝",
    "JD": "京东",
    "Weibo": "微博",
    "NetEase Cloud Music": "网易云音乐",
    # 开发工具
    "Code": "VS Code",
    "Xcode": "Xcode",
    "iTerm": "iTerm",
    "iTerm2": "iTerm",
    "Terminal": "终端",
    "Telegram": "Telegram",
    "Spotify": "Spotify",
}

# Electron 类应用：进程名是通用的 "Electron"，统一归并到真实应用名
APP_ALIASES = {
    "Electron": "WorkBuddy",
}

def zh(name):
    return APP_NAME_ZH.get(name, name)

def alias_name(name):
    return APP_ALIASES.get(name, name)

def merge_apps_with_alias(apps_dict):
    """把别名合并进主名，避免 'Electron' 与 'WorkBuddy' 分列两条."""
    merged = {}
    for name, secs in apps_dict.items():
        key = alias_name(name)
        merged[key] = merged.get(key, 0) + secs
    return merged


def _recent_activities(raw, limit=60):
    """把原始 activities 转为前端可用结构（中文应用名 + 图标名），取最近 limit 条."""
    out = []
    for a in (raw or [])[-limit:]:
        out.append({
            "time": a.get("time", ""),
            "app": zh(a.get("app", "")),
            "icon_name": a.get("app", ""),
            "type": a.get("type", ""),
            "title": a.get("title", ""),
            "url": a.get("url", ""),
            "domain": a.get("domain", ""),
        })
    return out



def get_today_file():
    today = datetime.now().strftime("%Y-%m-%d")
    return DATA_DIR / f"usage_{today}.json"


def load_today_data():
    filepath = get_today_file()
    if filepath.exists():
        with open(filepath) as f:
            return json.load(f)
    return None


def format_duration(seconds):
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    parts = []
    if hours > 0:
        parts.append(f"{hours}小时")
    if minutes > 0:
        parts.append(f"{minutes}分钟")
    if not parts or secs > 0:
        parts.append(f"{secs}秒")
    return "".join(parts)


# ── 应用图标提取 ──────────────────────────────────

def find_app_icon(app_path, app_name):
    """从 .app 包里找到最佳图标文件路径."""
    resources = os.path.join(app_path, "Contents", "Resources")
    if not os.path.isdir(resources):
        return None

    # 1. 读 Info.plist 里的 CFBundleIconFile
    plist_path = os.path.join(app_path, "Contents", "Info.plist")
    plist_icon = None
    if os.path.exists(plist_path):
        try:
            icon_name = subprocess.run(
                ["plutil", "-extract", "CFBundleIconFile", "raw", plist_path],
                capture_output=True, text=True, timeout=5,
            ).stdout.strip()
            if icon_name:
                if not icon_name.endswith(".icns"):
                    icon_name += ".icns"
                candidate = os.path.join(resources, icon_name)
                if os.path.isfile(candidate) and icon_name.lower() != "electron.icns":
                    plist_icon = candidate
        except Exception:
            pass

    # 2. 扫描全部 .icns，按相关性排序
    all_icns = glob.glob(os.path.join(resources, "**", "*.icns"), recursive=True)
    if not all_icns:
        return plist_icon

    app_lower = app_name.lower()

    def score(path):
        base = os.path.basename(path).lower().replace(".icns", "")
        if app_lower in base:
            return 4
        if base == "icon" + app_lower.replace(" ", ""):
            return 4
        if "app" in base and "electron" not in base:
            return 2
        if "icon" in base and "electron" not in base:
            return 1
        return 0

    # 把 plist_icon 也纳入评分
    best = plist_icon
    best_score = score(best) if best else -1

    for icns in all_icns:
        s = score(icns)
        if s > best_score:
            best = icns
            best_score = s

    return best


@app.route("/api/icon/<path:app_name>")
def api_icon(app_name):
    app_name = urllib.parse.unquote(app_name)
    safe_name = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff_-]", "_", app_name)
    cache_path = ICON_CACHE / f"{safe_name}.png"

    if cache_path.exists():
        return send_file(str(cache_path), mimetype="image/png")

    # 进程名 -> 真实 .app 包名（如 BaiduNetdisk -> 百度网盘）
    bundle_name = ICON_NAME_MAP.get(app_name, app_name)

    # 按名称查找应用 bundle
    try:
        result = subprocess.run(
            ["mdfind", f'kMDItemFSName == "{bundle_name}.app"'],
            capture_output=True, text=True, timeout=10,
        )
        paths = [p.strip() for p in result.stdout.split("\n") if p.strip()]
        app_path = None
        for p in paths:
            if "/Applications/" in p:
                app_path = p
                break
        if not app_path and paths:
            app_path = paths[0]
        if not app_path:
            # Try web app icon map
            if app_name in WEB_APP_ICONS:
                return _download_web_icon(app_name, cache_path)
            return ("", 204)

        icon_path = find_app_icon(app_path, bundle_name)
        if not icon_path:
            if app_name in WEB_APP_ICONS:
                return _download_web_icon(app_name, cache_path)
            return ("", 204)

        ICON_CACHE.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            ["sips", "-s", "format", "png", icon_path, "--out", str(cache_path)],
            capture_output=True, timeout=15,
        )

        if cache_path.exists():
            return send_file(str(cache_path), mimetype="image/png")
    except Exception:
        pass

    return ("", 500)


def _download_web_icon(app_name, cache_path):
    """Download and cache icon from WEB_APP_ICONS mapping."""
    url = WEB_APP_ICONS.get(app_name)
    if not url:
        return ("", 204)
    try:
        ICON_CACHE.mkdir(parents=True, exist_ok=True)
        resp = requests.get(url, timeout=15)
        if resp.status_code == 200:
            with open(cache_path, "wb") as f:
                f.write(resp.content)
            return send_file(str(cache_path), mimetype="image/png")
    except Exception:
        pass
    return ("", 204)


# ── 路由 ──────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/today")
def api_today():
    filepath = get_today_file()
    if not filepath.exists():
        return jsonify({"error": "今日暂无使用数据，请先启动追踪器"})
    # 数据新鲜度：超过 90 秒未更新，视为追踪器已停止
    stale = (time.time() - filepath.stat().st_mtime) > 90

    data = load_today_data()
    if not data:
        return jsonify({"error": "今日暂无使用数据，请先启动追踪器"})

    apps_merged = merge_apps_with_alias(data["apps"])
    apps_sorted = sorted(apps_merged.items(), key=lambda x: x[1], reverse=True)
    total_seconds = sum(apps_merged.values())
    start_time = datetime.fromisoformat(data["start_time"])
    now = datetime.now()

    activities = _recent_activities(data.get("activities", []), 60)

    return jsonify({
        "date": data["date"],
        "stale": stale,
        "start_time": start_time.strftime("%Y-%m-%d %H:%M:%S"),
        "current_time": now.strftime("%Y-%m-%d %H:%M:%S"),
        "total_duration": format_duration(total_seconds),
        "total_seconds": round(total_seconds),
        "activities": activities,
        "timeline": [{"time": e["time"], "app": alias_name(e["app"]), "duration": e["duration"]} for e in data.get("timeline", [])],
        "apps": [
            {
                "name": zh(app_name),
                "icon_name": app_name,
                "duration": format_duration(seconds),
                "seconds": round(seconds),
                "percentage": round(seconds / total_seconds * 100, 1) if total_seconds > 0 else 0,
            }
            for app_name, seconds in apps_sorted
        ],
    })


def _read_data_file(date_str):
    """读取指定日期的使用数据，不存在则返回 None."""
    filepath = DATA_DIR / f"usage_{date_str}.json"
    if filepath.exists():
        with open(filepath) as f:
            return json.load(f)
    return None


def save_day_data(date_str, data):
    """写回指定日期的使用数据."""
    filepath = DATA_DIR / f"usage_{date_str}.json"
    with open(filepath, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


@app.route("/api/weekly")
def api_weekly():
    today = datetime.now()
    days = []
    daily_breakdown = []
    all_apps = {}

    for i in range(7):
        d = datetime(today.year, today.month, today.day) - __import__("datetime").timedelta(days=i)
        date_str = d.strftime("%Y-%m-%d")
        data = _read_data_file(date_str)
        if data and data.get("apps"):
            days.append(date_str)
            day_total = sum(data["apps"].values())
            daily_breakdown.append({
                "date": date_str,
                "total_seconds": round(day_total),
                "total_duration": format_duration(day_total),
                "app_count": len(data["apps"]),
            })
            for app, secs in data["apps"].items():
                key = alias_name(app)
                all_apps[key] = all_apps.get(key, 0) + secs

    # 过滤掉周累计使用时间小于 1 分钟的应用
    all_apps = {k: v for k, v in all_apps.items() if v >= 60}

    if not days:
        return jsonify({"error": "过去 7 天暂无使用数据"})

    apps_sorted = sorted(all_apps.items(), key=lambda x: x[1], reverse=True)
    total_seconds = sum(all_apps.values())

    return jsonify({
        "days": days,
        "daily_breakdown": daily_breakdown,
        "total_seconds": round(total_seconds),
        "total_duration": format_duration(total_seconds),
        "app_count": len(apps_sorted),
        "apps": [
            {
                "name": zh(app_name),
                "icon_name": app_name,
                "duration": format_duration(seconds),
                "seconds": round(seconds),
                "percentage": round(seconds / total_seconds * 100, 1) if total_seconds > 0 else 0,
            }
            for app_name, seconds in apps_sorted
        ],
    })


@app.route("/api/day/<date>")
def api_day(date):
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        return jsonify({"error": "日期格式错误"}), 400
    data = _read_data_file(date)
    if not data or not data.get("apps"):
        return jsonify({"error": f"{date} 暂无使用数据"})

    apps_merged = merge_apps_with_alias(data["apps"])
    apps_sorted = sorted(apps_merged.items(), key=lambda x: x[1], reverse=True)
    total_seconds = sum(apps_merged.values())
    start_time = datetime.fromisoformat(data["start_time"]) if data.get("start_time") else None
    activities = _recent_activities(data.get("activities", []), 200)

    return jsonify({
        "date": date,
        "start_time": start_time.strftime("%Y-%m-%d %H:%M:%S") if start_time else "",
        "total_seconds": round(total_seconds),
        "total_duration": format_duration(total_seconds),
        "app_count": len(apps_sorted),
        "apps": [
            {
                "name": zh(app_name),
                "icon_name": app_name,
                "duration": format_duration(seconds),
                "seconds": round(seconds),
                "percentage": round(seconds / total_seconds * 100, 1) if total_seconds > 0 else 0,
            }
            for app_name, seconds in apps_sorted
        ],
        "activities": activities,
    })


@app.route("/api/app/<path:name>")
def api_app_activities(name):
    """返回某应用在某天的详细使用记录(activities)，分页 25/页，最多 100 条。"""
    name = urllib.parse.unquote(name)
    date = request.args.get("date", datetime.now().strftime("%Y-%m-%d"))
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date):
        return jsonify({"error": "日期格式错误"}), 400
    data = _read_data_file(date)
    if not data or not data.get("apps"):
        return jsonify({"error": f"{date} 暂无使用数据"})

    # 匹配该应用（兼容别名 Electron→WorkBuddy、中文名）
    candidates = {name, alias_name(name), zh(name)}
    matched = [
        a for a in data.get("activities", [])
        if a.get("app") in candidates
        or alias_name(a.get("app", "")) in candidates
        or zh(a.get("app", "")) in candidates
    ]
    # 去重 + 取最近 100 条
    seen = set()
    deduped = []
    for a in reversed(matched):
        k = a.get("url") or a.get("title")
        if k in seen:
            continue
        seen.add(k)
        deduped.append(a)
    deduped = deduped[:100]

    per_page = 25
    total = len(deduped)
    total_pages = max(1, (total + per_page - 1) // per_page)
    try:
        page = max(1, min(int(request.args.get("page", 1)), total_pages))
    except (TypeError, ValueError):
        page = 1
    start = (page - 1) * per_page
    items = [
        {
            "time": a.get("time", ""),
            "app": zh(a.get("app", "")),
            "icon_name": a.get("app", ""),
            "type": a.get("type", ""),
            "title": a.get("title", ""),
            "url": a.get("url", ""),
            "domain": a.get("domain", ""),
        }
        for a in deduped[start:start + per_page]
    ]
    return jsonify({
        "date": date,
        "app": zh(name),
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "items": items,
    })


@app.route("/api/weekly/summary", methods=["POST"])
def api_weekly_summary():
    today = datetime.now()
    all_activities = []
    all_idle_periods = []
    all_apps = {}
    has_data = False

    for i in range(7):
        d = datetime(today.year, today.month, today.day) - __import__("datetime").timedelta(days=i)
        date_str = d.strftime("%Y-%m-%d")
        data = _read_data_file(date_str)
        if data and data.get("apps"):
            has_data = True
            for app, secs in data["apps"].items():
                key = alias_name(app)
                all_apps[key] = all_apps.get(key, 0) + secs
            for act in data.get("activities", []):
                all_activities.append(act)
            for p in data.get("idle_periods", []):
                all_idle_periods.append(p)

    if not has_data:
        return jsonify({"error": "过去 7 天暂无使用数据，无法生成总结"})

    apps_sorted = sorted(all_apps.items(), key=lambda x: x[1], reverse=True)
    total_seconds = sum(all_apps.values())

    report_lines = [
        f"- 统计周期: 过去 7 天",
        f"- 总使用时长: {format_duration(total_seconds)}",
        f"- 使用过的应用数: {len(apps_sorted)}",
        "- 应用使用排行 (周合计):",
    ]
    for i, (app_name, seconds) in enumerate(apps_sorted, 1):
        pct = round(seconds / total_seconds * 100, 1) if total_seconds > 0 else 0
        report_lines.append(f"  {i}. {zh(alias_name(app_name))}: {format_duration(seconds)} ({pct}%)")
    if all_activities:
        seen = set()
        alines = []
        for a in all_activities[-60:]:
            k = a.get("url") or a.get("title")
            if k in seen:
                continue
            seen.add(k)
            tgt = a.get("domain") or a.get("title", "")
            alines.append(f"  · {a.get('date','')} {zh(alias_name(a.get('app', '')))}: {tgt}")
        if alines:
            report_lines.append("- 📝 本周活动内容（节选）:")
            report_lines.extend(alines)
    shown_idle = [p for p in all_idle_periods if p.get("label")]
    if shown_idle:
        ilines = []
        for p in shown_idle[-25:]:
            start_t = p.get("start", "")[11:16]
            end_t = p.get("end", "")[11:16]
            ilines.append(f"  · {start_t}-{end_t} ({format_duration(p.get('duration', 0))}): {p.get('label', '')}")
        if ilines:
            report_lines.append("- 💤 离开电脑的时段（可能在休息/做实体工作）:")
            report_lines.extend(ilines)
    report_text = "\n".join(report_lines)

    try:
        resp = requests.post(
            GLM_API_URL,
            headers={
                "Authorization": f"Bearer {GLM_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": "glm-5.2",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "你是一个温柔、有洞察力的个人效率助手。用户会给你一份过去一周的电脑使用周报，"
                            "包含各应用使用时长、具体的网页/窗口活动内容，以及“离开电脑的时段”（用户可能在休息、运动、吃饭、开会或做实体工作）。"
                            "请你用简洁但温暖的语气总结这一周："
                            "1) 概括这周的主要活动节奏（工作、娱乐、学习等）；"
                            "2) 结合具体的网页/窗口内容，指出用户关注的兴趣方向或重点；"
                            "3) 关注“离开电脑的时段”：结合用户自己的标注给予人性化解读，肯定合理的休息节奏，不要误判为低效；"
                            "4) 对比每天的使用模式，指出有意思的趋势或变化；"
                            "5) 如果发现可以改进的地方，用鼓励的方式轻轻提醒。"
                            "请用中文回复，控制在 280 字以内。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"以下是我过去一周的电脑使用周报，请帮我总结：\n\n{report_text}",
                    },
                ],
                "temperature": 0.7,
                "max_tokens": 600,
            },
            timeout=30,
        )

        if resp.status_code == 200:
            summary = resp.json()["choices"][0]["message"]["content"]
            return jsonify({"summary": summary, "report": report_text})
        else:
            return jsonify({"error": f"GLM API 返回错误 ({resp.status_code}): {resp.text[:200]}"})

    except requests.exceptions.Timeout:
        return jsonify({"error": "GLM API 请求超时，请稍后再试"})
    except Exception as e:
        return jsonify({"error": f"请求失败: {str(e)}"})


@app.route("/api/summary", methods=["POST"])
def api_summary():
    data = load_today_data()
    if not data:
        return jsonify({"error": "今日暂无使用数据，无法生成总结"})

    apps_sorted = sorted(data["apps"].items(), key=lambda x: x[1], reverse=True)
    total_seconds = sum(data["apps"].values())

    report_lines = [
        f"- 日期: {data['date']}",
        f"- 开始时间: {datetime.fromisoformat(data['start_time']).strftime('%H:%M:%S')}",
        f"- 总使用时长: {format_duration(total_seconds)}",
        "- 应用使用排行:",
    ]
    for i, (app_name, seconds) in enumerate(apps_sorted, 1):
        pct = round(seconds / total_seconds * 100, 1) if total_seconds > 0 else 0
        report_lines.append(f"  {i}. {zh(alias_name(app_name))}: {format_duration(seconds)} ({pct}%)")

    activities = data.get("activities", [])
    if activities:
        seen = set()
        alines = []
        for a in activities[-40:]:
            k = a.get("url") or a.get("title")
            if k in seen:
                continue
            seen.add(k)
            tgt = a.get("domain") or a.get("title", "")
            alines.append(f"  · {zh(alias_name(a.get('app', '')))}: {tgt}")
        if alines:
            report_lines.append("- 📝 今日活动内容（最近）:")
            report_lines.extend(alines)
    idle_periods = [p for p in data.get("idle_periods", []) if p.get("label")]
    if idle_periods:
        report_lines.append("- 💤 离开电脑的时段（你可能在休息或做实体工作）:")
        for p in idle_periods[-15:]:
            start_t = p.get("start", "")[11:16]
            end_t = p.get("end", "")[11:16]
            report_lines.append(f"  · {start_t}-{end_t} ({format_duration(p.get('duration', 0))}): {p.get('label', '')}")
    report_text = "\n".join(report_lines)

    try:
        resp = requests.post(
            GLM_API_URL,
            headers={
                "Authorization": f"Bearer {GLM_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": "glm-5.2",
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "你是一个温柔、有洞察力的个人效率助手。用户会给你一份每日电脑使用报告，"
                            "包含当天各应用的使用时长排行，以及“正在做什么”里记录的具体活动内容"
                            "（浏览的网页、使用的软件窗口等），还有“离开电脑的时段”（你可能在休息、运动、吃饭、开会或做实体工作）。"
                            "请你用简洁但温暖的语气总结这一天："
                            "1) 概括今天的主要活动类型（工作、娱乐、学习等）；"
                            "2) 结合“正在做什么”里的具体网页/窗口内容，指出用户关注的兴趣方向或重点；"
                            "3) 关注“离开电脑的时段”：这些时段用户没有操作电脑，可能在休息或做实体工作，请结合用户自己的标注给予人性化解读，适当肯定休息节奏，不要误判为低效；"
                            "4) 指出值得注意的使用模式或亮点；"
                            "5) 如果发现可以改进的地方，用鼓励的方式轻轻提醒。"
                            "请用中文回复，控制在220字以内。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": f"以下是我今天的电脑使用报告，请帮我总结一下：\n\n{report_text}",
                    },
                ],
                "temperature": 0.7,
                "max_tokens": 500,
            },
            timeout=30,
        )

        if resp.status_code == 200:
            summary = resp.json()["choices"][0]["message"]["content"]
            return jsonify({"summary": summary, "report": report_text})
        else:
            return jsonify({"error": f"GLM API 返回错误 ({resp.status_code}): {resp.text[:200]}"})

    except requests.exceptions.Timeout:
        return jsonify({"error": "GLM API 请求超时，请稍后再试"})
    except Exception as e:
        return jsonify({"error": f"请求失败: {str(e)}"})


# ── 离开电脑时段：填写与读取（供日报弹窗使用）──────────

@app.route("/api/idle-periods")
def api_idle_periods():
    date = request.args.get("date") or datetime.now().strftime("%Y-%m-%d")
    data = _read_data_file(date)
    periods = data.get("idle_periods", []) if data else []
    unlabeled = [p for p in periods if not p.get("labeled")]
    return jsonify({"date": date, "periods": periods, "unlabeled_count": len(unlabeled)})


@app.route("/api/idle-periods", methods=["POST"])
def api_save_idle_periods():
    body = request.get_json(force=True, silent=True) or {}
    date = body.get("date") or datetime.now().strftime("%Y-%m-%d")
    updates = body.get("periods", [])
    data = _read_data_file(date)
    if not data:
        return jsonify({"error": "未找到该日期数据"}), 404
    periods = data.setdefault("idle_periods", [])
    upd_map = {p["start"]: p for p in updates if p.get("start")}
    for p in periods:
        key = p.get("start")
        if key in upd_map:
            lbl = (upd_map[key].get("label") or "").strip()
            p["label"] = lbl[:50]
            p["labeled"] = True
    save_day_data(date, data)
    return jsonify({"ok": True, "labeled": sum(1 for p in periods if p.get("labeled"))})


# ── 启动 ──────────────────────────────────────────

def start_tracker():
    tracker_path = Path(__file__).parent / "tracker.py"
    tracker_pid_file = Path(__file__).parent / ".tracker.pid"
    tracker_pid_file.unlink(missing_ok=True)

    proc = subprocess.Popen(
        [sys.executable, str(tracker_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"🔍 追踪器已启动 (PID: {proc.pid})")
    return proc


def cleanup_tracker(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        proc.wait(timeout=5)


if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    ICON_CACHE.mkdir(parents=True, exist_ok=True)
    tracker_proc = start_tracker()
    time.sleep(3)
    try:
        print("🌐 仪表盘: http://127.0.0.1:5050")
        app.run(host="127.0.0.1", port=5050, debug=False)
    finally:
        cleanup_tracker(tracker_proc)
# TEST
