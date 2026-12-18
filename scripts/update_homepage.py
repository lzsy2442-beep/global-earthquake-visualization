"""将同批发布的地震数据汇总到首页，首屏无需另外下载两份增量文件。"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from build_web import refresh_offline_maps

SITE = Path(__file__).resolve().parents[1] / "site"
DATA = SITE / "data"


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def main():
    refresh_offline_maps()
    stats = read("stats.json")
    start = min(stats[k]["min"] for k in ("m3", "m5"))
    end = max(stats[k]["max"] for k in ("m3", "m5"))
    max_mag, m7 = stats["maxMag"], stats["m7"]
    values = {}
    sync_times = []
    for key in ("m3", "m5"):
        pack = read(f"recent-{key}.json")
        sync_times.append(pack["updated"])
        # 与地图相同，每套数据仅计入晚于其历史基线的记录。
        rows = [e for e in pack["events"] if e[0] > stats[key]["max"]]
        values[key] = f'{stats[key]["n"] + len(rows):,}'
        for row in rows:
            end = max(end, row[0])
            if key == "m5":
                max_mag = max(max_mag, row[4])
                m7 += row[4] >= 7

    first = datetime.fromtimestamp(start / 1000, timezone.utc).date()
    last = datetime.fromtimestamp(end / 1000, timezone.utc).date()
    span_years = f"{(last - first).days / 365.2425:.1f}".removesuffix(".0")
    beijing = timezone(timedelta(hours=8))
    values.update(
        maxmag=f"{max_mag:.1f}", m7=f"{m7:,}",
        span=f"{span_years}年",
        range=f"{first} 至 {last}",
        synced=datetime.fromtimestamp(max(sync_times) / 1000, beijing).strftime("%Y-%m-%d %H:%M"),
    )
    for key, path in (("size3", DATA / "m3-recent.bin"), ("size5", DATA / "eq-m5.json"),
                      ("offline", SITE / "download/eqviz-m5-cluster-offline.html"),
                      ("offline5points", SITE / "download/eqviz-m5-points-offline.html"),
                      ("offline3points", SITE / "download/eqviz-m3-points-offline.html")):
        values[key] = f"{path.stat().st_size / 1048576:.2f}"

    page = SITE / "index.html"
    html = page.read_text(encoding="utf-8")
    for key, value in values.items():
        pattern = rf'(<(?:span|b) data-stat="{key}">)[^<]*(</(?:span|b)>)'
        html, count = re.subn(pattern, lambda m: m[1] + value + m[2], html)
        if not count:
            raise ValueError(f"首页缺少统计字段 {key}")
    html = re.sub(r'"temporalCoverage": "[^"]+"', f'"temporalCoverage": "{first}/{last}"', html)
    page.write_text(html, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
