# -*- coding: utf-8 -*-
"""将 USGS 已过缓冲期的记录增量归档到网页版历史数据。"""
import json
import os
import struct
import time

import build_web
from fetch_recent import QUERY_LIMIT, TARGETS, merge, query, to_rows

DAY_MS = 86400000
ARCHIVE_INTERVAL = 7 * DAY_MS
RECENT_BUFFER = 2 * DAY_MS
M3_RECORD = struct.Struct("<IHiihBBH")


def fetch_rows(target, start, end):
    rows = []
    while start <= end:
        stop = min(end, start + ARCHIVE_INTERVAL - 1)
        geo = query(target["minmag"], start, stop)
        if len(geo["features"]) >= QUERY_LIMIT:
            raise ValueError("历史查询达到 USGS 上限，归档进度未更新")
        batch = to_rows(geo, target["minmag"], target["region_level"])
        rows.extend(row for row in batch if start <= row[0] <= stop)
        start = stop + 1
    return merge([], rows, 0)


def append_m3(raw, meta, rows):
    mag_types = {name: i for i, name in enumerate(meta["mt"])}
    regions = {entry[0]: i for i, entry in enumerate(meta["rt"])}
    # 只在表尾增补编号，已归档二进制中的索引保持有效。
    for t, lat, lon, depth, mag, mag_type, en, zh in rows:
        if mag_type not in mag_types:
            mag_types[mag_type] = len(meta["mt"])
            meta["mt"].append(mag_type)
        if en not in regions:
            regions[en] = len(meta["rt"])
            meta["rt"].append([en, zh])
        depth_code = -32768 if depth is None else max(-32767, min(32767, round(depth * 10)))
        raw.extend(M3_RECORD.pack(
            t & 0xffffffff, t >> 32, round(lat * 10000), round(lon * 10000),
            depth_code, min(255, round(mag * 10) - 30), mag_types[mag_type], regions[en],
        ))


def archive(now_ms):
    state_path = build_web.ARCHIVE_STATE
    previous = None
    if os.path.exists(state_path):
        previous = json.loads(build_web.read_text(state_path))["through"]
    through = now_ms - RECENT_BUFFER
    if previous is not None and through - previous < ARCHIVE_INTERVAL:
        print("距离上次归档不足 7 天，跳过历史更新")
        return

    m5, raw, meta = build_web.read_site_baseline()
    if meta["stride"] != M3_RECORD.size:
        raise ValueError("M3 归档格式已变更，请同步更新编码")
    baseline_ends = {"m5": m5[-1][0], "m3": build_web.record_time(raw[-M3_RECORD.size:])}
    additions = {}
    for target in TARGETS:
        key = target["key"]
        start = max(baseline_ends[key], previous or 0) + 1
        if through < baseline_ends[key]:
            raise ValueError("归档截止时间早于现有基线")
        additions[key] = fetch_rows(target, start, through)

    m5.extend(additions["m5"])
    append_m3(raw, meta, additions["m3"])
    if any(additions.values()):
        build_web.write_site(m5, raw, meta)
    with open(state_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump({"through": through}, f, separators=(",", ":"))
        f.write("\n")
    print("历史归档新增 M5 %d 条、M3 %d 条" % (len(additions["m5"]), len(additions["m3"])))


if __name__ == "__main__":
    archive(int(time.time() * 1000))
