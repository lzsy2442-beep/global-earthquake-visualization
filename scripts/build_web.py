# -*- coding: utf-8 -*-
"""生成网页版：轻量外壳 HTML + 外置数据文件。

与 build_html*.py 的区别：
- 单文件版把数据内联进 HTML（适合离线分发）；
- 网页版把数据放到 site/data/ 下，首屏只有界面（约 100 KB），
  数据由前端流式读取并显示进度，还能被浏览器长期缓存。

M3 数据按「近 N 年 / 更早历史」切成两段：
- 默认只加载近 N 年（约 1.7 MB），首屏从 8 MB 降到这个量级；
- 更早的历史放在 archive 文件里，页面提供按钮按需加载。

产物：
  site/m5-cluster.html         外壳，数据 /data/eq-m5.json
  site/m5-points.html          外壳，同上（两个页面共用一份数据）
  site/m3-points.html          外壳，数据 /data/m3-recent.bin（+ /data/m3-archive.bin）
  site/data/eq-m5.json         6.85 MB 紧凑 JSON
  site/data/m3-recent.bin      近 N 年原始二进制
  site/data/m3-archive.bin     N 年以前的原始二进制
"""
import argparse
from pathlib import Path
from bisect import bisect_left
import os
import json
import base64
import datetime
import hashlib
from html import escape
import re

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(BASE, "site")
DATA = os.path.join(BASE, "data")
OUTDATA = os.path.join(SITE, "data")
ARCHIVE_STATE = os.path.join(OUTDATA, "archive-state.json")
ASSETS = Path(BASE) / "scripts" / "offline_assets"

RECENT_YEARS = 5          # 默认加载最近多少年
YEAR_MS = 365.2425 * 86400 * 1000
RETENTION_YEARS = 30


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def record_time(rec):
    return int.from_bytes(rec[0:4], "little") + int.from_bytes(rec[4:6], "little") * 4294967296


def retention_cutoff(now=None):
    today = (now or datetime.datetime.now(datetime.UTC)).astimezone(datetime.UTC).date()
    year = today.year - RETENTION_YEARS
    # 闰日向前推 30 年时，使用目标年份二月的最后一天。
    day = min(today.day, 28) if today.month == 2 else today.day
    first = today.replace(year=year, day=day)
    return int(datetime.datetime.combine(first, datetime.time(), datetime.UTC).timestamp() * 1000)


def split_bin(raw, stride, cutoff_ms):
    old, new = [], []
    for off in range(0, len(raw) - stride + 1, stride):
        rec = raw[off:off + stride]
        (new if record_time(rec) >= cutoff_ms else old).append(rec)
    return b"".join(old), b"".join(new)


def render(tpl, data_url, all_points, m3_meta=None, archive_url="", archive_label=""):
    # 在线版内联共用加载器，在第三方地图脚本到达前就能显示和下载。
    if data_url:
        loader = read_text(Path(BASE) / "scripts" / "map_loader.html")
        styles, markup = loader.split("</style>", 1)
        data_file = Path(SITE) / data_url.split("?")[0].lstrip("/")
        tpl = tpl.replace("</head>", styles + "</style>\n</head>")
        tpl = tpl.replace("<!--__MAP_LOADER__-->", markup.replace("__DATA_BYTES__", str(data_file.stat().st_size)))
        # 外部字体和底图样式不应阻塞首屏下载提示。
        tpl = tpl.replace('<link rel="stylesheet" href="https://',
                          """<link rel="stylesheet" media="print" onload="this.media='all'" href="https://""")
    else:
        tpl = tpl.replace("<!--__MAP_LOADER__-->", "")
    html = (tpl.replace("__EQ_DATA__", "null")
               .replace("__ALL_POINTS_MODE__", "true" if all_points else "false")
               .replace('"__DATA_URL__"', '"%s"' % data_url)
               .replace('"__ARCHIVE_URL__"', '"%s"' % archive_url)
               .replace('"__ARCHIVE_LABEL__"', '"%s"' % archive_label))
    if m3_meta is not None:
        html = html.replace("__M3_META__", json.dumps(m3_meta, ensure_ascii=False, separators=(",", ":")))
    for token in ("__EQ_DATA__", "__DATA_URL__", "__ALL_POINTS_MODE__", "__M3_META__",
                  "__ARCHIVE_URL__", "__ARCHIVE_LABEL__", "__DATA_BYTES__", "__MAP_LOADER__"):
        if token in html:
            raise SystemExit("占位符未替换: " + token)
    return html


def file_ver(path):
    """给数据文件打版本号：内容变则 URL 变，绕开浏览器/边缘缓存。"""
    with open(path, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()[:8]


def read_site_baseline():
    """读取仓库已发布的历史数据及其二进制对照表。"""
    m5_rows = json.loads(read_text(os.path.join(OUTDATA, "eq-m5.json")))
    html = read_text(os.path.join(SITE, "m3-points.html"))
    match = re.search(r"^var M3_META = (.+);$", html, re.MULTILINE)
    if not match:
        raise ValueError("M3 页面缺少二进制对照表")
    meta = json.loads(match[1])
    raw = bytearray()
    for name in ("m3-archive.bin", "m3-recent.bin"):
        with open(os.path.join(OUTDATA, name), "rb") as f:
            part = f.read()
        if len(part) % meta["stride"]:
            raise ValueError("M3 文件长度与记录格式不匹配: " + name)
        raw.extend(part)
    if len(raw) != meta["n"] * meta["stride"]:
        raise ValueError("M3 文件记录数与页面不匹配")
    return m5_rows, raw, meta


def inline_json(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")


def offline_template(filename):
    tpl = read_text(Path(BASE) / "scripts" / filename)
    tpl = re.sub(r'<link [^>]*href="https://miaoda\.feishu\.cn[^>]+>', "", tpl)
    tpl = re.sub(r' *<div class="basemap-switch".*?</div>', "", tpl, flags=re.S)
    tpl = tpl.replace("（2026 年为截至 11 月 22 日）", "")
    tpl = tpl.replace("；2026 年数据截至 2026-11-22", "")
    if filename == "page_template_m3.html":
        tpl = tpl.replace("mag ≥ 5.0", "mag ≥ 3.0")
        tpl = tpl.replace("  loadRecent();\n", "")
        tpl = tpl.replace("decodeEq(EQ_PACK) : null", "decodeEq(EQ_PACK).concat(EQ_PACK.recent) : null")
    # 离线版使用 Natural Earth 1:110m 陆地轮廓，保留原有地震带图层。
    start = tpl.index("var TDT_TK")
    end = tpl.index("  sources['seismic-belts']", start)
    land = inline_json(json.loads(read_text(ASSETS / "ne_110m_land.geojson")))
    tpl = tpl[:start] + """
var map;
function buildStyle(){
  var sources = {land:{type:'geojson', attribution:'Natural Earth', data:""" + land + """}};
  var layers = [
    {id:'sea', type:'background', paint:{'background-color':'#cfe5f3'}},
    {id:'land', type:'fill', source:'land', paint:{'fill-color':'#f7f5eb'}},
    {id:'coast', type:'line', source:'land', paint:{'line-color':'#83a5b7','line-width':0.8}}
  ];
""" + tpl[end:]
    if "  loadRecent();\n" in tpl or (filename == "page_template_m3.html" and "concat(EQ_PACK.recent)" not in tpl):
        raise ValueError("离线数据入口与页面模板不匹配")
    return tpl


def embed_assets(html):
    css = read_text(ASSETS / "maplibre-gl.css")
    theme = read_text(Path(SITE) / "assets" / "blue-theme.css")
    html = html.replace('<link rel="stylesheet" href="assets/blue-theme.css">', f"<style>{theme}</style>")
    html = re.sub(r'<link rel="stylesheet" href="https://[^"]+/maplibre-gl.css">', lambda _: f"<style>{css}</style>", html)
    for name in ("maplibre-gl", "echarts"):
        script = read_text(ASSETS / (name + (".js" if name == "maplibre-gl" else ".min.js")))
        script = re.sub(r"(?i)</script", lambda _: r"<\/script", script)
        pattern = rf'<script src="https://[^"]+/{name}\.min\.js"></script>'
        html, count = re.subn(pattern, lambda _: f"<script>{script}</script>", html)
        if count != 1:
            raise ValueError(f"离线依赖未匹配: {name}")
    notices = ("maplibre-gl-LICENSE.txt", "echarts-NOTICE", "echarts-LICENSE")
    licenses = "\n".join(read_text(ASSETS / name) for name in notices)
    body, closing, tail = html.rpartition("</body>")
    return body + f"<pre hidden>{escape(licenses)}</pre>\n" + closing + tail


def refresh_offline_maps():
    write_offline_maps(*read_site_baseline())


def write_offline_maps(m5_rows, raw, meta):
    directory = Path(SITE) / "download"
    directory.mkdir(exist_ok=True)
    for key, last, filename in (
        ("m5", m5_rows[-1][0], "page_template.html"),
        ("m3", record_time(raw[-meta["stride"]:]), "page_template_m3.html"),
    ):
        path = Path(OUTDATA) / f"recent-{key}.json"
        pack = json.loads(read_text(path)) if path.exists() else {"events": [], "updated": last}
        recent = [row for row in pack["events"] if row[0] > last]
        if key == "m3":
            snapshot = dict(meta, b=base64.b64encode(raw).decode("ascii"), recent=recent)
        else:
            snapshot = m5_rows + recent
        tpl = offline_template(filename)
        updated = int(pack["updated"])
        tpl = tpl.replace("</head>", f'<meta name="eqviz-snapshot" content="{updated}">\n</head>')
        tpl = tpl.replace("  initMap();", f"""  document.getElementById('freshText').textContent =
    '离线快照 · ' + fmtFreshTime({updated}) + '（北京时间） · 简化海岸线 · Natural Earth';
  document.getElementById('freshLine').classList.add('on');
  initMap();""")
        tpl = tpl.replace("__EQ_DATA__", inline_json(snapshot)).replace("__M3_META__", "null")
        for mode in (("cluster", "points") if key == "m5" else ("points",)):
            html = render(tpl, "", mode == "points")
            label = "聚类" if mode == "cluster" else "点状"
            html = html.replace("</title>", f" · {label}离线版</title>")
            output = directory / f"eqviz-{key}-{mode}-offline.html"
            output.write_text(embed_assets(html), encoding="utf-8", newline="\n")


def write_site(m5_rows, raw, meta, *, cutoff_ms=None):
    if cutoff_ms is None:
        cutoff_ms = retention_cutoff()
    stride = meta["stride"]
    first_m5 = bisect_left(m5_rows, cutoff_ms, key=lambda row: row[0])
    first_m3 = bisect_left(
        range(0, len(raw), stride), cutoff_ms,
        key=lambda offset: record_time(raw[offset:offset + stride]),
    )
    m5_rows = m5_rows[first_m5:]
    raw = raw[first_m3 * stride:]
    if not m5_rows or not raw:
        raise ValueError("保留期内的数据不能为空")
    if first_m5 or first_m3:
        print(f"移除超过 30 年的记录：M5 {first_m5} 条，M3 {first_m3} 条")
    os.makedirs(OUTDATA, exist_ok=True)

    tpl_m5 = read_text(os.path.join(BASE, "scripts", "page_template.html"))
    tpl_m3 = read_text(os.path.join(BASE, "scripts", "page_template_m3.html"))

    m5_text = json.dumps(m5_rows, ensure_ascii=False, separators=(",", ":"))
    n_m5 = len(m5_rows)
    m5_max = m5_rows[-1][0]
    m5_min = m5_rows[0][0]
    max_mag = max(r[4] for r in m5_rows)
    m7 = sum(1 for r in m5_rows if r[4] >= 7)
    with open(os.path.join(OUTDATA, "eq-m5.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(m5_text)

    # M3 按时间切成「近 N 年 / 更早」
    n_all = len(raw) // stride
    max_t = record_time(raw[(n_all - 1) * stride:(n_all - 1) * stride + stride])
    min_t = record_time(raw[0:stride])
    cutoff_ms = max_t - RECENT_YEARS * YEAR_MS

    older, recent = split_bin(raw, stride, cutoff_ms)
    with open(os.path.join(OUTDATA, "m3-recent.bin"), "wb") as f:
        f.write(recent)
    with open(os.path.join(OUTDATA, "m3-archive.bin"), "wb") as f:
        f.write(older)

    # 旧的整包文件已不再使用
    stale = os.path.join(OUTDATA, "m3-pack.bin")
    if os.path.exists(stale):
        os.remove(stale)

    n_recent = len(recent) // stride
    n_old = len(older) // stride
    year_recent = datetime.datetime.fromtimestamp(cutoff_ms / 1000, datetime.UTC).year
    year_min = datetime.datetime.fromtimestamp(min_t / 1000, datetime.UTC).year
    label = ""
    if older:
        year_old_max = datetime.datetime.fromtimestamp(record_time(older[-stride:]) / 1000, datetime.UTC).year
        label = "加载 %d–%d 历史记录（约 %.1f MB）" % (year_min, year_old_max, len(older) / 1048576.0)

    meta = {**meta, "n": n_all, "archiveBytes": len(older)}

    # 首页统计基线：首页只拉这个小文件 + 两个 recent，就能算出最新总数
    stats = {
        "m5": {"n": n_m5, "max": m5_max, "min": m5_min},
        "m3": {"n": n_all, "max": max_t, "min": min_t},
        "maxMag": max_mag,
        "m7": m7,
    }
    with open(os.path.join(OUTDATA, "stats.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(stats, f, ensure_ascii=False, separators=(",", ":"))

    # 数据 URL 带内容指纹：格式或内容一变就换 URL，避免旧缓存被新页面按新格式解析
    m5_url = "/data/eq-m5.json?v=" + file_ver(os.path.join(OUTDATA, "eq-m5.json"))
    recent_url = "/data/m3-recent.bin?v=" + file_ver(os.path.join(OUTDATA, "m3-recent.bin"))
    archive_url = ""
    if older:
        archive_url = "/data/m3-archive.bin?v=" + file_ver(os.path.join(OUTDATA, "m3-archive.bin"))

    jobs = [
        ("m5-cluster.html", tpl_m5, m5_url, False, None, "", ""),
        ("m5-points.html", tpl_m5, m5_url, True, None, "", ""),
        ("m3-points.html", tpl_m3, recent_url, True, meta, archive_url, label),
    ]
    for name, tpl, url, all_points, m3_meta, arc_url, arc_label in jobs:
        html = render(tpl, url, all_points, m3_meta, arc_url, arc_label)
        path = os.path.join(SITE, name)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(html)
        print("%-18s %7.1f KB" % (name, os.path.getsize(path) / 1024.0))

    write_offline_maps(m5_rows, raw, meta)
    print("%-18s %7.1f MB  (%d 条)" % ("data/eq-m5.json", os.path.getsize(os.path.join(OUTDATA, "eq-m5.json")) / 1048576.0, n_m5))
    print("%-18s %7.1f MB  (%d 条，%d 年起)" % ("data/m3-recent.bin", len(recent) / 1048576.0, n_recent, year_recent))
    print("%-18s %7.1f MB  (%d 条)" % ("data/m3-archive.bin", len(older) / 1048576.0, n_old))
    print("按钮文案: " + label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--from-source", action="store_true", help="从本机全量源数据重建网页版")
    mode.add_argument("--prune", action="store_true", help="仅在发布的基线含过期数据时重建")
    args = parser.parse_args()
    if args.prune:
        cutoff_ms = retention_cutoff()
        stats = json.loads(read_text(os.path.join(OUTDATA, "stats.json")))
        if min(stats[key]["min"] for key in ("m3", "m5")) < cutoff_ms:
            write_site(*read_site_baseline(), cutoff_ms=cutoff_ms)
        return
    archived = os.path.exists(ARCHIVE_STATE)
    if archived and not args.from_source:
        # 模板重建沿用已归档基线，避免用本机旧原始数据覆盖线上历史。
        write_site(*read_site_baseline())
        return
    m5_text = read_text(os.path.join(DATA, "earthquakes_1995_2026.json"))
    m5_rows = json.loads(m5_text)
    pack = json.loads(read_text(os.path.join(DATA, "m3_pack.json")))
    raw = base64.b64decode(pack.pop("b"))
    if archived:
        # 截止时间也覆盖了没有事件的时段，比较两份数据的实际末条记录。
        site_m5, site_m3, site_meta = read_site_baseline()
        if (m5_rows[-1][0] < site_m5[-1][0]
                or record_time(raw[-pack["stride"]:]) < record_time(site_m3[-site_meta["stride"]:])):
            parser.error("本机源数据早于已归档基线，请先补齐源数据")
    write_site(m5_rows, raw, pack)


if __name__ == "__main__":
    main()
