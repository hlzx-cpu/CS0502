import cv2
import numpy as np
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
from sklearn.cluster import KMeans
from threadpoolctl import threadpool_limits

from .rendering import save_figure


def extract_palette(rgb):
    pixels = cv2.resize(rgb, (256, 256), interpolation=cv2.INTER_LINEAR).reshape(-1, 3)
    # 固定随机种子和线程数，保证重复导出的聚类结果一致。
    with threadpool_limits(limits=1):
        model = KMeans(n_clusters=5, n_init=5, random_state=42).fit(pixels)
    counts = np.bincount(model.labels_, minlength=5)
    order = np.argsort(-counts, kind="stable")
    centers = np.clip(np.rint(model.cluster_centers_), 0, 255).astype(np.uint8)
    return [
        {
            "hex": "#" + "".join(f"{v:02X}" for v in centers[i]),
            "weight": float(counts[i] / len(pixels)),
        }
        for i in order
    ]


def hsv_histogram(rgb):
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    histogram = cv2.calcHist([hsv], [0, 1, 2], None, [18, 8, 8], [0, 180, 0, 256, 0, 256])
    histogram /= histogram.sum()
    # compareHist 在部分 OpenCV 版本中错误处理三维直方图的相关系数。
    # 展成单列保留全部 1152 个 bin，避免通道解释错误产生 NaN。
    return histogram.reshape(-1, 1), float(hsv[..., 1].mean() / 255)


def color_metrics(original, current):
    hist0, _ = hsv_histogram(original)
    histt, saturation = hsv_histogram(current)
    return {
        "hsv_corr_to_r0": float(cv2.compareHist(hist0, histt, cv2.HISTCMP_CORREL)),
        "hsv_bhattacharyya_to_r0": float(cv2.compareHist(hist0, histt, cv2.HISTCMP_BHATTACHARYYA)),
        "mean_saturation": saturation,
    }


def render_barcode(images, palettes, saturations, path, title):
    count = len(images)
    fig = plt.figure(figsize=(count * 2.3, 5.2))
    grid = fig.add_gridspec(3, count, height_ratios=[1, 0.22, 0.55], hspace=0.12, wspace=0.1)
    for index, (image, palette) in enumerate(zip(images, palettes)):
        axis = fig.add_subplot(grid[0, index])
        axis.imshow(image)
        axis.set_title(f"第 {index} 轮", fontsize=11)
        axis.axis("off")
        axis = fig.add_subplot(grid[1, index])
        left = 0
        for item in palette:
            axis.add_patch(Rectangle((left, 0), item["weight"], 1, facecolor=item["hex"]))
            left += item["weight"]
        axis.set(xlim=(0, 1), ylim=(0, 1))
        axis.axis("off")
    axis = fig.add_subplot(grid[2, :])
    axis.plot(range(count), saturations, "-o", color="#197B83", linewidth=2)
    axis.set(xlabel="传递轮次", ylabel="平均饱和度", xticks=range(count), ylim=(0, 1))
    axis.spines[["top", "right"]].set_visible(False)
    axis.grid(axis="y", alpha=0.2)
    fig.suptitle(f"{title} · 五色比例与饱和度变化", fontsize=14, y=1.02)
    save_figure(fig, path)
