# -*- coding: utf-8 -*-
"""生成全球与我国主要地震带的阴影区多边形，并注入两份页面模板。

依据《普通地质学》（舒良树）第七章第四节「地震的分布」：
  全球：环太平洋地震带、地中海—印尼地震带、洋脊地震带、陆内变形带；
  我国：邻近环太平洋地震带、贺兰山—六盘山—龙门山—横断山地震带、
        我国西部地震带，以及华北陆内地震带（郯庐、汾渭、银川）。

洋脊与陆内裂谷的中心线来自 PB2002（Bird 2003）板块边界台阶数据，
由 scripts/build_boundary_lines.py 提取到 data/belts_lines.json；
其余各带为教学示意的手绘中心线。所有中心线按公里宽度向两侧缓冲成带状
多边形，按 ±180° 经线裁切后输出 [lon, lat] 环。

输出：
  data/belts.json                         生成的阴影区数据（供核对）
  scripts/page_template.html              注入 /*__BELTS_BEGIN__*/ … /*__BELTS_END__*/
  scripts/page_template_m3.html           同上

用法：python scripts/build_belts.py [--preview]
"""
import argparse
import json
import math
import os

try:
    from shapely import affinity
    from shapely.geometry import Polygon, box
    from shapely.ops import unary_union
    HAVE_SHAPELY = True
except ImportError:
    HAVE_SHAPELY = False

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = [
    os.path.join(BASE, "scripts", "page_template.html"),
    os.path.join(BASE, "scripts", "page_template_m3.html"),
]
OUT_JSON = os.path.join(BASE, "data", "belts.json")
LINES_JSON = os.path.join(BASE, "data", "belts_lines.json")

BEGIN = "/*__BELTS_BEGIN__*/"
END = "/*__BELTS_END__*/"

# 统一加宽系数：手机与投影上都更容易看清
WIDEN = 1.32

CATS = {
    "pacific": {
        "label": "环太平洋地震带",
        "color": "#d9552f",
        "text": "#9c351d",
        "note": "释放全球约 80% 的地震，浅源、中源、深源地震齐全，几乎所有深源地震都发生在这里。",
    },
    "med": {
        "label": "地中海—印尼地震带",
        "color": "#d9a11f",
        "text": "#8a6410",
        "note": "横贯欧、亚、非三大洲，全长超过 20000 km，释放约 15% 的地震，以浅源、中源为主，缺少深源地震。",
    },
    "ridge": {
        "label": "洋脊地震带",
        "color": "#2b86a8",
        "text": "#1c6380",
        "note": "沿全球洋中脊分布，包括大西洋、东太平洋、印度洋与北冰洋中脊，均为浅源地震，震级一般较小。",
    },
    "intra": {
        "label": "陆内变形带",
        "color": "#7f5aa8",
        "text": "#573a78",
        "note": "板块碰撞或裂谷作用在大陆内部形成的断裂带，震源浅、破坏性强，如东非裂谷、贝加尔裂谷。",
    },
    "cn-pacific": {
        "label": "邻近环太平洋地震带",
        "color": "#d9552f",
        "text": "#9c351d",
        "note": "沿近南北方向从东北长白山经渤海湾、黄海至东南沿海、台湾，以中—浅源地震为主；东北是我国唯一有深源地震的地区。",
    },
    "cn-ns": {
        "label": "贺兰山—六盘山—龙门山—横断山地震带",
        "color": "#c2416f",
        "text": "#8f2a4f",
        "note": "纵贯我国中部、近南北向延伸，受太平洋、欧亚、印度三大板块联合夹击，地震频繁、震级大，汶川、昭通地震均发生在此带。",
    },
    "cn-west": {
        "label": "我国西部地震带",
        "color": "#7f5aa8",
        "text": "#573a78",
        "note": "新近断裂活动强烈，地震集中在高山与盆地交界，主要分布在塔里木盆地盆山交接带、昆仑山北缘和青藏高原。",
    },
    "cn-intra": {
        "label": "华北内陆地震带",
        "color": "#2f7d6d",
        "text": "#1d5a4e",
        "note": "大陆内部的裂谷与活动断裂带：郯庐、汾渭、银川地震带，震源浅、破坏性强。1668 年郯城 8.5 级、1976 年唐山 7.8 级都发生在这一断裂系统附近。",
    },
}

# 各类别的填充浓度：洋脊带窄且相邻线段会重叠，浓度低一些更干净
for _k, _a in {"pacific": 0.30, "med": 0.30, "ridge": 0.26, "intra": 0.24,
               "cn-pacific": 0.30, "cn-ns": 0.30, "cn-west": 0.30, "cn-intra": 0.28}.items():
    CATS[_k]["alpha"] = _a

# 手绘中心线：环太平洋、地中海—印尼，以及我国三个地带
BELTS = {
    "global": [
        {
            "cat": "pacific",
            "name": "环太平洋地震带（西支）",
            "width": 620,
            "line": [
                (161.0, 56.5), (159.0, 54.0), (156.0, 51.5), (152.0, 48.5), (148.0, 46.0),
                (144.5, 44.0), (142.5, 42.5), (140.5, 40.0), (139.5, 37.5), (138.0, 35.5),
                (135.0, 34.0), (131.5, 33.0), (129.0, 31.0), (126.5, 28.5), (124.0, 26.5),
                (122.0, 24.5), (121.5, 22.5), (121.8, 20.0), (121.5, 17.5), (122.0, 15.5),
                (123.0, 13.5), (125.0, 11.5), (126.0, 9.0), (127.0, 6.5), (128.0, 4.0),
                (127.0, 1.5), (126.0, -1.0), (126.5, -3.5), (128.0, -5.5), (130.0, -6.5),
                (133.0, -6.0), (136.0, -5.0), (139.0, -4.5), (142.0, -5.5), (145.0, -6.5),
                (148.0, -8.0), (151.0, -9.0), (155.0, -9.3), (159.0, -9.5), (162.0, -11.0),
                (164.5, -13.5), (167.0, -16.5), (169.5, -19.0), (172.0, -21.5), (174.5, -24.0),
                (176.5, -26.5), (178.0, -29.0), (178.5, -31.5), (177.0, -34.0), (175.0, -36.5),
                (173.0, -39.0), (171.5, -41.5), (170.0, -44.0), (168.0, -46.5),
            ],
            "labels": [(150.0, 38.5, "环太平洋地震带", 0)],
        },
        {
            "cat": "pacific",
            "name": "环太平洋地震带（东支）",
            "width": 620,
            "line": [
                (166.0, 55.5), (171.0, 53.5), (176.0, 52.5), (181.0, 52.0), (186.0, 52.5),
                (191.0, 53.5), (196.0, 55.0), (200.0, 57.0), (205.0, 58.5), (210.0, 59.5),
                (215.0, 60.0), (220.0, 59.5), (225.0, 58.0), (230.0, 56.0), (233.0, 53.5),
                (235.5, 51.0), (236.5, 48.0), (237.5, 45.0), (238.5, 42.0), (239.5, 39.0),
                (240.5, 36.0), (242.0, 33.0), (244.0, 30.0), (247.0, 27.5), (251.0, 25.5),
                (255.0, 23.5), (258.5, 21.5), (261.5, 19.0), (264.0, 16.5), (266.0, 14.0),
                (267.5, 11.5), (269.0, 9.0), (271.0, 6.5), (273.0, 4.0), (274.5, 1.5),
                (275.5, -1.5), (276.5, -4.5), (278.0, -8.0), (280.0, -11.0), (282.0, -14.0),
                (284.5, -17.0), (286.5, -20.5), (288.0, -24.0), (289.5, -27.5), (290.5, -31.0),
                (291.0, -34.5), (291.5, -38.0), (291.0, -41.5), (290.5, -45.0), (289.5, -48.5),
                (288.5, -52.0),
            ],
            "labels": [(-132.0, 48.0, "环太平洋地震带", 0)],
        },
        {
            "cat": "med",
            "name": "地中海—印尼地震带",
            "width": 560,
            "line": [
                (-26.0, 38.0), (-20.0, 36.5), (-14.0, 35.5), (-9.0, 36.0), (-4.0, 36.5),
                (1.0, 37.0), (6.0, 37.5), (10.0, 38.5), (13.5, 39.5), (17.0, 39.5),
                (20.5, 39.0), (24.0, 38.5), (27.5, 38.5), (31.0, 38.5), (35.0, 38.5),
                (39.0, 38.5), (43.0, 37.5), (46.5, 35.5), (50.0, 33.0), (53.5, 31.0),
                (57.0, 29.5), (60.5, 29.5), (64.0, 30.5), (67.5, 32.0), (71.0, 33.5),
                (74.5, 33.5), (77.5, 32.0), (80.5, 30.5), (83.5, 29.0), (86.5, 28.0),
                (89.5, 27.0), (92.5, 26.0), (95.0, 24.5), (96.0, 22.0), (96.0, 19.0),
                (97.0, 16.0), (97.5, 13.0), (98.0, 10.0), (97.0, 7.0), (98.0, 5.0),
                (100.0, 2.5), (102.0, 0.0), (104.0, -2.5), (106.0, -4.5), (108.5, -6.5),
                (111.5, -7.5), (114.5, -8.0), (118.0, -8.5), (121.5, -8.8), (124.5, -8.0),
                (127.0, -7.2),
            ],
            "labels": [(17.0, 34.8, "地中海—印尼地震带", 0)],
        },
    ],
    "cn": [
        {
            "cat": "cn-pacific",
            "name": "邻近环太平洋地震带（东北—华北—东南沿海）",
            "width": 240,
            "line": [
                (128.5, 43.5), (127.0, 41.5), (125.0, 40.5), (123.0, 40.0), (121.5, 39.5),
                (120.0, 38.5), (119.0, 37.0), (118.5, 35.5), (119.5, 34.5), (121.0, 33.0),
                (122.0, 31.0), (122.0, 29.0), (121.0, 27.0), (120.0, 25.5), (119.0, 24.0),
                (117.0, 23.5),
            ],
            "labels": [(123.0, 33.5, "邻近环太平洋地震带", 0)],
        },
        {
            "cat": "cn-pacific",
            "name": "台湾地震带",
            "width": 160,
            "line": [(121.8, 25.2), (121.5, 23.7), (121.0, 22.3), (120.8, 21.5)],
            "labels": [],
        },
        {
            "cat": "cn-ns",
            "name": "贺兰山—六盘山—龙门山—横断山地震带",
            "width": 220,
            "line": [
                (106.5, 39.5), (106.0, 37.5), (105.5, 36.0), (105.0, 34.5), (104.5, 33.0),
                (104.0, 31.5), (103.5, 30.5), (102.5, 29.0), (101.5, 27.5), (100.0, 26.0),
                (99.0, 24.5), (98.5, 23.0), (98.0, 21.5),
            ],
            "labels": [(105.9, 37.0, "贺兰山—六盘山", -82, 2.5), (101.3, 27.0, "龙门山—横断山", -82, 2.5)],
        },
        {
            "cat": "cn-west",
            "name": "我国西部地震带（天山）",
            "width": 220,
            "line": [
                (74.5, 42.5), (78.0, 42.8), (81.5, 43.0), (85.0, 43.2), (88.5, 43.5),
                (92.0, 43.5), (95.0, 43.0),
            ],
            "labels": [(84.5, 44.7, "天山", 0)],
        },
        {
            "cat": "cn-west",
            "name": "我国西部地震带（昆仑山北缘）",
            "width": 220,
            "line": [
                (76.0, 36.8), (80.0, 36.5), (84.0, 36.3), (88.0, 36.0), (92.0, 36.0),
                (96.0, 35.5), (99.0, 35.0),
            ],
            "labels": [(86.0, 37.6, "昆仑山", 0)],
        },
        {
            "cat": "cn-west",
            "name": "我国西部地震带（青藏高原）",
            "width": 260,
            "line": [
                (74.0, 35.5), (77.0, 33.0), (80.5, 31.0), (84.0, 29.5), (87.5, 28.5),
                (91.0, 28.0), (94.5, 28.5), (97.5, 29.5), (100.0, 30.5),
            ],
            "labels": [(87.0, 31.5, "我国西部地震带", 0)],
        },
        {
            "cat": "cn-west",
            "name": "我国西部地震带（阿尔金）",
            "width": 180,
            "line": [(88.0, 39.0), (91.5, 38.5), (95.0, 38.0), (98.0, 37.0)],
            "labels": [],
        },
        {
            "cat": "cn-intra",
            "name": "郯庐地震带",
            "width": 130,
            "line": [
                (115.3, 29.8), (116.0, 30.4), (116.8, 31.0), (117.3, 31.4), (117.9, 32.6),
                (118.2, 33.5), (118.4, 34.4), (118.6, 35.2), (118.9, 36.0), (119.2, 36.8),
                (119.8, 37.6), (120.4, 38.4), (121.5, 39.6), (122.4, 40.6), (123.3, 41.8),
                (124.6, 43.2), (126.2, 44.7), (128.0, 45.8), (129.8, 46.5), (131.3, 47.4),
            ],
            "labels": [(120.4, 38.8, "郯庐地震带", -65)],
        },
        {
            "cat": "cn-intra",
            "name": "汾渭地震带",
            "width": 110,
            "line": [
                (113.5, 40.3), (113.0, 39.6), (112.7, 38.8), (112.5, 38.0), (112.2, 37.2),
                (111.8, 36.4), (111.2, 35.6), (110.6, 35.0), (109.8, 34.6), (108.8, 34.4),
                (107.8, 34.4), (106.9, 34.4),
            ],
            "labels": [(110.3, 34.9, "汾渭地震带", -18, 2.5)],
        },
        {
            "cat": "cn-intra",
            "name": "银川地震带",
            "width": 90,
            "line": [(106.5, 39.1), (106.3, 38.5), (106.1, 37.9), (106.0, 37.3), (105.9, 36.9)],
            "labels": [],
        },
    ],
}

# 由 PB2002 生成的洋脊分组（按中心点位置判断）
RIDGE_GROUPS = [
    {
        "key": "arctic",
        "name": "洋脊地震带（北冰洋中脊）",
        "labels": [(60.0, 83.5, "北冰洋中脊", 0)],
        "test": lambda lon, lat: lat > 72.0,
    },
    {
        "key": "atlantic",
        "name": "洋脊地震带（大西洋中脊）",
        "labels": [(-31.0, 10.0, "大西洋中脊", 0)],
        "test": lambda lon, lat: -80.0 <= lon <= 25.0,
    },
    {
        "key": "epacific",
        "name": "洋脊地震带（东太平洋海隆）",
        "labels": [(-116.0, -22.0, "东太平洋海隆", 0)],
        "test": lambda lon, lat: lon <= -70.0,
    },
    {
        "key": "indian",
        "name": "洋脊地震带（印度洋中脊）",
        "labels": [(78.0, -26.0, "印度洋中脊", 0)],
        "test": lambda lon, lat: True,
    },
]

# 陆内裂谷：从 PB2002 的 CRB 线里挑出东非裂谷与贝加尔裂谷
RIFT_GROUPS = [
    {
        "key": "east-africa",
        "name": "陆内变形带（东非裂谷）",
        "labels": [(34.2, -1.0, "东非裂谷", -80)],
        "test": lambda lon, lat: 25.0 <= lon <= 45.0 and -18.0 <= lat <= 16.0,
    },
    {
        "key": "baikal",
        "name": "陆内变形带（贝加尔裂谷）",
        "labels": [(104.5, 53.5, "贝加尔裂谷", -55)],
        "test": lambda lon, lat: 95.0 <= lon <= 122.0 and 48.0 <= lat <= 60.0,
    },
]


def load_boundary_lines():
    if not os.path.exists(LINES_JSON):
        print("warning: %s 不存在，洋脊/裂谷将使用空数据" % LINES_JSON)
        return {"ridges": [], "rifts": []}
    with open(LINES_JSON, encoding="utf-8") as f:
        return json.load(f)


def norm_lon(lon):
    return ((lon + 180.0) % 360.0) - 180.0


def group_lines(lines, groups):
    buckets = {g["key"]: [] for g in groups}
    for ln in lines:
        lat = sum(p[1] for p in ln) / len(ln)
        lon = norm_lon(sum(p[0] for p in ln) / len(ln))
        for g in groups:
            if g["test"](lon, lat):
                buckets[g["key"]].append([(p[0], p[1]) for p in ln])
                break
    out = []
    for g in groups:
        if buckets[g["key"]]:
            out.append({
                "cat": "ridge" if g["key"] != "east-africa" and g["key"] != "baikal" else "intra",
                "name": g["name"],
                "width": 300 if g["key"] in ("east-africa", "baikal") else 340,
                "lines": buckets[g["key"]],
                "labels": g["labels"],
            })
    return out


def line_length_km(line):
    total = 0.0
    for a, b in zip(line, line[1:]):
        latm = math.radians((a[1] + b[1]) / 2.0)
        total += math.hypot((b[0] - a[0]) * 111.32 * max(math.cos(latm), 0.05),
                            (b[1] - a[1]) * 110.57)
    return total


def is_minor_ridge(line):
    """判断要不要丢掉这条洋脊线。

    PB2002 把西太平洋的一系列弧后扩张中心（马里亚纳海槽、劳盆地、北斐济、
    马努斯、伍德拉克等）也标成了 OSR，它们在地图上是零碎的蓝色小块，
    与教材讲的三大洋中脊不是一回事；过短的碎片也一并去掉。
    """
    if line_length_km(line) < 250.0:
        return True
    lon = sum(p[0] for p in line) / len(line)
    lat = sum(p[1] for p in line) / len(line)
    lon = lon % 360.0  # 跨日界线的线用 0–360 判断，避免换算成负经度后漏掉
    return 88.0 <= lon <= 200.0 and -42.0 <= lat <= 22.0


def collect_items():
    boundary = load_boundary_lines()
    ridges = [ln for ln in boundary.get("ridges", []) if not is_minor_ridge(ln)]
    items = {"global": list(BELTS["global"]), "cn": list(BELTS["cn"])}
    items["global"] += group_lines(ridges, RIDGE_GROUPS)
    items["global"] += group_lines(boundary.get("rifts", []), RIFT_GROUPS)
    return items


def densify(points, step_km=40.0):
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        latm = math.radians((a[1] + b[1]) / 2.0)
        dx = (b[0] - a[0]) * 111.32 * max(math.cos(latm), 0.05)
        dy = (b[1] - a[1]) * 110.57
        n = max(1, int(math.ceil(math.hypot(dx, dy) / step_km)))
        for i in range(1, n + 1):
            t = i / float(n)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def band_ring(points, width_km):
    pts = densify(points)
    half = width_km / 2.0
    left, right = [], []
    end_tan = None
    start_tan = None
    for i, p in enumerate(pts):
        if i == 0:
            t = (pts[1][0] - p[0], pts[1][1] - p[1])
        elif i == len(pts) - 1:
            t = (p[0] - pts[i - 1][0], p[1] - pts[i - 1][1])
        else:
            t = (pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1])
        latm = math.radians(p[1])
        ax = t[0] * 111.32 * max(math.cos(latm), 0.05)
        ay = t[1] * 110.57
        L = math.hypot(ax, ay) or 1.0
        ux, uy = ax / L, ay / L
        nx, ny = -uy, ux
        if i == 0:
            start_tan = (ux, uy, p, latm)
        if i == len(pts) - 1:
            end_tan = (ux, uy, p, latm)
        dlat = half * ny / 110.57
        dlon = half * nx / (111.32 * max(math.cos(latm), 0.05))
        left.append((p[0] + dlon, p[1] + dlat))
        right.append((p[0] - dlon, p[1] - dlat))

    def cap(ux, uy, p, latm, forward):
        pts_cap = []
        steps = 10
        for k in range(steps + 1):
            a = math.pi * k / steps
            mx = -uy * math.cos(a) + (ux if forward else -ux) * math.sin(a)
            my = ux * math.cos(a) + (uy if forward else -uy) * math.sin(a)
            dlat = half * my / 110.57
            dlon = half * mx / (111.32 * max(math.cos(latm), 0.05))
            pts_cap.append((p[0] + dlon, p[1] + dlat))
        return pts_cap

    ring = list(left)
    ring += cap(*end_tan, True)
    ring += list(reversed(right))
    ring += list(reversed(cap(*start_tan, False)))
    ring.append(ring[0])
    return ring


def clip_bound(ring, bound, keep_le):
    """Sutherland-Hodgman：保留 x <= bound（keep_le）或 x >= bound 的一侧。"""
    out = []
    n = len(ring)
    for i in range(n - 1):
        a, b = ring[i], ring[i + 1]
        ain = (a[0] <= bound) if keep_le else (a[0] >= bound)
        bin_ = (b[0] <= bound) if keep_le else (b[0] >= bound)
        if ain:
            out.append(a)
        if ain != bin_:
            t = (bound - a[0]) / (b[0] - a[0])
            out.append((bound, a[1] + (b[1] - a[1]) * t))
    return out


def wrap_rings(ring):
    """把跨界环切成落在 [-180, 180] 内的若干环。"""
    lons = [p[0] for p in ring]
    variants = [ring]
    if max(lons) > 180.0:
        variants.append([(x - 360.0, y) for x, y in ring])
    if min(lons) < -180.0:
        variants.append([(x + 360.0, y) for x, y in ring])
    out = []
    for r in variants:
        piece = clip_bound(r, 180.0, True)
        piece = clip_bound(piece, -180.0, False)
        if len(piece) < 4:
            continue
        clean = []
        for p in piece:
            q = (round(p[0], 2), round(p[1], 2))
            if not clean or q != clean[-1]:
                clean.append(q)
        if len(clean) < 4:
            continue
        if clean[0] != clean[-1]:
            clean.append(clean[0])
        area = 0.0
        for i in range(len(clean) - 1):
            area += clean[i][0] * clean[i + 1][1] - clean[i + 1][0] * clean[i][1]
        if abs(area) < 0.05:
            continue
        out.append(clean)
    return out


def split_line_km(line, span_km=700.0, step_km=400.0):
    """按重叠窗口切段：每段 700 km、每 400 km 起一段。

    缓冲用平头端帽（cap_style=2）时，段与段的接缝会被相邻段盖住；
    窗口内纬度变化不大，宽度失真可以忽略。
    """
    pts = densify(line, 20.0)
    span = max(2, int(round(span_km / 20.0)))
    step = max(1, int(round(step_km / 20.0)))
    chunks = []
    for i in range(0, len(pts), step):
        chunk = pts[i:i + span + 1]
        if len(chunk) >= 2:
            chunks.append(chunk)
        if i + span >= len(pts):
            break
    return chunks


def resample(line, step_km=25.0):
    """按等距重采样，避免切角后点距不均导致法线抖动、带宽忽粗忽细。"""
    out = [line[0]]
    for a, b in zip(line, line[1:]):
        latm = math.radians((a[1] + b[1]) / 2.0)
        d = math.hypot((b[0] - a[0]) * 111.32 * max(math.cos(latm), 0.05),
                       (b[1] - a[1]) * 110.57)
        n = max(1, int(round(d / step_km)))
        for k in range(1, n + 1):
            t = k / float(n)
            out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
    return out


def smooth_moving(line, window=21):
    """滑动平均：把曲率半径压到大于带宽，避免内侧偏移自交后出现波浪边。"""
    n = len(line)
    half = max(1, window // 2)
    out = []
    for i in range(n):
        a = max(0, i - half)
        b = min(n, i + half + 1)
        xs = [p[0] for p in line[a:b]]
        ys = [p[1] for p in line[a:b]]
        out.append((sum(xs) / len(xs), sum(ys) / len(ys)))
    return out


def buffer_lines(lines, width_km):
    """按每点局地宽度手工生成带状环，再用 shapely buffer(0) 清掉自交尖刺。

    这样带子的地面宽度处处准确，也不会有分段缓冲的接缝鼓包；
    平滑窗口按带宽自适应，窄带不会被过度拉直。
    """
    geoms = []
    for ln in lines:
        pts = resample(ln, 25.0)
        win = int(width_km * 1.2 / 25.0)
        win = max(3, min(len(pts) // 4, win, 31))
        if win % 2 == 0:
            win += 1
        ring = band_ring(smooth_moving(pts, win), width_km)
        try:
            geom = Polygon(ring).buffer(0)
        except Exception:
            continue
        if not geom.is_empty:
            geoms.append(geom)
    merged = unary_union(geoms)
    parts = list(merged.geoms) if merged.geom_type == "MultiPolygon" else [merged]
    out = []
    for part in parts:
        if part.is_empty or part.geom_type != "Polygon":
            continue
        for shift in (-360.0, 0.0, 360.0):
            g = affinity.translate(part, xoff=shift) if shift else part
            clipped = g.intersection(box(-180.0, -89.9, 180.0, 89.9))
            if clipped.is_empty:
                continue
            pieces = list(clipped.geoms) if clipped.geom_type == "MultiPolygon" else [clipped]
            for piece in pieces:
                if piece.is_empty or piece.geom_type != "Polygon":
                    continue
                simp = piece.simplify(0.02, preserve_topology=True)
                if simp.is_empty or simp.geom_type != "Polygon":
                    continue
                ring = [[round(x, 2), round(y, 2)] for x, y in simp.exterior.coords]
                if len(ring) >= 4:
                    out.append(ring)
    return out


def build():
    items = collect_items()
    data = {"cats": CATS, "global": [], "cn": []}
    for region in ("global", "cn"):
        for belt in items[region]:
            width = belt["width"] * WIDEN
            lines = belt.get("lines") or [belt["line"]]
            if HAVE_SHAPELY:
                pieces = buffer_lines(lines, width)
            else:
                pieces = []
                for ln in lines:
                    pieces += wrap_rings(band_ring(ln, width))
            # 带轴：洋脊、陆内带窄且分段多，用中心线示意比描边更连贯
            spines = []
            for ln in lines:
                spines.append([[round(lon, 2), round(lat, 2)] for lon, lat in ln])
            data[region].append({
                "cat": belt["cat"],
                "name": belt["name"],
                "polygons": pieces,
                "spines": spines,
                "labels": belt.get("labels", []),
            })
    return data


def inject(data):
    js = "var BELT_DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";"
    for path in TEMPLATES:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        i, j = text.find(BEGIN), text.find(END)
        if i < 0 or j < 0:
            raise SystemExit("模板缺少地震带数据标记: " + path)
        text = text[:i + len(BEGIN)] + "\n" + js + "\n" + text[j:]
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("inject %-30s %.1f KB" % (os.path.basename(path), len(js) / 1024.0))


def preview(data, out):
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1800, 900
    img = Image.new("RGB", (W, H), "#eef4f8")
    d = ImageDraw.Draw(img)
    for x in range(0, W, 50):
        d.line([(x, 0), (x, H)], fill="#e2ebf1")
    for y in range(0, H, 50):
        d.line([(0, y), (W, y)], fill="#e2ebf1")
    d.line([(W / 2, 0), (W / 2, H)], fill="#c9d8e2", width=2)
    d.line([(0, H / 2), (W, H / 2)], fill="#c9d8e2", width=2)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 16)
    except Exception:
        font = ImageFont.load_default()
    for region in ("global", "cn"):
        for belt in data[region]:
            color = CATS[belt["cat"]]["color"]
            for ring in belt["polygons"]:
                pts = [((lon + 180) / 360 * W, (90 - lat) / 180 * H) for lon, lat in ring]
                d.polygon(pts, fill=color, outline=color)
            for lab in belt["labels"]:
                x = (lab[0] + 180) / 360 * W
                y = (90 - lab[1]) / 180 * H
                d.text((x, y), lab[2], fill="#1b2b3a", font=font, anchor="mm")
    img.save(out)
    print("preview", out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()
    data = build()
    with open(OUT_JSON, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    n_pts = sum(len(r) for reg in ("global", "cn") for b in data[reg] for r in b["polygons"])
    print("belts: global=%d cn=%d polygons=%d vertices=%d json=%.1f KB" % (
        len(data["global"]), len(data["cn"]),
        sum(len(b["polygons"]) for reg in ("global", "cn") for b in data[reg]),
        n_pts, os.path.getsize(OUT_JSON) / 1024.0))
    inject(data)
    if args.preview:
        preview(data, os.path.join(BASE, "_dev", "belts_preview.png"))


if __name__ == "__main__":
    main()
