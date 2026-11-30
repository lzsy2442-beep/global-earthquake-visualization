# -*- coding: utf-8 -*-
"""从 PB2002 板块边界台阶数据中提取洋中脊与陆内裂谷中心线。

数据来源：Peter Bird (2003) An updated digital model of plate boundaries,
经 https://github.com/fraxen/tectonicplates 转成 GeoJSON（CC BY-SA）。
脚本只保留 STEPCLASS 为 OSR（洋中脊）与 CRB（陆内裂谷）的台阶，
按板块对 + 序号串成连续折线，做 Douglas-Peucker 简化后写入
data/belts_lines.json，供 build_belts.py 缓冲成阴影区。

用法：python scripts/build_boundary_lines.py [--refresh]
"""
import argparse
import json
import math
import os
import urllib.request

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(BASE, "data", "_pb2002_steps.json")
OUT = os.path.join(BASE, "data", "belts_lines.json")
URL = "https://raw.githubusercontent.com/fraxen/tectonicplates/master/GeoJSON/PB2002_steps.json"

# 离群点过滤：这些线太短或位置明显不对时丢弃（km）
MIN_LEN_KM = 120.0
SIMPLIFY_TOL = 0.08


def load(refresh=False):
    if refresh or not os.path.exists(RAW):
        print("downloading PB2002 steps ...")
        raw = urllib.request.urlopen(URL, timeout=180).read().decode("utf-8")
        with open(RAW, "w", encoding="utf-8") as f:
            f.write(raw)
    with open(RAW, encoding="utf-8") as f:
        return json.load(f)["features"]


def unwrap(lon, ref):
    while lon - ref > 180.0:
        lon -= 360.0
    while lon - ref < -180.0:
        lon += 360.0
    return lon


def chain(feats, stepclass):
    groups = {}
    for f in feats:
        p = f["properties"]
        if p.get("STEPCLASS") != stepclass:
            continue
        key = (p["PLATEBOUND"], p.get("STEPCONTIN") or p.get("BOUNDCONT"))
        groups.setdefault(p["PLATEBOUND"], []).append(f)

    lines = []
    for platebound, fs in groups.items():
        fs.sort(key=lambda f: f["properties"]["SEQNUM"])
        cur = []
        last = None
        for f in fs:
            coords = f["geometry"]["coordinates"]
            pts = []
            for lon, lat in coords:
                if last is not None:
                    lon = unwrap(lon, last)
                pts.append((lon, lat))
                last = lon
            if cur and pts:
                # 与上一段端点不连续则断开
                if abs(pts[0][0] - cur[-1][0]) > 0.45 or abs(pts[0][1] - cur[-1][1]) > 0.45:
                    lines.append(cur)
                    cur = []
            if not cur:
                cur = list(pts)
            else:
                cur.extend(pts[1:])
            last = cur[-1][0]
        if cur:
            lines.append(cur)
    return [ln for ln in lines if len(ln) >= 2]


def rdp(points, tol):
    if len(points) < 3:
        return points
    # 以经纬度近似平面距离，按纬度修正经度权重
    lat0 = sum(p[1] for p in points) / len(points)
    kx = max(math.cos(math.radians(lat0)), 0.1)

    def dist(p, a, b):
        px, py = p[0] * kx, p[1]
        ax, ay = a[0] * kx, a[1]
        bx, by = b[0] * kx, b[1]
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0:
            return math.hypot(px - ax, py - ay)
        t = ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        maxd, idx = 0.0, -1
        for k in range(i + 1, j):
            d = dist(points[k], points[i], points[j])
            if d > maxd:
                maxd, idx = d, k
        if maxd > tol and idx > 0:
            keep[idx] = True
            stack.append((i, idx))
            stack.append((idx, j))
    return [p for p, k in zip(points, keep) if k]


def length_km(points):
    total = 0.0
    for a, b in zip(points, points[1:]):
        latm = math.radians((a[1] + b[1]) / 2.0)
        dx = (b[0] - a[0]) * 111.32 * max(math.cos(latm), 0.05)
        dy = (b[1] - a[1]) * 110.57
        total += math.hypot(dx, dy)
    return total


def stitch(lines, max_gap=3.0):
    """把首尾相近的折线接起来，减少圆头端帽造成的串珠感。"""
    lines = [list(l) for l in lines]
    while len(lines) > 1:
        best = None
        for i, a in enumerate(lines):
            for j, b in enumerate(lines):
                if i == j:
                    continue
                for pa, pb, a_end, b_start in (
                    (a[-1], b[0], True, True),
                    (a[-1], b[-1], True, False),
                    (a[0], b[0], False, True),
                    (a[0], b[-1], False, False),
                ):
                    d = math.hypot((pa[0] - pb[0]) * math.cos(math.radians(pa[1])),
                                   pa[1] - pb[1])
                    if d <= max_gap and (best is None or d < best[0]):
                        best = (d, i, j, a_end, b_start)
        if best is None:
            break
        _, i, j, a_end, b_start = best
        a = lines[i] if a_end else list(reversed(lines[i]))
        b = lines[j] if b_start else list(reversed(lines[j]))
        merged = a + b
        rest = [lines[k] for k in range(len(lines)) if k not in (i, j)]
        lines = [merged] + rest
    return lines


def chaikin(points, iterations=2):
    """Chaikin 切角：把折线磨成平滑曲线，缓冲后带边不再有折角。"""
    for _ in range(iterations):
        out = [points[0]]
        for a, b in zip(points, points[1:]):
            out.append((0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]))
            out.append((0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]))
        out.append(points[-1])
        points = out
    return points


def clean(lines, gap):
    out = []
    lines = stitch(lines, gap)
    for ln in lines:
        ln = [(round(lon, 2), round(lat, 2)) for lon, lat in ln]
        # 去掉重复点
        dedup = []
        for p in ln:
            if not dedup or p != dedup[-1]:
                dedup.append(p)
        if len(dedup) < 2 or length_km(dedup) < MIN_LEN_KM:
            continue
        smooth = chaikin(dedup, 2)
        simp = rdp(smooth, 0.35)
        smooth = chaikin(simp, 3)
        simp = rdp(smooth, SIMPLIFY_TOL)
        if len(simp) < 2:
            continue
        out.append([[round(lon, 2), round(lat, 2)] for lon, lat in simp])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()
    feats = load(args.refresh)
    ridges = clean(chain(feats, "OSR"), 6.0)
    rifts = clean(chain(feats, "CRB"), 3.0)
    data = {"source": "PB2002 (Bird 2003), fraxen/tectonicplates", "ridges": ridges, "rifts": rifts}
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print("ridges %d lines, %d points" % (len(ridges), sum(len(l) for l in ridges)))
    print("rifts  %d lines, %d points" % (len(rifts), sum(len(l) for l in rifts)))
    print("size %.1f KB" % (os.path.getsize(OUT) / 1024.0))


if __name__ == "__main__":
    main()
