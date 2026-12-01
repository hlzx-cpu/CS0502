import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
BASE, SHORT, TERRA, FLUX, VIDEO = (
    "exp1_baseline",
    "exp2_short_prompt",
    "exp3a_vlm_terra",
    "exp3b_t2i_flux",
    "exp4_video",
)
TYPES = {"photo": "照片", "comic": "漫画", "poster": "海报", "chart": "统计图"}
ROLES = [
    "静态图像管线与提示词对照",
    "同级模型、动作视频与失真归因",
    "向量量化与报告统稿",
    "像素量化、光流与演示面板",
    "测试图集、汇报设计与课堂互动",
]
NAVY, TEAL, CORAL, PAPER = "1B2A4A", "2A9D8F", "E05A47", "F8F9FA"
INK, MUTED, LINE, PALE = "263950", "4B6070", "CAD6DA", "EAF1F1"
FONT = "Microsoft YaHei"
FIELDS = set(
    "exp_id sample_id category modality round describer generator prompt_mode system_prompt description "
    "media_file elapsed_describer_sec elapsed_generator_sec created_at".split()
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_csv(path):
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def label_path(path):
    return path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT) else str(path)


def image_size(path):
    with Image.open(path) as im:
        im.load()
        if path.suffix.lower() == ".png" and im.format != "PNG":
            raise ValueError("文件内容不是 PNG")
        return im.size


def valid_series(directory, exp, modality):
    name = directory.name
    if modality == "image" and not re.fullmatch("(photo|comic|poster|chart)_0[1-4]", name):
        raise ValueError("样本编号不符")
    if modality == "video" and not re.fullmatch("action_0[1-4]_[a-z]+", name):
        raise ValueError("视频编号不符")
    snapshot = None
    if exp in (BASE, SHORT):
        snapshot = read_json(directory.parent / "experiment_config.json")
        if not isinstance(snapshot, dict) or not snapshot.get("prompt_mode"):
            raise ValueError("缺少实验配置快照中的提示词模式")
    paths = []
    filename = "image.png" if modality == "image" else "video.mp4"
    for rnd in range(6 if modality == "image" else 4):
        folder = directory / f"round_{rnd:02d}"
        meta = read_json(folder / "metadata.json")
        if not isinstance(meta, dict) or not FIELDS.issubset(meta):
            raise ValueError(f"{folder.name} 元数据字段不完整")
        expected = {
            "exp_id": exp,
            "sample_id": name,
            "round": rnd,
            "modality": modality,
            "media_file": filename,
            "category": name.split("_")[0] if modality == "image" else "action_video",
        }
        if snapshot:
            expected.update({k: snapshot[k] for k in ("prompt_mode", "system_prompt")})
            if rnd:
                expected.update({k: snapshot[k] for k in ("describer", "generator")})
        if any(meta[k] != v for k, v in expected.items()):
            raise ValueError(f"{folder.name} 归档标识与来源不符")
        if rnd:
            description = (folder / "description.txt").read_text(encoding="utf-8-sig").strip()
            if not description or description != str(meta["description"]).strip():
                raise ValueError(f"{folder.name} 描述与元数据不符")
        media = folder / filename
        if modality == "image":
            image_size(media)
        elif not media.is_file() or media.stat().st_size == 0:
            raise ValueError(f"{folder.name} 视频缺失")
        paths.append(media)
    return paths


def style_run(run, size, color, bold=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    east = OxmlElement("a:ea")
    east.set("typeface", FONT)
    run._r.get_or_add_rPr().append(east)


def write(shape, message, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT):
    frame = shape.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    for index, line in enumerate(message.split("\n")):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.alignment = align
        p.space_after = Pt(0)
        p.space_before = Pt(0)
        r = p.add_run()
        r.text = line
        style_run(r, size, color, bold)
    return shape


def text(slide, x, y, w, h, msg, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT):
    return write(slide.shapes.add_textbox(*map(Inches, (x, y, w, h))), msg, size, color, bold, align)


def box(slide, x, y, w, h, fill, edge=None):
    sh = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *map(Inches, (x, y, w, h)))
    sh.fill.solid()
    sh.fill.fore_color.rgb = RGBColor.from_string(fill)
    if edge:
        sh.line.color.rgb = RGBColor.from_string(edge)
    else:
        sh.line.fill.background()
    return sh


def table(slide, x, y, widths, h, rows, size=15):
    obj = slide.shapes.add_table(len(rows), len(widths), *map(Inches, (x, y, sum(widths), h)))
    tab = obj.table
    for col, width in zip(tab.columns, widths):
        col.width = Inches(width)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            cell = tab.cell(i, j)
            cell.margin_left, cell.margin_right = Inches(0.1), Inches(0.05)
            cell.margin_top = cell.margin_bottom = 0
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(NAVY if i == 0 else ("FFFFFF" if i % 2 else PALE))
            write(cell, str(val), size, "FFFFFF" if i == 0 else INK, i == 0)
            cell.text_frame.margin_left = Inches(0.1)
    return obj


def place(slide, path, area):
    x, y, w, h = area
    iw, ih = image_size(path)
    scale = min(w / iw, h / ih)
    width, height = iw * scale, ih * scale
    slide.shapes.add_picture(str(path), *map(Inches, (x + (w - width) / 2, y + (h - height) / 2, width, height)))


def placeholder(slide, area, label, compact=False):
    x, y, w, h = area
    box(slide, x, y, w, h, PALE, LINE)
    if compact:
        msg = label
    else:
        msg = label + "\n待交接"
    text(slide, x + 0.06, y + 0.02, w - 0.12, h - 0.04, msg, 14 if w < 3 else 17, MUTED, align=PP_ALIGN.CENTER)


class Deck:
    def __init__(self, args):
        self.prs = Presentation()
        self.prs.slide_width = 12192000
        self.prs.slide_height = 6858000
        self.args = args
        self.formal = args.runs_dir is not None
        self.out = (args.outputs_dir or ROOT / "outputs").resolve()
        self.runs = (args.runs_dir or ROOT / "runs").resolve()
        self.details = read_json(args.details) if args.details else {}
        self.refs = defaultdict(list)
        self.gaps = defaultdict(list)
        self.invalid = []
        self.titles = []
        self.series = {}
        if self.formal:
            for exp in (BASE, SHORT, TERRA, FLUX, VIDEO):
                for folder in sorted((self.runs / exp).glob("*")):
                    if not folder.is_dir() or folder.name.startswith("."):
                        continue
                    try:
                        self.series[exp, folder.name] = valid_series(
                            folder, exp, "video" if exp == VIDEO else "image"
                        )
                    except (OSError, ValueError, KeyError, TypeError) as exc:
                        self.invalid.append(f"{label_path(folder)} — {exc}")
        self.page = 0

    def slide(self, title, sub="", dark=False):
        self.page += 1
        self.titles.append(title)
        slide = self.prs.slides.add_slide(self.prs.slide_layouts[5])
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = RGBColor.from_string(NAVY if dark else PAPER)
        heading = slide.shapes.title
        heading.left, heading.top = Inches(0.62), Inches(1.85 if dark else 0.34)
        heading.width, heading.height = Inches(12.08), Inches(1.15 if dark else 0.67)
        write(heading, title, 48 if dark else 32, PAPER if dark else NAVY, True)
        if sub:
            text(
                slide,
                0.64,
                3.12 if dark else 1.12,
                12.0,
                0.68 if dark else 0.48,
                sub,
                24 if dark else 17,
                PAPER if dark else MUTED,
            )
        return slide

    def ref(self, value):
        self.refs[self.page].append(label_path(value) if isinstance(value, Path) else value)

    def gap(self, message):
        self.gaps[self.page].append(message)

    def exhibit(self, s, area, path, label, need):
        if path is not None and path.is_file():
            try:
                place(s, path, area)
                self.ref(path)
                return
            except (OSError, ValueError) as exc:
                self.invalid.append(f"{label_path(path)} — {exc}")
        placeholder(s, area, label)
        self.gap(need)

    def figure(self, s, area, rel, label):
        path = self.out / rel
        self.exhibit(s, area, path if self.formal else None, label, label_path(path))

    def video(self, s, area, path, label):
        ffmpeg = shutil.which("ffmpeg")
        if path and path.is_file() and ffmpeg:
            result = subprocess.run(
                [
                    ffmpeg,
                    "-v",
                    "error",
                    "-i",
                    str(path),
                    "-frames:v",
                    "1",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "pipe:1",
                ],
                capture_output=True,
                check=False,
                timeout=90,
            )
            if result.returncode == 0 and result.stdout:
                poster = io.BytesIO(result.stdout)
                with Image.open(poster) as img:
                    iw, ih = img.size
                x, y, w, h = area
                scale = min(w / iw, h / ih)
                w2, h2 = iw * scale, ih * scale
                poster.seek(0)
                s.shapes.add_movie(
                    str(path),
                    *map(Inches, (x + (w - w2) / 2, y + (h - h2) / 2, w2, h2)),
                    poster_frame_image=poster,
                    mime_type="video/mp4",
                )
                self.ref(path)
                return
        placeholder(s, area, label)
        self.gap(f"{label}，需要可解码的 MP4 和 FFmpeg" + (f"（{label_path(path)}）" if path else ""))

    def sources_and_notes(self, s, cue):
        tf = s.notes_slide.notes_text_frame
        tf.clear()
        for index, (msg, heading) in enumerate(
            [("讲解提示", True), (cue, False), ("", False), ("", False), ("依据", True)]
            + [(v, False) for v in dict.fromkeys(self.refs[self.page])]
        ):
            p = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
            r = p.add_run()
            r.text = msg
            style_run(r, 12, INK, heading)

    def picture_steps(self, s, sample, captions, x, y, w, h):
        seq = self.series.get((BASE, sample))
        step = w / 6
        for i in range(6):
            area = (x + i * step, y, step - 0.06, h)
            if seq:
                place(s, seq[i], area)
            else:
                placeholder(s, area, str(i), compact=True)
        if seq:
            self.ref(f"{label_path(seq[0].parents[1])}，第 0 至 5 轮")
        text(s, x, y + h + 0.015, w, 0.24, captions, 11, MUTED)

    def make(self):
        members = self.details.get("members", [])
        if members and (
            len(members) != 5
            or not all(
                isinstance(m, dict) and all(m.get(k) for k in ("姓名", "学号", "负责内容")) for m in members
            )
        ):
            raise ValueError("members 必须是五项姓名、学号、负责内容均已核对的记录")
        member_text = "    ".join(f"{m['姓名']}  {m['学号']}" for m in members)
        s = self.slide("AI 版传话游戏", "跨模态多轮传递中的信息衰减与视觉演化分析", True)
        text(s, 0.66, 0.72, 11, 0.4, "CS0502   计算机科学导论", 17, "B8DBD6", True)
        box(s, 0.67, 4.28, 1.25, 0.065, CORAL)
        text(s, 0.67, 5.18, 12, 1.0, member_text or "汇报小组  ／  姓名与学号待成员确认", 17, "D9E5E7")
        self.ref("docs/AI版传话游戏_项目设计与分工方案.md")
        if not members:
            self.gap("五位成员的真实姓名和学号")
        self.sources_and_notes(s, "请大家想象只凭别人写的一段话重画一张图片。五次之后，哪些信息还能认出来？")

        s = self.slide("四类图片分别考验哪些细节？", "计划每类选取 4 张图片，再用 4 段短视频观察动作顺序")
        for i, (title, caption) in enumerate(
            [
                ("照片", "物体数量、光影和空间位置"),
                ("漫画", "线条风格、分镜和对白"),
                ("海报", "标题、小字和图文布局"),
                ("统计图", "数值、几何比例和坐标刻度"),
            ]
        ):
            y = 1.97 + i * 1.05
            text(s, 0.7, y, 1.42, 0.54, title, 22, NAVY, True)
            text(s, 2.18, y, 3.8, 0.56, caption, 16)
        grid = self.out / "figures/fig0_dataset_overview_grid.png"
        charts = [ROOT / "assets" / "images" / "chart" / f"chart_{n:02d}.png" for n in (3, 4)]
        if self.formal and grid.is_file():
            self.exhibit(s, (6.15, 1.77, 6.52, 5.26), grid, "四类图片总览（4 × 4）", label_path(grid))
        elif any(p.is_file() for p in charts):
            text(s, 6.16, 1.93, 6.43, 0.48, "本批统计图样本", 21, NAVY, True)
            for i, path in enumerate(charts):
                x = 6.15 + 3.29 * i
                self.exhibit(s, (x, 2.64, 3.15, 3.15), path, "统计图样本", label_path(path))
                text(s, x, 5.90, 3.16, 0.42, path.stem, 14, MUTED, align=PP_ALIGN.CENTER)
            text(s, 6.16, 6.49, 6.43, 0.38, "四类素材齐备后，此处替换为 4 × 4 总览。", 14, MUTED)
            self.gap(label_path(grid))
        else:
            self.exhibit(s, (6.15, 1.77, 6.52, 5.26), None, "四类图片总览（4 × 4）", label_path(grid))
        self.ref("configs/exp1_baseline.yaml、configs/exp4_video.yaml")
        self.sources_and_notes(s, "选一项你最想追踪的信息。可以是漫画的一句对白，也可以是统计图的一根柱子。")

        eligible = sorted(n for e, n in self.series if e == BASE)
        preferred = self.details.get("quiz", ["poster_01", "photo_01", "comic_01"])
        if not isinstance(preferred, list) or len(preferred) != 3 or len(set(preferred)) != 3:
            raise ValueError("quiz 需要三个不同的基准组样本编号")
        if "quiz" in self.details:
            quiz = [n if n in eligible else None for n in preferred]
        else:
            selected = list(dict.fromkeys([n for n in preferred if n in eligible] + eligible))[:3]
            quiz = selected + [None] * (3 - len(selected))
        s = self.slide("经过五轮传递，你还认得它吗？", "请选择一张，猜猜原始素材的类别，以及画面上最重要的细节")
        for i, sample in enumerate(quiz):
            x = 0.65 + i * 4.08
            text(s, x, 1.86, 3.85, 0.46, "题目 " + chr(65 + i), 21, NAVY, True)
            seq = self.series.get((BASE, sample))
            self.exhibit(
                s,
                (x, 2.48, 3.86, 3.87),
                seq[5] if seq else None,
                "第 5 轮图片",
                "基准组一条完整且可解码的第 0 至 5 轮图像序列，题目 " + chr(65 + i),
            )
        self.sources_and_notes(s, "留几秒让同学回答，再翻到下一页。投影在这一页时，只展示第 5 轮。")

        s = self.slide(
            "揭晓原始图片，再拆开看第一轮",
            "每行依次为第 0 至 5 轮。理解模型描述上一轮图片，生成模型据此画出下一轮",
        )
        for i, sample in enumerate(quiz):
            self.picture_steps(
                s,
                sample,
                chr(65 + i) + "    " + (sample or "待选样本") + "    第 0 至 5 轮",
                0.65,
                1.93 + i * 1.56,
                6.28,
                1.12,
            )
        if any(n is None for n in quiz):
            self.gap("与 P03 题目 A、B、C 对应的完整揭晓序列")
        text(s, 7.17, 1.92, 5.49, 0.55, "漫画的第一轮", 22, NAVY, True)
        self.figure(
            s,
            (7.14, 2.55, 5.52, 2.68),
            "figures/role1_transmission/comic_01-first-round.png",
            "漫画首轮的图片、描述与结果",
        )
        text(s, 7.17, 5.54, 5.37, 1.02, "每轮保存媒体、描述和元数据。恢复运行时，先核对上一轮归档。", 17)
        self.ref("docs/architecture.md，逐轮归档与恢复条件")
        self.sources_and_notes(s, "按题号核对原始类别，追踪观众猜到的细节在哪一轮变化，再交给角色一解释漫画首轮。")

        s = self.slide("四组实验各改变了什么？", "组 2、3A、3B 使用同一批 8 张图片，分别与基准组对应的样本比较")
        table(
            s,
            0.64,
            1.89,
            [1.06, 3.26, 1.63],
            4.79,
            [
                ["组别", "配置中的变量", "计划规模"],
                ["1", "详细描述，120 至 180 字", "16 张 × 5 轮"],
                ["2", "一句描述，最多 30 字", "8 张 × 5 轮"],
                ["3A", "理解端改用 GPT-6.1 Terra", "8 张 × 5 轮"],
                ["3B", "生成端改用 FLUX.2 Pro", "8 张 × 5 轮"],
                ["4", "Gemini 4 Hydrogen + Wan 3.0", "4 段 × 3 轮"],
            ],
            14,
        )
        text(s, 6.93, 1.9, 5.77, 0.49, "同一张海报的两种提示词", 20, NAVY, True)
        self.figure(
            s,
            (6.91, 2.55, 5.77, 3.75),
            "figures/role1_transmission/poster_01-rounds.png",
            "海报两组的第 0 至 5 轮",
        )
        text(s, 6.94, 6.45, 5.77, 0.5, "基准配置：Claude Sonnet 5.5 与 GPT-Image-2.6 Sunburst", 13, MUTED)
        self.ref(
            "configs/exp1_baseline.yaml、exp2_short_prompt.yaml、exp3a_vlm_terra.yaml、exp3b_t2i_flux.yaml、exp4_video.yaml"
        )
        self.sources_and_notes(
            s,
            "基准组合为 Claude Sonnet 5.5 与 GPT-Image-2.6 Sunburst。3A 替换为 GPT-6.1 Terra，3B 替换为 FLUX.2 Pro。视频配置为 Gemini 4 Hydrogen 与 Wan 3.0。此页列出方案设定，实际运行以归档为准。",
        )

        s = self.slide(
            "失真发生在描述里，还是生成时？",
            "把前一轮图片、本轮描述和生成结果放在一起，区分理解端遗漏、生成端偏离与幻觉放大",
        )
        attr_file = self.out / "tables" / "error_attribution.csv"
        attrs = read_csv(attr_file) if self.formal else []
        for i, (cat, cn) in enumerate(TYPES.items()):
            x = 0.65 + i * 3.06
            text(s, x, 1.9, 2.88, 0.44, cn, 21, NAVY, True)
            found = None
            for r in attrs:
                exp, n = r.get("exp_id"), r.get("sample_id")
                seq = self.series.get((exp, n))
                rnd = r.get("round", "")
                if (
                    r.get("category") == cat
                    and seq
                    and rnd.isdigit()
                    and 1 <= int(rnd) < len(seq)
                    and r.get("evidence_summary")
                    and r.get("loss_stage")
                    in ("describer_omission", "generator_deviation", "hallucination_amplification")
                ):
                    found = (r, seq, int(rnd))
                    break
            if found:
                r, seq, n = found
                for j in range(2):
                    self.exhibit(s, (x + j * 1.46, 2.49, 1.42, 1.74), seq[n - 1 + j], "案例图片", "")
                text(s, x, 4.42, 2.84, 0.63, f"{r['sample_id']}  R{n-1}–R{n}\n{r['exp_id']}", 12, MUTED)
                stage = {
                    "describer_omission": "理解端遗漏",
                    "generator_deviation": "生成端偏离",
                    "hallucination_amplification": "幻觉放大",
                }[r["loss_stage"]]
                text(s, x, 5.17, 2.87, 0.46, stage, 17, NAVY, True)
                summary = r["evidence_summary"]
                text(s, x, 5.74, 2.83, 0.98, summary if len(summary) <= 34 else summary[:32] + "…", 14)
                self.ref(f"{label_path(attr_file)}，{r['exp_id']}/{r['sample_id']} 第 {n} 轮，{summary}")
            else:
                placeholder(s, (x, 2.49, 2.84, 3.12), cn + "失真案例")
                self.gap(f"{cn}归因记录（error_attribution.csv）及对应的完整轮次")
        if not attrs:
            text(
                s,
                0.66,
                6.11,
                12.0,
                0.58,
                "遗漏：图片有，描述漏写。　偏离：描述写对，生成画错。　放大：新增细节在后续轮次持续强化。",
                15,
                MUTED,
            )
        self.sources_and_notes(s, "指明是哪一个细节、哪一轮和哪一条描述支持该归因。个别案例只能说明这个样本。")

        s = self.slide(
            "替换模型后，同一画面怎样变化？", "左侧比较同一样本的第五轮，右侧比较同一动作视频的起始版本与第三轮"
        )
        common = sorted(
            {n for e, n in self.series if e == BASE}
            & {n for e, n in self.series if e == TERRA}
            & {n for e, n in self.series if e == FLUX}
        )
        sample = None
        for candidate in common:
            originals = (self.series[exp, candidate][0] for exp in (BASE, TERRA, FLUX))
            if len({hashlib.sha256(path.read_bytes()).digest() for path in originals}) == 1:
                sample = candidate
                break
            self.invalid.append(f"{candidate} — 组 1、3A、3B 的第 0 轮图片不一致，未用于 P07 模型对照。")
        for i, (exp, tag) in enumerate([(BASE, "基准"), (TERRA, "替换理解模型"), (FLUX, "替换生成模型")]):
            x = 0.65 + i * 2.01
            text(s, x, 1.91, 1.94, 0.49, tag, 16, NAVY, True)
            seq = self.series.get((exp, sample))
            self.exhibit(
                s, (x, 2.61, 1.91, 2.64), seq[5] if seq else None, "第 5 轮", exp + " 原始图片一致的完整图像归档"
            )
        text(
            s,
            0.65,
            5.58,
            5.9,
            0.74,
            (sample + "，基准组、3A、3B" if sample else "比较时保持原始图片、样本编号与轮次一致"),
            17,
            MUTED,
        )
        vid = next((v for (e, n), v in sorted(self.series.items()) if e == VIDEO), None)
        for i in range(2):
            x = 6.9 + i * 2.94
            text(s, x, 1.91, 2.72, 0.49, "原始动作" if i == 0 else "第 3 轮动作", 17, NAVY, True)
            self.video(s, (x, 2.61, 2.74, 2.64), vid[3 * i] if vid else None, "动作视频")
        text(
            s,
            6.9,
            5.58,
            5.68,
            0.74,
            (vid[0].parents[1].name + "，组 4，第 0、3 轮" if vid else "观察起始姿态、运动方向与结束姿态"),
            17,
            MUTED,
        )
        self.sources_and_notes(s, "确认原始图片、样本编号和轮次一致后比较模型，并让大家看清视频里的动作方向。")

        s = self.slide("语义在五轮传递中走了多远？", "UMAP 将高维图像特征投影到平面，沿同一样本的轮次连接轨迹")
        self.figure(s, (0.66, 1.78, 9.03, 5.21), "figures/fig1_umap_trajectories.png", "UMAP 语义漂移轨迹")
        text(s, 9.95, 2.29, 2.73, 0.48, "读图顺序", 19, NAVY, True)
        text(
            s,
            9.95,
            2.99,
            2.7,
            2.58,
            "先找同一编号的起点和终点，再沿轮次读相邻两点。\n\n二维点距只用于观察投影。",
            16,
        )
        self.metrics("vector_metrics.csv")
        self.sources_and_notes(s, "用指标表核对该样本的轮次和语义相似度，再解释轨迹上的跳变。")

        s = self.slide("把描述、生成和特征保留分开看", "先比较两个环节的图文匹配程度，再比较同类图片的五项特征")
        for i, (name, label) in enumerate(
            [
                ("fig2_dual_step_loss_waterfall.png", "双环节匹配与失真归因"),
                ("fig4_five_axis_radar.png", "五项特征保留雷达图"),
            ]
        ):
            x = 0.64 + i * 6.14
            text(s, x, 1.88, 5.87, 0.5, label, 19, NAVY, True)
            self.figure(s, (x, 2.55, 5.88, 3.95), "figures/" + name, label)
        self.metrics("vector_metrics.csv")
        self.metrics("error_attribution.csv")
        self.sources_and_notes(s, "读图时先说明样本范围，再区分同轮图文匹配与相对初始图片的特征保留程度。")

        s = self.slide("不同条件下，信息随轮次怎样变化？", "把多轮传递看作连续的有损信道，逐轮比较相同观测指标")
        self.figure(s, (0.65, 1.8, 9.09, 5.18), "figures/fig3_decay_curves_shaded.png", "各实验组的逐轮衰减曲线")
        text(s, 9.97, 2.22, 2.75, 0.52, "先读清统计范围", 18, NAVY, True)
        text(s, 9.97, 3.00, 2.65, 2.53, "实线表示样本均值。\n\n阴影按项目设计表示均值上下一个标准差。", 16)
        self.metrics("vector_metrics.csv")
        self.metrics("video_vector_metrics.csv")
        self.sources_and_notes(s, "请角色三核对本次出图采用的样本量、指标、阴影定义，以及图像与视频的轮数。")

        s = self.slide(
            "局部结构、轮廓和主色怎样变化？", "在同一样本上比较三种视觉分析，分别定位结构差异、边缘位移和颜色占比"
        )
        vis = self.out / "vision"
        matches = (
            (
                sorted((vis / "ssim_heatmap").glob("*/*_round_*.png"))
                + sorted((vis / "edge_overlay").glob("*/*_round_*.png"))
            )
            if self.formal
            else []
        )
        selected = None
        best_count = 0
        for path in matches:
            exp, stem = path.parent.name, path.stem
            m = re.fullmatch(r"((?:photo|comic|poster|chart)_0[1-4])_round_(0[1-5])", stem)
            if m:
                cand = [
                    vis / "ssim_heatmap" / exp / path.name,
                    vis / "edge_overlay" / exp / path.name,
                    vis / "palette_strip" / exp / (m[1] + "_palette_barcode.png"),
                ]
                count = sum(p.is_file() for p in cand)
                if count > best_count:
                    selected = (cand, f"{exp} / {m[1]}，热力图和轮廓图第 {int(m[2])} 轮，色带含多轮")
                    best_count = count
        for i, label in enumerate(["SSIM 结构热力图", "Canny 双色轮廓", "五色调色盘"]):
            x = 0.64 + i * 4.11
            text(s, x, 1.91, 3.86, 0.53, label, 19, NAVY, True)
            self.exhibit(
                s,
                (x, 2.64, 3.84, 3.38),
                selected[0][i] if selected else None,
                label,
                "outputs/vision 中同一实验组和样本的 " + label,
            )
        if selected:
            text(s, 0.68, 6.18, 11.9, 0.37, selected[1], 13, MUTED)
        self.metrics("vision_metrics.csv")
        self.sources_and_notes(s, "指向同一块视觉区域，说明结构相似度、边缘重合与颜色比例分别衡量什么。")

        s = self.slide(
            "用光流观察动作，再回看逐轮记录", "相邻帧的位移反映运动方向与强度，演示面板可按样本和轮次回查"
        )
        flow = (
            next(iter(sorted((vis / "video_flow").glob("action_*_strip_and_flow.png"))), None)
            if self.formal
            else None
        )
        self.exhibit(
            s,
            (0.66, 1.85, 7.12, 4.78),
            flow,
            "动作胶片条与光流分布",
            "outputs/vision/video_flow/<sample_id>_strip_and_flow.png",
        )
        if flow:
            text(
                s,
                0.68,
                6.61,
                7.0,
                0.35,
                flow.stem.replace("_strip_and_flow", "") + "，组 4，第 0 至 3 轮",
                13,
                MUTED,
            )
        video = self.args.demo_video
        if self.formal and not video:
            choices = [
                p for p in sorted((ROOT / "docs").glob("*.mp4")) if re.search("demo|录屏|演示", p.stem, re.I)
            ]
            video = choices[0] if len(choices) == 1 else None
        self.video(s, (8.04, 2.13, 4.61, 3.48), video if self.formal else None, "备用演示录屏")
        text(s, 8.04, 5.76, 4.57, 0.7, "现场演示时，选择一个动作并切换轮次。", 16, MUTED)
        self.metrics("vision_metrics.csv")
        self.sources_and_notes(
            s, "提前在投影电脑打开 Streamlit 面板，留 25 秒演示。面板不可用时，点击右侧已嵌入的录屏。"
        )

        s = self.slide("实验发现与成员贡献", "每条发现对应一项经团队核验的统计结果或具体案例")
        findings = self.details.get("findings", [])
        if (
            not isinstance(findings, list)
            or len(findings) > 3
            or any(not isinstance(f, dict) or not f.get("text") or not f.get("source") for f in findings)
        ):
            raise ValueError("findings 最多三项，每项包含 text 和 source")
        for i, label in enumerate(["不同素材的保留程度", "提示词或模型的对照结果", "动作传递的观察"]):
            msg = findings[i]["text"] if i < len(findings) else label + "  ／  待核验"
            text(s, 0.68, 1.78 + i * 0.48, 11.88, 0.47, msg, 17, NAVY)
            if i < len(findings):
                self.ref(findings[i]["source"])
            else:
                self.gap(label + "的定稿表述、统计范围及证据路径")
        rows = [["姓名", "学号", "负责内容"]] + (
            [[m[k] for k in ("姓名", "学号", "负责内容")] for m in members]
            if members
            else [["待确认", "待确认", f"角色 {i+1}（计划）  {role}"] for i, role in enumerate(ROLES)]
        )
        table(s, 0.65, 3.45, [2.25, 2.65, 7.1], 3.29, rows, 15)
        if not members:
            self.gap("五位成员核对的姓名、学号和实际负责内容")
        self.ref("docs/AI版传话游戏_项目设计与分工方案.md，角色分工")
        self.sources_and_notes(s, "只讲已核验的发现。请五位同学在上台前逐项核对姓名、学号和实际工作。")

        s = self.slide("谢谢大家，欢迎提问", "可以从某张图片、某个轮次，或一项指标追问")
        text(s, 0.69, 2.08, 5.6, 0.51, "实验设计规模", 22, NAVY, True)
        for i, (num, cap) in enumerate(
            [
                ("16 张", "四类静态测试图片，每类 4 张"),
                ("5 轮", "静态图像序列的计划长度"),
                ("4 段", "动作短视频，每段计划传递 3 轮"),
            ]
        ):
            y = 2.91 + i * 1.06
            text(s, 0.7, y, 1.62, 0.67, num, 28, TEAL, True)
            text(s, 2.36, y, 3.99, 0.68, cap, 16)
        text(s, 7.15, 2.08, 5.37, 0.51, "问题可以回到哪些记录？", 21, NAVY, True)
        text(
            s,
            7.15,
            2.97,
            5.34,
            2.67,
            "实验配置    configs/\n逐轮媒体与描述    runs/\n量化结果    outputs/tables/\n图表与视觉分析    outputs/",
            17,
        )
        self.ref("docs/architecture.md，实验矩阵与文件交接")
        self.sources_and_notes(s, "汇报结束后留四分钟问答。先报出问题涉及的样本与轮次，再请对应角色回答。")

    def metrics(self, name):
        path = self.out / "tables" / name
        if self.formal and read_csv(path):
            self.ref(path)
        else:
            self.gap("统计口径与样本范围需用 " + label_path(path) + " 核对")

    def save(self):
        folder = self.args.dest.resolve()
        folder.mkdir(parents=True, exist_ok=True)
        mode = ("正式版待补稿" if any(self.gaps.values()) else "正式版") if self.formal else "母版"
        name = f"AI版传话游戏_汇报演示{mode}.pptx"
        target = folder / name
        self.prs.save(target)
        table_path = folder / (f"PPT逐页交接_{'正式模式' if self.formal else '母版'}.md")
        lines = [
            "# PPT 逐页交接",
            "",
            f"所对应文件为 `{name}`。",
            "",
            "| 页码 | 页面 | 已用依据 | 待补或待核对 |",
            "| --- | --- | --- | --- |",
        ]
        for i, title in enumerate(self.titles, 1):
            refs = "；".join(dict.fromkeys(self.refs[i])) or "角色 5 指南 §4.2 版式"
            gaps = "；".join(dict.fromkeys(self.gaps[i])) or "本页内容就绪"
            lines.append(f"| P{i:02d} | {title} | {refs.replace('|','／')} | {gaps.replace('|','／')} |")
        if self.invalid:
            lines.extend(["", "## 未采用的文件", ""] + ["- " + s for s in self.invalid])
        lines.extend(
            [
                "",
                "## 更新方式",
                "",
                "在仓库根目录运行 `uv run --locked --group slides python scripts/build_ppt_deck.py --runs-dir runs --outputs-dir outputs`。"
                "生成器读取正式归档，复核图片解码及轮次标识。P03 仅显示末轮，P04 按相同题号揭晓六轮。",
                "",
                "用 `--demo-video <录屏.mp4>` 指定演示文件，FFmpeg 在 PATH 中时会解码首帧并嵌入视频。放映前在教室电脑检查声音、点击播放及面板切换。",
                "",
                "成员和结论既可在 PowerPoint 中直接编辑，也可通过 `--details 文件.json` 导入。"
                "`members` 为五个包含「姓名」「学号」「负责内容」的对象，"
                "`findings` 为最多三项含 `text` 与 `source` 的已核对结论，"
                "`quiz` 可按题号指定三个基准组样本编号。",
                "",
            ]
        )
        table_path.write_text("\n".join(lines), encoding="utf-8")
        print(target)
        print(table_path)


def main():
    ap = argparse.ArgumentParser(description="制作课程汇报母版或从本地正式归档生成 PPT。")
    ap.add_argument("--runs-dir", type=Path)
    ap.add_argument("--outputs-dir", type=Path)
    ap.add_argument("--demo-video", type=Path)
    ap.add_argument("--details", type=Path, help="成员、核验结论及竞猜顺序的 JSON")
    ap.add_argument("--dest", type=Path, default=ROOT / "docs", help="PPT 与逐页交接清单的目标文件夹")
    args = ap.parse_args()
    if (args.runs_dir is None) != (args.outputs_dir is None):
        ap.error("--runs-dir 与 --outputs-dir 需同时指定")
    deck = Deck(args)
    deck.make()
    deck.save()


if __name__ == "__main__":
    main()
