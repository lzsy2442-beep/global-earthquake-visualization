# -*- coding: utf-8 -*-
"""生成全球与我国主要地震带的阴影区多边形，并注入两份页面模板。

依据《普通地质学》（舒良树）第七章第四节「地震的分布」：
  全球：环太平洋地震带、地中海—印尼地震带、洋脊地震带、陆内变形带；
  我国：邻近环太平洋地震带、贺兰山—六盘山—龙门山—横断山地震带、我国西部地震带。

做法：手绘各带中心线（经纬度折线），按给定宽度（km）向两侧缓冲成带状多边形，
按 ±180° 经线裁切后输出 [lon, lat] 环。输出：
  data/belts.json                         生成的阴影区数据（供核对）
  scripts/page_template.html              注入 /*__BELTS_BEGIN__*/ … /*__BELTS_END__*/
  scripts/page_template_m3.html           同上

用法：python scripts/build_belts.py [--preview]
"""
import argparse
import json
import math
import os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATES = [
    os.path.join(BASE, "scripts", "page_template.html"),
    os.path.join(BASE, "scripts", "page_template_m3.html"),
]
OUT_JSON = os.path.join(BASE, "data", "belts.json")

BEGIN = "/*__BELTS_BEGIN__*/"
END = "/*__BELTS_END__*/"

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
        "note": "沿全球洋中脊分布，均为浅源地震，震级一般较小。",
    },
    "intra": {
        "label": "陆内变形带",
        "color": "#7f5aa8",
        "text": "#573a78",
        "note": "板块碰撞或裂谷作用在大陆内部形成的断裂带，震源浅、破坏性强，如东非裂谷地震带。",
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
}

# 每个带：中心线（经度, 纬度）…、带宽 km、图上注记（经度, 纬度, 文字, 旋转角度）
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
        {
            "cat": "ridge",
            "name": "大洋中脊地震带（大西洋）",
            "width": 300,
            "line": [
                (-19.0, 66.0), (-22.0, 63.0), (-27.0, 59.0), (-31.0, 55.0), (-34.0, 51.0),
                (-36.0, 47.0), (-38.0, 43.0), (-40.0, 38.0), (-42.0, 33.0), (-43.5, 28.0),
                (-42.5, 23.0), (-40.0, 18.0), (-37.0, 13.0), (-34.0, 8.0), (-30.0, 3.0),
                (-26.0, -2.0), (-22.0, -7.0), (-18.0, -12.0), (-14.0, -18.0), (-12.0, -24.0),
                (-11.0, -30.0), (-9.0, -36.0), (-5.0, -42.0), (0.0, -47.0), (6.0, -51.0),
                (12.0, -54.0), (18.0, -56.0),
            ],
            "labels": [(-38.0, 12.0, "洋脊地震带", 0)],
        },
        {
            "cat": "ridge",
            "name": "东太平洋海隆",
            "width": 260,
            "line": [
                (-108.5, 22.0), (-106.5, 17.0), (-104.5, 12.0), (-105.5, 6.0), (-108.0, 1.0),
                (-111.0, -4.0), (-114.0, -9.0), (-116.5, -14.0), (-119.0, -19.0), (-122.5, -24.0),
                (-126.5, -29.0), (-131.0, -34.0), (-136.0, -39.0), (-141.5, -44.0), (-147.0, -48.5),
                (-152.0, -52.5), (-157.0, -56.0),
            ],
            "labels": [(-121.0, -22.0, "洋脊地震带", 0)],
        },
        {
            "cat": "ridge",
            "name": "印度洋中脊",
            "width": 260,
            "line": [
                (17.0, -53.0), (24.0, -49.5), (32.0, -46.0), (40.0, -42.0), (48.0, -38.0),
                (55.0, -33.5), (61.0, -28.5), (65.5, -23.5), (68.5, -18.0), (70.0, -12.0),
                (69.0, -6.0), (66.0, -1.0), (62.0, 4.0), (58.0, 8.0),
            ],
            "labels": [(45.0, -40.0, "洋脊地震带", 0)],
        },
        {
            "cat": "ridge",
            "name": "东南印度洋中脊",
            "width": 240,
            "line": [
                (67.0, -26.0), (75.0, -30.0), (84.0, -34.0), (94.0, -38.0), (104.0, -42.5),
                (114.0, -47.0), (124.0, -50.0), (134.0, -51.5), (144.0, -52.5),
            ],
            "labels": [],
        },
        {
            "cat": "intra",
            "name": "东非裂谷地震带",
            "width": 260,
            "line": [
                (38.0, 15.0), (37.5, 11.0), (36.5, 7.0), (36.0, 3.0), (35.0, -1.0),
                (34.0, -5.0), (33.5, -9.0), (33.0, -13.0), (32.0, -17.0), (31.0, -21.0),
                (30.0, -25.0), (28.5, -29.0), (27.0, -33.0), (26.0, -36.5),
            ],
            "labels": [(30.0, 4.0, "陆内变形带", 0)],
        },
        {
            "cat": "intra",
            "name": "贝加尔裂谷带",
            "width": 200,
            "line": [(98.5, 51.0), (102.0, 52.0), (105.5, 53.5), (109.0, 55.0), (112.5, 56.5)],
            "labels": [],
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
            "labels": [(105.9, 37.0, "贺兰山—六盘山", -82), (101.3, 27.0, "龙门山—横断山", -82)],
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
    ],
}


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

    # 圆头端帽：用半圆采样闭合
    def cap(ux, uy, p, latm, forward):
        pts_cap = []
        steps = 12
        for k in range(steps + 1):
            a = math.pi * k / steps
            # 局部单位向量（km）：n*cos(a) ± t*sin(a)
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
        # 去重并闭合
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


def build():
    data = {"cats": CATS, "global": [], "cn": []}
    for region in ("global", "cn"):
        for belt in BELTS[region]:
            ring = band_ring(belt["line"], belt["width"])
            pieces = wrap_rings(ring)
            data[region].append({
                "cat": belt["cat"],
                "name": belt["name"],
                "polygons": pieces,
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
