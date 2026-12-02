import io
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches

from .archives import BASE, ROOT, label_path, load_series, read_csv, read_json
from .drawing import INK, MUTED, NAVY, PAPER, place, placeholder, style_run, text, write
from .slides import build_slides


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
        self.titles = []
        self.series, self.invalid = load_series(self.runs) if self.formal else ({}, [])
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
        self.gap(
            f"{label}，需要可解码的 MP4 和 FFmpeg" + (f"（{label_path(path)}）" if path else "")
        )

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
        build_slides(self)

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
            lines.append(
                f"| P{i:02d} | {title} | {refs.replace('|', '／')} | {gaps.replace('|', '／')} |"
            )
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
