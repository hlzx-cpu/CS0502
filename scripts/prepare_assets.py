import argparse
import csv
import hashlib
import io
import json
import math
import os
import tempfile
from pathlib import Path

from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = {"photo": "照片", "comic": "漫画", "poster": "海报", "chart": "统计图"}
IDS = [f"{category}_{n:02}" for category in CATEGORIES for n in range(1, 5)]
LOCKED = [key for key in IDS if key.endswith(("01", "02"))]
PAPER, INK, MUTED = "#FAF9F5", "#192D38", "#455B62"
COLORS = ["#187B76", "#DD8255", "#4B7097", "#9A7860", "#849963"]


def image_path(root, key):
    return root / "assets/images" / key.split("_")[0] / f"{key}.png"


def chinese_font():
    for family in ["Microsoft YaHei", "Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC", "SimHei", "WenQuanYi Zen Hei"]:
        try:
            path = font_manager.findfont(family, fallback_to_default=False)
        except ValueError:
            continue
        return path
    raise ValueError("请安装支持中文的微软雅黑或思源黑体后重试。")


def draw_chart(key, target):
    font = font_manager.FontProperties(fname=chinese_font())
    fig = Figure(figsize=(1024 / 300, 1024 / 300), dpi=300, facecolor=PAPER)
    FigureCanvasAgg(fig)
    def title(x, y, content, size, **kwargs):
        fig.text(x, y, content, fontsize=size, fontproperties=font, color=INK, **kwargs)
    chart3 = key == "chart_03"
    title(.073, .88, "学生课余时间分配" if chart3 else "多学科课程评分", 13.0)
    title(.075, .821, "五类活动占个人每周课余时间的比例" if chart3 else "六门课程综合评分，满分 100 分", 6.1)
    fig.add_artist(Line2D([.075, .925], [.785, .785], transform=fig.transFigure, color="#BCCAC5", lw=.38))
    if chart3:
        ax = fig.add_axes([.055, .205, .89, .53])
        values = [32, 24, 18, 16, 10]
        labels = ["自主学习", "运动健身", "社交活动", "文艺娱乐", "志愿服务"]
        wedges, _ = ax.pie(values, startangle=90, counterclock=False, colors=COLORS,
                           wedgeprops={"width": .34, "edgecolor": PAPER, "linewidth": 1.2})
        # 引导线分别定位到扇区与外侧文字，方便逐轮核对类别与数字。
        for w, label, val in zip(wedges, labels, values):
            theta = math.radians((w.theta1 + w.theta2) / 2)
            x, y = math.cos(theta), math.sin(theta)
            sign = 1 if x >= 0 else -1
            ax.plot([x*.98, x*1.10, sign*1.14], [y*.98, y*1.10, y*1.10], color=MUTED, lw=.43)
            ax.text(sign*1.18, y*1.10, f"{label}\n{val}%", va="center",
                    ha="left" if sign == 1 else "right", fontproperties=font,
                    fontsize=5.65, color=INK, linespacing=1.25)
        ax.text(0, .07, "100%", ha="center", va="center", fontsize=10, color=INK, fontfamily="DejaVu Sans")
        ax.text(0, -.20, "课余时间", ha="center", va="center", fontsize=5.4, color=MUTED, fontproperties=font)
        ax.set(xlim=(-1.83, 1.83), ylim=(-1.22, 1.22), aspect="equal")
    else:
        ax = fig.add_axes([.245, .239, .64, .42], facecolor=PAPER)
        subjects = ["计算机科学", "工程设计", "大学数学", "中国文学", "大学英语", "大学物理"]
        values = [94.0, 91.5, 89.0, 87.5, 85.0, 81.0]
        mean = sum(values)/len(values)
        ax.barh(range(len(values)), values, height=.49, color=["#187B76"]*3+["#6D8C9C"]*3, zorder=2)
        ax.axvline(mean, color="#9C432E", ls=(0,(2,2)), lw=.8, zorder=3)
        ax.text(mean, 1.07, f"均值 {mean:.1f}", transform=ax.get_xaxis_transform(),
                ha="center", va="bottom", fontsize=5.4, fontproperties=font, color="#933E2C")
        for y, val in enumerate(values):
            ax.text(val-1.5 if val < mean else val+1.2, y, f"{val:.1f}", va="center",
                    ha="right" if val < mean else "left", fontsize=4.9,
                    color="white" if val < mean else INK, zorder=4)
        ax.set(xlim=(0,103), ylim=(len(subjects)-.5,-.5), xticks=[0,25,50,75,100], yticks=range(len(subjects)))
        ax.set_yticklabels(subjects, fontproperties=font, fontsize=5.2, color=INK)
        ax.tick_params(axis="y", length=0, pad=4)
        ax.tick_params(axis="x", length=0, labelsize=4.4, pad=3, colors=MUTED)
        ax.grid(axis="x", color="#D1DAD6", lw=.45)
        for spine in ax.spines.values():
            spine.set_visible(False)
    title(.075, .106, "示例数据", 5.6)
    title(.075, .060, "CS0502  ·  图像传递实验测试素材", 4.8)
    fig.savefig(target, format="png", dpi=300, facecolor=PAPER, metadata={"Software": "CS0502 / Matplotlib"})


def normalized_image(source, target):
    with Image.open(source) as original:
        if getattr(original, "is_animated", False):
            raise ValueError(f"需指定单幅静态图片：{source}")
        oriented = ImageOps.exif_transpose(original)
        mode = "RGBA" if "A" in oriented.getbands() or "transparency" in oriented.info else "RGB"
        im = oriented.convert(mode)
        im.thumbnail((1536, 1536), Image.Resampling.LANCZOS)
        if min(im.size) < 512:
            raise ValueError(f"按比例处理后最短边不足 512，请更换原文件：{source}")
        im.save(target, format="PNG")


def prepare_chart(key, local, stage, known_hashes):
    # 已验证的本地文件跨字体版本复用，保留交给实验组的 PNG 字节。
    if key in known_hashes:
        if not local.exists() or digest(local) != known_hashes[key]:
            raise ValueError(f"已生成的统计图校验值不符：{key}")
        return local
    draw_chart(key, stage)
    if local.exists() and digest(local) != digest(stage):
        raise ValueError(f"同名统计图与新生成版本不同，请核对来源：{local}")
    return stage


def verify_png(path):
    with Image.open(path) as im:
        if im.format != "PNG":
            raise ValueError(f"文件格式应为 PNG：{path}")
        im.load()
        if path.stem in IDS and path.stem not in LOCKED:
            if min(im.size) < 512 or max(im.size) > 1536:
                raise ValueError(f"{path.name} 的交付尺寸应在 512 至 1536 像素范围内。")
            if path.stem.startswith("chart_"):
                dpi = im.info.get("dpi", (0, 0))
                if im.size != (1024, 1024) or any(abs(x-300) > .01 for x in dpi):
                    raise ValueError(f"{path.name} 需要 1024×1024 像素、300 DPI。")
        return im.size


def overview(root, target):
    font = chinese_font()
    sheet = Image.new("RGB", (1840, 1500), PAPER)
    pen = ImageDraw.Draw(sheet)
    row_font = ImageFont.truetype(font, 30)
    id_font = ImageFont.truetype(font, 23)
    for i, key in enumerate(IDS):
        row, col = divmod(i, 4)
        x, y = 166 + col*410, 24 + row*368
        if col == 0:
            pen.rectangle([36, y+130, 43, y+178], fill=COLORS[row])
            pen.text((54, y+136), CATEGORIES[key.split("_")[0]], font=row_font, fill=INK)
        pen.rectangle([x, y, x+385, y+294], fill="white", outline="#CED9D5", width=2)
        with Image.open(image_path(root, key)) as im:
            tile = ImageOps.contain(im.convert("RGBA"), (375,284), Image.Resampling.LANCZOS)
            sheet.paste(tile, (x+(386-tile.width)//2, y+(295-tile.height)//2), tile)
        pen.text((x+193,y+303), key, font=id_font, anchor="mt", fill=INK)
    sheet.save(target, format="PNG", dpi=(300,300))


HEADERS = {
    "sample_id": ("sample_id", "id", "编号", "样本编号"),
    "category": ("category", "类别", "分类"),
    "original_filename": ("original_filename", "original_file", "source_filename", "原始文件名", "原文件名"),
    "width": ("width", "width_px", "宽度"),
    "height": ("height", "height_px", "高度"),
    "resolution": ("resolution", "dimensions", "size", "分辨率", "像素尺寸"),
    "relative_path": ("relative_path", "path", "file_path", "asset_path", "相对路径"),
    "source_type": ("source_type", "来源类型"),
    "author": ("author", "author_or_tool", "creator_or_tool", "creator", "作者或工具", "作者"),
    "license": ("license", "license_or_permission", "authorization", "授权"),
    "source_url": ("source_url", "source_link", "url", "来源链接"),
    "notes": ("notes", "note", "remarks", "备注")
}


def load_manifest(path):
    raw = path.read_bytes()
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    fields = reader.fieldnames or []
    columns = {name: next((col for col in fields if col.strip().lower() in aliases), None)
               for name, aliases in HEADERS.items()}
    if not columns["sample_id"] or not columns["relative_path"] or len(set(fields)) != len(fields):
        raise ValueError(f"清单需要唯一表头及可识别的编号和路径列：{fields}")
    rows = {}
    for row in reader:
        key = row[columns["sample_id"]]
        if key not in IDS or key in rows or None in row or None in row.values():
            raise ValueError(f"清单样本或列数异常：{key}")
        rows[key] = row
    if set(LOCKED) - rows.keys():
        raise ValueError(f"原清单缺少锁定记录：{sorted(set(LOCKED)-rows.keys())}")
    return raw, fields, columns, rows


def audit_row(root, key, row, cols):
    path = image_path(root, key)
    width, height = verify_png(path)
    declared = row[cols["relative_path"]].replace("\\", "/")
    if (root / declared).resolve() != path.resolve():
        raise ValueError(f"{key} 的清单路径与正式图片路径不一致：{declared}")
    if cols["category"] and row[cols["category"]] not in (key.split("_")[0], CATEGORIES[key.split("_")[0]]):
        raise ValueError(f"{key} 的分类与清单不一致。")
    for name, number in [("width", width), ("height", height)]:
        if cols[name] and int(row[cols[name]]) != number:
            raise ValueError(f"{key} 的 {name} 与文件不一致。")
    if cols["resolution"]:
        actual = row[cols["resolution"]].lower().replace("×","x").replace(" ","")
        if actual != f"{width}x{height}":
            raise ValueError(f"{key} 的分辨率与文件不一致。")


def read_sources(mapping):
    if not mapping:
        return {}
    sources = json.loads(mapping.read_text(encoding="utf-8-sig"))
    allowed = set(IDS) - set(LOCKED) - {"chart_03", "chart_04"}
    if not isinstance(sources, dict) or set(sources) - allowed:
        raise ValueError("素材映射只接受 photo、comic、poster 类别的 03 和 04 号。")
    for key, info in sources.items():
        if not isinstance(info, dict) or not info.get("file"):
            raise ValueError(f"{key} 需要 file 字段，请使用相对于映射文件的路径。")
        info["file"] = (mapping.parent / info["file"]).resolve()
    return sources


def manifest_row(root, key, png, fields, columns, info):
    category = key.split("_")[0]
    width, height = verify_png(png)
    values = dict(info)
    values.update(sample_id=key, category=category, width=width, height=height,
                  resolution=f"{width}×{height}", original_filename=Path(info["file"]).name,
                  relative_path=image_path(root,key).relative_to(root).as_posix())
    # 新记录保留原表头及其顺序，尚待本人核实的来源字段显式标示。
    result = {f: info.get(f, "待确认") for f in fields}
    for name, col in columns.items():
        if col:
            result[col] = values.get(name, info.get(col, "待确认"))
    return result


def merged_bytes(raw, fields, additions):
    eol = "\r\n" if b"\r\n" in raw else "\n"
    extra = io.StringIO(newline="")
    writer = csv.DictWriter(extra, fieldnames=fields, lineterminator=eol)
    writer.writerows(additions)
    sep = b"" if raw.endswith((b"\n", b"\r")) else eol.encode()
    return raw + sep + extra.getvalue().encode("utf8")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root, sources):
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    manifest = assets / "image_manifest.csv"
    baseline_path = assets / ".role5_locked_sha256.json"
    chart_hashes_path = assets / ".role5_chart_sha256.json"
    lock = assets / ".role5_prepare.lock"
    # 串行合并清单，所有待写图片先在同一文件系统内暂存。
    with lock.open("x"):
        pass
    try:
        chart_hashes = (json.loads(chart_hashes_path.read_text(encoding="utf8"))
                        if chart_hashes_path.exists() else {})
        missing_locked = [key for key in LOCKED if not image_path(root,key).exists()]
        ready = manifest.is_file() and not missing_locked
        if ready:
            raw, fields, cols, rows = load_manifest(manifest)
            for key, row in rows.items():
                audit_row(root, key, row, cols)
            baseline = {key: digest(image_path(root,key)) for key in LOCKED}
            if baseline_path.exists() and json.loads(baseline_path.read_text(encoding="utf8")) != baseline:
                raise ValueError("锁定图片与首次验收的 SHA-256 不符。")
            if not baseline_path.exists():
                baseline_path.write_text(json.dumps(baseline, indent=2)+"\n", encoding="utf8")
        else:
            rows = {}
        with tempfile.TemporaryDirectory(dir=assets) as temp:
            stage = Path(temp)
            additions, pending = [], []
            for key in [k for k in IDS if k in sources or k in ("chart_03","chart_04")]:
                dest = image_path(root,key)
                item = stage / dest.name
                if key.startswith("chart"):
                    info = {"file":dest.name, "source_type":"程序生成", "author":"Matplotlib",
                            "license":"项目组自制，供本课程实验和汇报使用", "source_url":"不适用（本地生成）",
                            "notes":"示例数据，用于图像传递实验。"}
                    if key in rows and key not in chart_hashes:
                        continue
                    item = prepare_chart(key, dest, item, chart_hashes)
                    chart_hashes[key] = digest(item)
                else:
                    info = sources[key]
                    normalized_image(info["file"], item)
                verify_png(item)
                if item != dest and dest.exists() and digest(dest) != digest(item):
                    raise ValueError(f"已有同名文件内容不同，请核对两份素材：{dest}")
                if not dest.exists():
                    pending.append((item,dest))
                if ready and key not in rows:
                    additions.append(manifest_row(root, key, item, fields, cols, info))
            for item, dest in pending:
                dest.parent.mkdir(parents=True, exist_ok=True)
                content = item.read_bytes()
                with dest.open("xb") as handle:
                    handle.write(content)
            if chart_hashes:
                record = stage / "charts.json"
                record.write_text(json.dumps(chart_hashes, indent=2)+"\n", encoding="utf8")
                os.replace(record, chart_hashes_path)
            if ready:
                if any(digest(image_path(root,k)) != baseline[k] for k in LOCKED) or manifest.read_bytes() != raw:
                    raise ValueError("准备期间锁定图片或清单出现变更，请重新核对。")
                if additions:
                    next_manifest = stage / "manifest.csv"
                    next_manifest.write_bytes(merged_bytes(raw, fields, additions))
                    _, _, new_cols, new_rows = load_manifest(next_manifest)
                    for key,row in new_rows.items():
                        audit_row(root,key,row,new_cols)
                    os.replace(next_manifest,manifest)
                    rows = new_rows
                missing = [k for k in IDS if k not in rows]
                print(f"锁定图片 SHA-256 一致，清单已核验 {len(rows)}/16 条。")
                if not missing:
                    grid = root / "outputs/figures/fig0_dataset_overview_grid.png"
                    grid.parent.mkdir(parents=True,exist_ok=True)
                    overview(root, stage/"grid.png")
                    os.replace(stage/"grid.png",grid)
            else:
                missing = [k for k in IDS if not image_path(root,k).exists()]
                print("等待首批八张锁定图片及其清单，清单合并待完成。")
            print("图片或清单待补：" + ("、".join(missing) if missing else "无"))
    finally:
        lock.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="保留首批锁定素材，合并第二批样本并生成总览。")
    parser.add_argument("--root", type=Path, default=ROOT, help="项目根目录")
    parser.add_argument("--mapping", type=Path, help="确认的素材映射 JSON，以 sample_id 为键，file 路径相对于 JSON")
    args = parser.parse_args()
    prepare(args.root.resolve(), read_sources(args.mapping))
