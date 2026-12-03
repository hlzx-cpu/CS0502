from pathlib import Path

import matplotlib
import numpy as np
from matplotlib import font_manager
from PIL import Image

matplotlib.use("Agg")
from matplotlib import pyplot as plt


def setup_font():
    names = {font.name for font in font_manager.fontManager.ttflist}
    choices = [
        "Microsoft YaHei",
        "PingFang SC",
        "Heiti SC",
        "Songti SC",
        "SimHei",
        "Noto Sans CJK SC",
        "WenQuanYi Zen Hei",
    ]
    chosen = next((name for name in choices if name in names), None)
    if chosen is None:
        raise RuntimeError("未找到中文字体，请安装 Noto Sans CJK SC 后重试")
    plt.rcParams["font.family"] = chosen
    plt.rcParams["axes.unicode_minus"] = False


def read_rgb(path: Path, size=512):
    with Image.open(path) as image:
        image.load()
        original_size = image.size
        rgb = np.asarray(image.convert("RGB").resize((size, size), Image.Resampling.BILINEAR))
    return rgb, original_size


def save_figure(fig, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=300, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
