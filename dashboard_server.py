# -*- coding: utf-8 -*-
"""
Kindle Paperwhite 2 电子日历看板 —— 电脑端（Windows）· 横屏美化版
================================================================
生成适配 Kindle PW2 的横屏日历看板，并本机提供 HTTP 下载。

显示内容：公历日期 / 星期 / 农历 / 节气 / 节日倒计时 / 当月日历 /
         实时天气（含图标）+ 三天预报 / 备忘清单

横屏说明：
  - 画布按 1024x758 横版设计，Kindle 横向摆放使用
  - 输出给 Kindle 的图会自动旋转成 758x1024（e-ink 屏幕物理方向）
  - 若真机上画面方向不对，把下面 DISPLAY_ROTATION 改成 270 或 180

用法：
    1. pip install pillow requests cnlunar
    2. 修改【配置区】后运行：python dashboard_server.py
    3. 预览：python dashboard_server.py --once
"""

import calendar as pycal
import datetime
import http.server
import math
import os
import socket
import sys
import threading
import time

import cnlunar
import requests
from PIL import Image, ImageDraw, ImageFont

# ============================== 配置区 ==============================

# 支持用环境变量覆盖（GitHub Actions 云端渲染时在 workflow 里配置，无需改代码）
def beijing_now():
    """统一取北京时间（UTC+8）。云端 Actions 服务器时区是 UTC，
    直接用本地时间会导致"更新于"差 8 小时、凌晨 0-8 点日期/农历错一天。"""
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))

CITY_NAME = os.environ.get("CITY_NAME", "北京")
LATITUDE = float(os.environ.get("LATITUDE", "39.9042"))
LONGITUDE = float(os.environ.get("LONGITUDE", "116.4074"))

PORT = 8899                 # HTTP 端口
REFRESH_MINUTES = 30        # 渲染间隔（分钟）
DISPLAY_ROTATION = 90       # 输出旋转角度：90 / 270 / 180（真机方向不对时改这里）

TODO_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "todo.txt")
TODO_TITLE = "备忘"
TODO_MAX_LINES = 4

# 每日一句：按日期自动轮换（一天一句，跨天自动换新，无需手动更新）
QUOTES = [
    "慢慢来，谁还没有个笨拙的开始",
    "今天也是值得期待的一天",
    "生活明朗，万物可爱",
    "人间值得，你更值得",
    "所有美好都会如约而至",
    "成为自己的光，不必借谁的光",
    "星星不问赶路人，时光不负有心人",
    "愿你眼里有光，心中有爱",
    "温暖地活着，遇见美好",
    "平凡的日子也在闪闪发光",
    "想要的，岁月都会给你",
    "开心最重要啦",
    "生活总会在不经意间给你惊喜",
    "保持热爱，奔赴山海",
    "此时此刻的小确幸，正在发生",
    "风和日丽，你也一样",
    "所有的美好都在路上",
    "一切都会过去，一切都会好起来",
    "愿你被这个世界温柔以待",
    "今天也是好好生活的一天",
    "人生很长，不必慌张",
    "太阳总会发光，你也一样",
    "保持好奇，保持善良",
    "每一天都是崭新的开始",
    "好心情，从看到这句话开始",
    "善待自己，是好运的开头",
    "世界很大，要好好生活",
    "愿你的日子都闪闪发光",
    "小小的进步，也值得庆祝",
    "慢慢来，比较快",
    "先把心情变好，再解决问题",
    "今天的你，已经做得很好了",
    "别急，花开需要时间",
    "愿你所有的努力都不被辜负",
    "生活有点甜，别忘了尝",
    "把日子过成自己喜欢的样子",
    "每天进步一点点，就很了不起",
    "疲惫的时候，允许自己休息",
    "笑一笑，运气不会太差",
    "认真生活的人，运气都不差",
]

def quote_of_day(day):
    """按一年中的第几天轮换，365 天内不重复"""
    return QUOTES[(day.timetuple().tm_yday - 1) % len(QUOTES)]

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "preview")

# ============================ 画布与配色 ============================
W, H = 1024, 758            # 横版设计画布
MARGIN = 44

WHITE = 255
BLACK = 0                   # 主要文字
DARK = 60                   # 次要文字
GRAY = 130                  # 弱化文字
SOFT = 205                  # 图标填充 / 面板底色
LIGHT_GRAY = 218            # 分隔线
PANEL = 242                 # 右栏浅灰面板底色

# ============================== 字体 ==============================
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/System/Library/Fonts/PingFang.ttc",
]
FONT_BOLD_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


def _load(candidates, size):
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


F_DATE_B = _load(FONT_BOLD_CANDIDATES, 78)
F_WEEK = _load(FONT_CANDIDATES, 34)
F_SUB = _load(FONT_CANDIDATES, 27)
F_BODY = _load(FONT_CANDIDATES, 26)
F_SMALL = _load(FONT_CANDIDATES, 23)
F_TINY = _load(FONT_CANDIDATES, 20)
F_FEST = _load(FONT_CANDIDATES, 16)
F_TEMP = _load(FONT_BOLD_CANDIDATES, 92)
F_SECTION = _load(FONT_BOLD_CANDIDATES, 27)
F_CITY = _load(FONT_BOLD_CANDIDATES, 30)

# ============================ 天气数据 =============================
WMO_MAP = {
    0: "晴", 1: "大致晴", 2: "多云", 3: "阴",
    45: "雾", 48: "雾凇",
    51: "毛毛雨", 53: "毛毛雨", 55: "毛毛雨",
    56: "冻毛毛雨", 57: "冻毛毛雨",
    61: "小雨", 63: "中雨", 65: "大雨",
    66: "冻雨", 67: "冻雨",
    71: "小雪", 73: "中雪", 75: "大雪", 77: "雪粒",
    80: "阵雨", 81: "阵雨", 82: "强阵雨",
    85: "阵雪", 86: "阵雪",
    95: "雷阵雨", 96: "雷阵雨伴冰雹", 99: "雷阵雨伴冰雹",
}
WTTR_MAP = {
    113: "晴", 114: "多云转晴", 116: "多云", 119: "阴", 122: "阴",
    146: "阴", 149: "多云", 244: "多云",
    143: "雾", 248: "雾", 260: "浓雾",
    176: "阵雨", 263: "毛毛雨", 266: "毛毛雨", 281: "冻毛毛雨", 284: "冻毛毛雨",
    293: "小雨", 296: "小到中雨", 299: "中雨", 302: "中到大雨", 305: "大雨",
    308: "暴雨", 353: "阵雨", 356: "强阵雨", 359: "暴雨",
    200: "雷阵雨", 386: "雷阵雨", 389: "强雷阵雨",
    227: "小雪", 230: "暴雪", 320: "大雪",
    323: "小雪", 325: "阵雪", 326: "小雪", 327: "大雪", 329: "中雪", 332: "中雪", 335: "大雪", 338: "暴雪",
    350: "冻雨", 362: "冻雨", 365: "冻雨", 368: "阵雪", 371: "阵雪",
    179: "小雪", 182: "雨夹雪", 185: "冻毛毛雨",
    311: "冻雨", 314: "冻雨", 317: "雨夹雪",
    374: "冻毛毛雨", 377: "冻毛毛雨", 384: "雷阵雨", 392: "雷伴雪", 395: "雷伴大雪",
}


def wmo_text(code):
    return WMO_MAP.get(int(code), "未知")


def fetch_weather():
    try:
        return _fetch_open_meteo()
    except Exception as e:
        print("Open-Meteo 失败，尝试 wttr.in:", e)
        return _fetch_wttr()


def _fetch_open_meteo():
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={LATITUDE}&longitude={LONGITUDE}"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&forecast_days=4&timezone=auto"
    )
    try:
        data = requests.get(url, timeout=20).json()
    except requests.exceptions.SSLError:
        data = requests.get(url, timeout=20, verify=False).json()
    cur = data["current"]
    daily = data["daily"]
    days = []
    for i in range(1, 4):
        days.append({
            "date": datetime.date.fromisoformat(daily["time"][i]),
            "desc": wmo_text(daily["weather_code"][i]),
            "tmax": round(daily["temperature_2m_max"][i]),
            "tmin": round(daily["temperature_2m_min"][i]),
            "pop": daily["precipitation_probability_max"][i] or 0,
            "icon": wmo_icon_class(daily["weather_code"][i]),
        })
    return {
        "temp": round(cur["temperature_2m"]),
        "feels": round(cur["apparent_temperature"]),
        "humidity": cur["relative_humidity_2m"],
        "wind": round(cur["wind_speed_10m"]),
        "desc": wmo_text(cur["weather_code"]),
        "icon": wmo_icon_class(cur["weather_code"]),
        "days": days,
    }


def _fetch_wttr():
    url = f"https://wttr.in/{CITY_NAME}?format=j1"
    try:
        data = requests.get(url, timeout=20).json()
    except requests.exceptions.SSLError:
        data = requests.get(url, timeout=20, verify=False).json()
    cur = data["current_condition"][0]
    today = beijing_now().date()
    fallback_desc = "多云"
    days = []
    for wd in data["weather"]:
        d = datetime.date.fromisoformat(wd["date"])
        if d <= today:
            continue
        pop = max(int(h.get("chanceofrain", 0)) for h in wd["hourly"])
        code = int(wd["hourly"][len(wd["hourly"]) // 2]["weatherCode"])
        days.append({
            "date": d,
            "desc": WTTR_MAP.get(code, fallback_desc),
            "tmax": int(wd["maxtempC"]),
            "tmin": int(wd["mintempC"]),
            "pop": pop,
            "icon": wttr_icon_class(code),
        })
        if len(days) >= 3:
            break
    return {
        "temp": int(cur["temp_C"]),
        "feels": int(cur["FeelsLikeC"]),
        "humidity": int(cur["humidity"]),
        "wind": int(cur["windspeedKmph"]),
        "desc": WTTR_MAP.get(int(cur["weatherCode"]), fallback_desc),
        "icon": wttr_icon_class(int(cur["weatherCode"])),
        "days": days,
    }


def wmo_icon_class(code):
    code = int(code)
    if code in (0, 1):
        return "sun"
    if code == 2:
        return "partly"
    if code == 3:
        return "overcast"
    if code in (45, 48):
        return "fog"
    if code in (51, 53, 55, 56, 57):
        return "drizzle"
    if code in (61, 63, 66):
        return "rain"
    if code in (65, 67, 80, 81, 82):
        return "heavyrain"
    if code in (71, 73, 75, 77, 85, 86):
        return "snow"
    if code in (95, 96, 99):
        return "thunder"
    return "overcast"


def wttr_icon_class(code):
    if code == 113:
        return "sun"
    if code in (114, 116):
        return "partly"
    if code in (119, 122, 146):
        return "overcast"
    if code in (149, 244):
        return "partly"
    if code in (143, 248, 260):
        return "fog"
    if code in (176, 263, 266, 293, 296, 374, 377):
        return "drizzle"
    if code in (185, 281, 284, 299, 302, 305, 311, 314, 317, 353, 356, 362, 365):
        return "rain"
    if code in (308, 359):
        return "heavyrain"
    if code in (179, 227, 230, 320, 323, 325, 326, 327, 329, 332, 335, 338, 368, 371, 392, 395):
        return "snow"
    if code in (200, 386, 389):
        return "thunder"
    return "overcast"


# ============================ 农历/节日 ============================
LUNAR_FESTIVALS = {(1, 1): "春节", (1, 15): "元宵节", (5, 5): "端午节",
                   (7, 7): "七夕", (8, 15): "中秋节", (9, 9): "重阳节"}
SOLAR_FESTIVALS = {(1, 1): "元旦", (5, 1): "劳动节", (10, 1): "国庆节"}


def lunar_of(d):
    return cnlunar.Lunar(datetime.datetime(d.year, d.month, d.day), godType="8char")


def festival_of(d):
    lu = lunar_of(d)
    if (lu.lunarMonth, lu.lunarDay) in LUNAR_FESTIVALS:
        return LUNAR_FESTIVALS[(lu.lunarMonth, lu.lunarDay)]
    if lu.todaySolarTerms == "清明":
        return "清明节"
    nxt = d + datetime.timedelta(days=1)
    lu_n = lunar_of(nxt)
    if lu_n.lunarMonth == 1 and lu_n.lunarDay == 1:
        return "除夕"
    return SOLAR_FESTIVALS.get((d.month, d.day))


def next_festival(today):
    for i in range(1, 91):
        d = today + datetime.timedelta(days=i)
        name = festival_of(d)
        if name:
            return name, i
    return None, None


# 发工资日（每月几号发工资；设为 0 关闭该提醒，也可用环境变量 PAYDAY 覆盖）
PAYDAY = int(os.environ.get("PAYDAY", "10"))


def weekend_days(d):
    """距下一个周六的天数；周六/周日当天返回 0"""
    return 0 if d.weekday() >= 5 else 5 - d.weekday()


def payday_days(d):
    """距最近一个发工资日的天数；当天返回 0；未配置发工资日返回 None"""
    if PAYDAY <= 0:
        return None
    if d.day == PAYDAY:
        return 0
    if d.day < PAYDAY:
        return PAYDAY - d.day
    ny, nm = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    last = pycal.monthrange(ny, nm)[1]
    nxt = datetime.date(ny, nm, min(PAYDAY, last))
    return (nxt - d).days


def countdown_chip(d):
    """倒计时提醒的优先级：发工资当天 > 中国节日(≤30天) > 发工资(≤10天) > 周末"""
    p = payday_days(d)
    if p == 0:
        return "今天发工资！"
    name, days = next_festival(d)
    if days is not None and days <= 30:
        return f"距 {name} 还有 {days} 天"
    if p is not None and p <= 10:
        return f"距发工资还有 {p} 天"
    w = weekend_days(d)
    return "今天是周末，好好休息" if w == 0 else f"距周末还有 {w} 天"


# ============================ 图标绘制 ============================
def _cloud(d, cx, cy, w):
    """浅灰填充云朵"""
    h = w * 0.52
    base = cy + h * 0.30
    d.ellipse([cx - w * 0.50, base - h * 0.72, cx - w * 0.02, base + h * 0.18], fill=SOFT)
    d.ellipse([cx - w * 0.18, base - h * 1.05, cx + w * 0.40, base - h * 0.05], fill=SOFT)
    d.ellipse([cx + w * 0.02, base - h * 0.65, cx + w * 0.50, base + h * 0.18], fill=SOFT)
    d.rounded_rectangle([cx - w * 0.45, base - h * 0.28, cx + w * 0.45, base + h * 0.16],
                        radius=h * 0.22, fill=SOFT)


def _sun(d, cx, cy, r, width):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=DARK, width=width)
    for i in range(8):
        ang = math.pi / 4 * i
        x1 = cx + (r + r * 0.28) * math.cos(ang)
        y1 = cy + (r + r * 0.28) * math.sin(ang)
        x2 = cx + (r + r * 0.62) * math.cos(ang)
        y2 = cy + (r + r * 0.62) * math.sin(ang)
        d.line([x1, y1, x2, y2], fill=DARK, width=width)


def draw_icon(d, cls, cx, cy, size):
    """在 (cx, cy) 中心画 size 大小的天气图标（灰度）"""
    w = size * 0.82
    if cls == "sun":
        _sun(d, cx, cy, size * 0.26, max(2, size // 22))
        return
    if cls == "partly":
        sr = size * 0.16
        sx, sy = cx - w * 0.28, cy - w * 0.30
        _sun(d, sx, sy, sr, max(2, size // 26))
        _cloud(d, cx + w * 0.10, cy + w * 0.16, w * 0.66)
        return
    if cls == "overcast":
        _cloud(d, cx, cy, w)
        return
    if cls == "fog":
        _cloud(d, cx, cy - size * 0.10, w * 0.92)
        for i in range(3):
            y = cy + size * 0.10 + i * size * 0.13
            x0 = cx - w * 0.42 if i % 2 == 0 else cx - w * 0.30
            d.line([x0, y, x0 + w * 0.84, y], fill=GRAY, width=max(2, size // 26))
        return
    if cls == "drizzle":
        _cloud(d, cx, cy - size * 0.08, w)
        for i in range(3):
            x = cx - w * 0.24 + i * w * 0.24
            d.line([x, cy + size * 0.18, x - size * 0.02, cy + size * 0.28],
                   fill=DARK, width=max(2, size // 26))
        return
    if cls in ("rain", "heavyrain"):
        _cloud(d, cx, cy - size * 0.10, w)
        n = 4 if cls == "heavyrain" else 3
        for i in range(n):
            x = cx - w * 0.30 + i * (w * 0.60 / max(1, n - 1))
            y0 = cy + size * 0.16 if cls == "heavyrain" else cy + size * 0.20
            y1 = y0 + size * 0.22 if cls == "heavyrain" else y0 + size * 0.14
            d.line([x, y0, x - size * 0.05, y1], fill=DARK, width=max(2, size // 22))
        return
    if cls == "snow":
        _cloud(d, cx, cy - size * 0.10, w)
        for i in range(3):
            x = cx - w * 0.24 + i * w * 0.24
            y = cy + size * 0.22
            r = size * 0.035
            d.ellipse([x - r, y - r, x + r, y + r], fill=DARK)
        return
    if cls == "thunder":
        _cloud(d, cx, cy - size * 0.12, w)
        x0, y0 = cx - size * 0.02, cy + size * 0.08
        pts = [(x0, y0), (x0 - size * 0.10, y0 + size * 0.16),
               (x0 + size * 0.02, y0 + size * 0.18), (x0 - size * 0.06, y0 + size * 0.34),
               (x0 + size * 0.14, y0 + size * 0.12), (x0 + size * 0.02, y0 + size * 0.10)]
        d.polygon(pts, fill=DARK)
        return
    _cloud(d, cx, cy, w)


# ============================ 绘制辅助 ============================
def draw_centered(d, cx, y, text, font, fill=BLACK):
    box = d.textbbox((0, 0), text, font=font)
    d.text((cx - (box[2] - box[0]) / 2, y), text, font=font, fill=fill)


def draw_month_calendar(d, today, x0, y0, width):
    """当月日历网格（周一开始），返回底部 y"""
    cal = pycal.Calendar(firstweekday=0)
    weeks = list(cal.monthdatescalendar(today.year, today.month))
    cols = 7
    cell_w = width / cols
    row_h = 56

    for i, name in enumerate(["一", "二", "三", "四", "五", "六", "日"]):
        cx = x0 + cell_w * i + cell_w / 2
        draw_centered(d, cx, y0, name, F_SMALL, GRAY if i >= 5 else DARK)
    y = y0 + 40
    for week in weeks:
        for i, day in enumerate(week):
            cx = x0 + cell_w * i + cell_w / 2
            cy = y + 2
            in_month = day.month == today.month
            is_today = day == today
            fest = festival_of(day) if in_month else None
            if is_today:
                r = 20
                d.ellipse([cx - r, cy - 2, cx + r, cy - 2 + 2 * r], fill=BLACK)
            color = WHITE if is_today else (GRAY if (i >= 5 or not in_month) else BLACK)
            draw_centered(d, cx, cy, str(day.day), F_BODY, color)
            # 节日标注：日期下方小字（仅当月日期显示）
            if fest:
                draw_centered(d, cx, cy + 32, fest, F_FEST,
                              DARK if is_today else GRAY)
        y += row_h
    return y


# ============================== 渲染 ==============================
def render(today=None, offline=False):
    """offline=True 时跳过天气和更新时间（用于预生成离线日历包）"""
    if today is None:
        today = beijing_now().date()
    now = beijing_now()

    weather = None
    if not offline:
        try:
            weather = fetch_weather()
        except Exception as e:
            print("天气获取失败（将只显示日历）:", e)

    lu = lunar_of(today)
    month_cn = lu.lunarMonthCn
    if month_cn.endswith("大") or month_cn.endswith("小"):
        month_cn = month_cn[:-1]
    lunar_str = f"农历{month_cn}{lu.lunarDayCn}"
    term = lu.todaySolarTerms
    if term == "无":
        term = None
    fest_today = festival_of(today)

    img = Image.new("L", (W, H), WHITE)
    d = ImageDraw.Draw(img)

    # ============ 顶栏 ============
    d.text((MARGIN, 30), CITY_NAME, font=F_CITY, fill=BLACK)
    head_x = MARGIN + 120
    if fest_today:
        d.text((head_x, 36), f"今天 · {fest_today}", font=F_SUB, fill=DARK)
    elif term:
        d.text((head_x, 36), f"今天 · 「{term}」", font=F_SUB, fill=DARK)
    # 当前时间（随看板一起刷新，精度 = 刷新间隔；逐分钟时钟会让墨水屏费电且频闪，故不做）
    if not offline:
        time_str = now.strftime("%H:%M")
        box_t = d.textbbox((0, 0), time_str, font=F_CITY)
        d.text((W - MARGIN - (box_t[2] - box_t[0]), 30), time_str, font=F_CITY, fill=BLACK)
        tag = "更新于"
        box_u = d.textbbox((0, 0), tag, font=F_SMALL)
        d.text((W - MARGIN - (box_t[2] - box_t[0]) - (box_u[2] - box_u[0]) - 14, 40),
               tag, font=F_SMALL, fill=GRAY)
    d.line([MARGIN, 80, W - MARGIN, 80], fill=LIGHT_GRAY, width=2)

    # ============ 左栏：日期 + 月历 ============
    LX = MARGIN
    LW = 450
    d.text((LX, 98), f"{today.month}月{today.day}日", font=F_DATE_B, fill=BLACK)
    y = 196
    week_cn = "星期" + "一二三四五六日"[today.weekday()]
    d.text((LX, y), week_cn, font=F_WEEK, fill=DARK)
    box = d.textbbox((0, 0), week_cn, font=F_WEEK)
    x2 = LX + (box[2] - box[0]) + 24
    d.text((x2, y + 6), lunar_str, font=F_SUB, fill=GRAY)

    y += 62
    ch = 44
    chip = countdown_chip(today)
    box = d.textbbox((0, 0), chip, font=F_SUB)
    cw, ch = box[2] - box[0] + 44, box[3] - box[1] + 24
    d.rounded_rectangle([LX, y, LX + cw, y + ch], radius=10, fill=BLACK)
    d.text((LX + 22, y + 7), chip, font=F_SUB, fill=WHITE)

    grid_bottom = draw_month_calendar(d, today, LX, y + ch + 26, LW)

    # ============ 右栏：天气 + 备忘 ============
    RX = MARGIN + LW + 52
    RW = W - RX - MARGIN
    d.line([RX - 28, 104, RX - 28, H - 60], fill=LIGHT_GRAY, width=2)
    d.rounded_rectangle([RX - 14, 96, W - MARGIN + 6, H - 52], radius=14, fill=PANEL)

    # 分隔线 + 三天预报（离线模式无天气，直接跳到备忘区）
    if offline:
        y = 330
        d.line([RX + 4, y - 20, W - MARGIN - 8, y - 20], fill=LIGHT_GRAY, width=2)
    else:
        # 当前天气
        d.text((RX + 4, 120), "现在", font=F_SECTION, fill=DARK)
        if weather:
            d.text((RX + 4, 162), f"{weather['temp']}°", font=F_TEMP, fill=BLACK)
            draw_icon(d, weather["icon"], W - MARGIN - 40, 194, 112)
            box = d.textbbox((0, 0), f"{weather['temp']}°", font=F_TEMP)
            x2 = RX + 4 + (box[2] - box[0]) + 30
            d.text((x2, 216), weather["desc"], font=F_SUB, fill=DARK)
            d.text((RX + 4, 266),
                   f"体感 {weather['feels']}°    湿度 {weather['humidity']}%    风 {weather['wind']} km/h",
                   font=F_SMALL, fill=GRAY)
        else:
            d.text((RX + 4, 162), "暂无天气数据", font=F_SUB, fill=GRAY)

        y = 318
        d.line([RX + 4, y, W - MARGIN - 8, y], fill=LIGHT_GRAY, width=2)
        y += 14
        if weather:
            for day_info in weather["days"]:
                wd = "一二三四五六日"[day_info["date"].weekday()]
                label = ("今天" if day_info["date"] == today else
                         ("明天" if day_info["date"] == today + datetime.timedelta(days=1)
                          else f"{day_info['date'].month}/{day_info['date'].day} {wd}"))
                d.text((RX + 4, y + 2), label, font=F_SMALL, fill=DARK)
                draw_icon(d, day_info["icon"], RX + 110, y + 14, 32)
                d.text((RX + 136, y), day_info["desc"], font=F_BODY, fill=BLACK)
                d.text((RX + 248, y + 3), f"{day_info['tmin']}°/{day_info['tmax']}°", font=F_SMALL, fill=DARK)
                pop_str = f"降水 {day_info['pop']}%"
                box = d.textbbox((0, 0), pop_str, font=F_TINY)
                d.text((RX + RW - 6 - (box[2] - box[0]), y + 6), pop_str, font=F_TINY, fill=GRAY)
                y += 50
        else:
            d.text((RX + 4, y), "（检查电脑联网情况）", font=F_BODY, fill=GRAY)
            y += 50

    # 每日一句：一天一句，按日期自动轮换
    y += 4
    d.line([RX + 4, y, W - MARGIN - 8, y], fill=LIGHT_GRAY, width=2)
    y += 10
    d.text((RX + 4, y), "每日一句", font=F_SMALL, fill=GRAY)
    y += 30
    d.text((RX + 4, y), "❝ " + quote_of_day(today)[:15], font=F_BODY, fill=BLACK)
    y += 34

    # 分隔线 + 备忘
    y += 6
    d.line([RX + 4, y, W - MARGIN - 8, y], fill=LIGHT_GRAY, width=2)
    y += 12
    d.text((RX + 4, y), TODO_TITLE, font=F_SECTION, fill=DARK)
    y += 34
    avail = H - 56 - y
    max_lines = max(1, min(TODO_MAX_LINES, avail // 30))
    try:
        with open(TODO_FILE, "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()][:max_lines]
    except OSError:
        lines = []
    for line in lines:
        d.ellipse([RX + 10, y + 11, RX + 16, y + 17], fill=BLACK)
        d.text((RX + 26, y), line[:16], font=F_BODY, fill=BLACK)
        y += 30

    return img


# ============================== 服务 ==============================
def render_and_save():
    os.makedirs(OUT_DIR, exist_ok=True)
    img = render()
    # 预览图：保持横版设计方向
    img.save(os.path.join(OUT_DIR, "dashboard.png"), "PNG", optimize=True)
    # Kindle 用图：旋转成屏幕物理方向（竖屏 framebuffer）
    if DISPLAY_ROTATION:
        img_out = img.rotate(DISPLAY_ROTATION, expand=True)
    else:
        img_out = img
    img_out.save(os.path.join(OUT_DIR, "dashboard_kindle.png"), "PNG", optimize=True)
    print(f"[{datetime.datetime.now():%H:%M:%S}] "
          f"已生成 dashboard.png（设计预览）+ dashboard_kindle.png（真机方向）")


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/dashboard.png", "/"):
            path = os.path.join(OUT_DIR, "dashboard_kindle.png")
            try:
                with open(path, "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except FileNotFoundError:
                self.send_error(404)
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass


def get_lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    if "--once" in sys.argv:
        render_and_save()
        return

    render_and_save()
    server = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    ip = get_lan_ip()
    print(f"看板服务已启动：")
    print(f"  电脑本机预览：http://127.0.0.1:{PORT}/dashboard.png")
    print(f"  Kindle 拉图地址：http://{ip}:{PORT}/dashboard.png  ← 填到 kindle_run.sh 的 SERVER 里")
    print(f"  每 {REFRESH_MINUTES} 分钟自动重新渲染，Ctrl+C 退出")

    try:
        while True:
            time.sleep(REFRESH_MINUTES * 60)
            render_and_save()
    except KeyboardInterrupt:
        print("已退出")


if __name__ == "__main__":
    main()
