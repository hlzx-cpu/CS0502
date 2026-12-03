import cv2
import numpy as np
from matplotlib import colors, pyplot as plt
from skimage.metrics import structural_similarity

from .rendering import save_figure


def gray(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)


def spatial_metrics(original, current, previous):
    value, matrix = structural_similarity(gray(original), gray(current), full=True, data_range=255)
    previous_value = structural_similarity(gray(previous), gray(current), data_range=255)
    edges = []
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    for rgb in (original, current):
        image = gray(rgb)
        median = float(np.median(image))
        lower = int(max(0, 0.67 * median))
        upper = int(min(255, 1.33 * median))
        upper = max(lower + 1, upper)
        edges.append(cv2.dilate(cv2.Canny(image, lower, upper), kernel) > 0)
    edge0, edget = edges
    union = np.count_nonzero(edge0 | edget)
    iou = np.count_nonzero(edge0 & edget) / union if union else 1.0
    distortion = cv2.GaussianBlur(np.clip(1 - matrix, 0, 1), (15, 15), 3.0)
    return (
        {
            "ssim_to_r0": float(value),
            "ssim_to_prev": float(previous_value),
            "edge_iou_to_r0": float(iou),
        },
        distortion,
        (edge0, edget),
    )


def render_heatmap(original, current, distortion, path, title, score):
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4))
    heat = (
        cv2.cvtColor(
            cv2.applyColorMap(np.uint8(distortion * 255), cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB
        )
        / 255.0
    )
    background = np.repeat(gray(current)[..., None], 3, axis=2) / 255.0 * 0.65
    overlay = 0.55 * heat + 0.45 * background
    for axis, image, label in zip(
        axes,
        (original, current, overlay),
        ("第 0 轮 · 原始图片", "当前轮次 · 图片", "局部结构差异"),
    ):
        axis.imshow(image)
        axis.set_title(label)
        axis.axis("off")
    fig.colorbar(
        plt.cm.ScalarMappable(norm=colors.Normalize(0, 1), cmap="inferno"),
        ax=axes[-1],
        fraction=0.046,
        pad=0.02,
        label="差异强度",
    )
    fig.suptitle(f"{title} | SSIM = {score:.4f}", fontsize=13)
    fig.text(
        0.5,
        0.02,
        "统一缩放至 512×512 后比较像素结构；色标范围固定为 0–1。",
        ha="center",
        fontsize=9,
    )
    save_figure(fig, path)


def render_edges(edges, path, title, iou):
    edge0, edget = edges
    canvas = np.empty((*edge0.shape, 3), dtype=np.uint8)
    canvas[:] = (24, 26, 31)
    canvas[edge0 & ~edget] = (0, 229, 255)
    canvas[edget & ~edge0] = (255, 42, 133)
    canvas[edge0 & edget] = (255, 255, 255)
    fig, axis = plt.subplots(figsize=(6, 6.5), facecolor="#181A1F")
    axis.imshow(canvas)
    axis.axis("off")
    axis.set_title(f"{title}\n轮廓重合率 = {iou:.4f}", color="white", fontsize=12)
    fig.text(
        0.5,
        0.035,
        "青色：第 0 轮   品红：当前轮次   白色：重合轮廓",
        ha="center",
        color="white",
        fontsize=9,
    )
    save_figure(fig, path)
