import argparse
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .config import load_config
from .runner import verify_experiment

GROUPS = (("exp1_baseline", "组 1", "详细描述", "#2352a4"),
          ("exp2_short_prompt", "组 2", "简短描述", "#00736d"))
BACKGROUND = "#f2f4f8"
INK = "#142138"
MUTED = "#465773"
PANEL = "#ffffff"
LINE = "#d9e0eb"
CANVAS = (2400, 1350)
DEFAULT_FONTS = (
    Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
    Path("/System/Library/Fonts/STHeiti Medium.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("C:/Windows/Fonts/msyh.ttc"),
)


@dataclass(frozen=True)
class Fonts:
    title: ImageFont.FreeTypeFont
    label: ImageFont.FreeTypeFont
    body: ImageFont.FreeTypeFont
    small: ImageFont.FreeTypeFont


def _caption(draw, xy, text, font, fill=INK):
    draw.text(xy, text, font=font, fill=fill, anchor="lt")


def _numbered_round(sample_dir: Path, number: int) -> Path:
    return sample_dir / f"round_{number:02d}"


def _picture(board, draw, path, box):
    x, y, width, height = box
    draw.rounded_rectangle((x, y, x + width, y + height), radius=16, fill=PANEL)
    with Image.open(path) as image:
        size = f"{image.width}×{image.height}"
        fitted = ImageOps.contain(image.convert("RGB"), (width - 28, height - 28))
    board.paste(fitted, (x + (width - fitted.width) // 2, y + (height - fitted.height) // 2))
    return size


def _new_board(title, subtitle, fonts):
    board = Image.new("RGB", CANVAS, BACKGROUND)
    draw = ImageDraw.Draw(board)
    _caption(draw, (68, 46), title, fonts.title)
    _caption(draw, (72, 136), subtitle, fonts.body, MUTED)
    draw.line((68, 194, 2332, 194), fill=LINE, width=3)
    return board, draw


def _sequence(sample_dirs, label, fonts):
    board, draw = _new_board("第 0–5 轮图像对照", label, fonts)
    column_x = [264 + 345 * n for n in range(6)]
    for number, x in enumerate(column_x):
        heading = "第 0 轮 · 原图" if number == 0 else f"第 {number} 轮"
        _caption(draw, (x + 12, 223), heading, fonts.label)

    for index, (_, group, mode, accent) in enumerate(GROUPS):
        y = 285 + 487 * index
        _caption(draw, (72, y + 146), group, fonts.label, accent)
        _caption(draw, (72, y + 205), mode, fonts.body)
        for number, x in enumerate(column_x):
            path = _numbered_round(sample_dirs[index], number) / "image.png"
            size = _picture(board, draw, path, (x, y, 322, 412))
            draw.text((x + 161, y + 431), size, font=fonts.small, fill=MUTED, anchor="mt")
    _caption(draw, (72, 1291), "各格按归档图宽高比展示，标注为实际像素尺寸。", fonts.small, MUTED)
    return board


def _wrap_text(draw, text, font, max_width):
    closing_marks = "，。！？：；、）】》”’…"
    opening_marks = "（【《“‘"
    lines = []
    for paragraph in text.splitlines():
        if not paragraph.strip():
            continue
        line = ""
        for char in paragraph:
            next_line = line + char
            if line and draw.textlength(next_line, font=font) > max_width:
                if len(line.rstrip()) > 1 and (char in closing_marks or line[-1] in opening_marks):
                    previous_line = line.rstrip()
                    lines.append(previous_line[:-1])
                    line = previous_line[-1] + char
                else:
                    lines.append(line)
                    line = char
            else:
                line = next_line
        lines.append(line)
    return "\n".join(lines)


def _arrow(draw, x, y):
    draw.line((x, y, x + 44, y), fill=MUTED, width=5)
    draw.polygon([(x + 43, y - 10), (x + 58, y), (x + 43, y + 10)], fill=MUTED)


def _first_round(sample_dirs, label, fonts, font_path):
    board, draw = _new_board("一轮图像传话怎样发生", f"{label}  ·  第 1 轮", fonts)
    _caption(draw, (78, 226), "第 0 轮 · 原图", fonts.label)
    _caption(draw, (641, 226), "模型输出的描述", fonts.label)
    _caption(draw, (1845, 226), "第 1 轮 · 生成图", fonts.label)
    original = _numbered_round(sample_dirs[0], 0) / "image.png"
    size = _picture(board, draw, original, (72, 298, 490, 842))
    _caption(draw, (92, 1171), f"两组共同输入 · {size}", fonts.small, MUTED)

    for index, (_, group, mode, accent) in enumerate(GROUPS):
        y = 286 + 485 * index
        _arrow(draw, 573, y + 219)
        _arrow(draw, 1762, y + 219)
        draw.rounded_rectangle((640, y, 1749, y + 441), radius=16, fill=PANEL)
        current = _numbered_round(sample_dirs[index], 1)
        text = (current / "description.txt").read_text(encoding="utf-8").strip()
        body_sizes = (36, 33, 30, 27, 24) if index == 0 else (30, 27, 24)
        title = f"{group} · {mode}"
        for size_option in body_sizes:
            body_font = ImageFont.truetype(str(font_path), size_option)
            wrapped = _wrap_text(draw, text, body_font, 1029)
            if draw.multiline_textbbox((0, 0), wrapped, font=body_font, spacing=10)[3] <= 325:
                break
        else:
            title += "（节选）"
            lines = wrapped.splitlines()
            while lines:
                lines.pop()
                wrapped = "\n".join([*lines, "…"])
                if draw.multiline_textbbox((0, 0), wrapped, font=body_font, spacing=10)[3] <= 325:
                    break
        _caption(draw, (674, y + 27), title, fonts.label, accent)
        draw.multiline_text((674, y + 96), wrapped, font=body_font, fill=INK, spacing=10)
        image_size = _picture(board, draw, current / "image.png", (1837, y, 491, 406))
        _caption(draw, (1857, y + 415), image_size, fonts.small, MUTED)

    _caption(draw, (72, 1291), "生成图会作为下一轮的输入。描述原文可查阅第 1 轮归档。", fonts.small, MUTED)
    return board


def main():
    parser = argparse.ArgumentParser(description="从已验收的角色 1 归档导出逐轮对照图和单轮流程图")
    parser.add_argument("--sample", required=True, help="配对样本编号，例如 poster_01")
    parser.add_argument("--label", help="图上的样本说明")
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/figures/role1_transmission"))
    parser.add_argument("--font", type=Path, help="支持简体中文的字体文件")
    args = parser.parse_args()
    font_path = args.font or next((path for path in DEFAULT_FONTS if path.is_file()), None)
    if font_path is None:
        parser.error("请用 --font 指定一个支持简体中文的字体文件")
    fonts = Fonts(*(ImageFont.truetype(str(font_path), size) for size in (73, 44, 37, 27)))

    sample_dirs = []
    for group, _, _, _ in GROUPS:
        config = load_config(Path("configs") / f"{group}.yaml")
        samples = tuple(sample for sample in config.samples if sample.sample_id == args.sample)
        if not samples or config.rounds != 5:
            parser.error(f"{group} 缺少该样本的 5 轮配置")
        verify_experiment(config, samples, 5, args.runs_dir)
        sample_dirs.append(args.runs_dir / group / args.sample)
    if (sample_dirs[0] / "round_00/image.png").read_bytes() != (
        sample_dirs[1] / "round_00/image.png"
    ).read_bytes():
        parser.error("两组第 0 轮 PNG 内容不一致")

    label = args.sample if not args.label else f"{args.label}  ·  {args.sample}"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for name, rendered in (
        ("rounds", _sequence(sample_dirs, label, fonts)),
        ("first-round", _first_round(sample_dirs, label, fonts, font_path)),
    ):
        path = args.output_dir / f"{args.sample}-{name}.png"
        rendered.save(path, dpi=(144, 144), optimize=True)
        print(path)


if __name__ == "__main__":
    main()
