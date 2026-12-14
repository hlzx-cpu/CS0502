import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

pytest.importorskip("umap", reason="角色 3 测试需要 vector 依赖组")

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src.quant_vector.metrics import (  # noqa: E402
    characters,
    character_recall,
    load_inputs,
    similarity,
    video_frames,
    visual_features,
)
from src.quant_vector.plotter import CJK_FONTS, complete_paired_samples  # noqa: E402

RUNS = Path("runs")


def test_character_recall_counts_repeated_characters():
    assert character_recall(characters("海 海 报"), characters("海报报")) == pytest.approx(2 / 3)
    assert character_recall(characters("公告"), characters("")) == 0
    assert np.isnan(character_recall(characters(" \t"), characters("标题")))


def test_similarity_bounds_floating_point_error():
    assert similarity(np.array([1.00000001]), np.array([1.0])) == 1.0
    assert similarity(np.array([1.0, 0.0]), np.array([0.0, 1.0])) == 0.0


def test_hsv_histogram_correlation_matches_pearson():
    first = Image.new("RGB", (128, 128), (40, 80, 160))
    draw_first = ImageDraw.Draw(first)
    draw_first.rectangle((10, 10, 80, 80), fill=(220, 140, 60))
    draw_first.ellipse((50, 50, 120, 120), fill=(90, 200, 110))

    second = Image.new("RGB", (128, 128), (45, 90, 150))
    draw_second = ImageDraw.Draw(second)
    draw_second.rectangle((15, 20, 95, 90), fill=(210, 120, 80))

    _, hist_first = visual_features(first)
    _, hist_second = visual_features(second)
    corr = cv2.compareHist(hist_first, hist_second, cv2.HISTCMP_CORREL)
    expected = float(np.corrcoef(hist_first.ravel(), hist_second.ravel())[0, 1])
    assert hist_first.shape == (1152, 1)
    assert np.isfinite(corr)
    assert corr == pytest.approx(expected, abs=1e-6)


def test_plotter_fonts_include_macos_cjk_and_paired_filter():
    assert {"PingFang SC", "Hiragino Sans GB", "Songti SC"} <= set(CJK_FONTS)
    baseline = pd.DataFrame(
        {"sample_id": ["poster_01"] * 6 + ["chart_04"] * 6, "round": list(range(6)) * 2}
    )
    short = pd.DataFrame(
        {"sample_id": ["poster_01"] * 6 + ["chart_04"] * 2, "round": [*range(6), 0, 1]}
    )
    complete, incomplete = complete_paired_samples(baseline, short)
    assert complete == ["poster_01"]
    assert incomplete == ["chart_04"]


@pytest.mark.skipif(not RUNS.is_dir(), reason="需要本地正式实验归档")
def test_formal_archive_contract():
    images, videos = load_inputs(RUNS)
    assert (len(images), len(videos)) == (64, 4)
    assert sum(map(len, images)) == 380
    assert sum(map(len, videos)) == 16
    lengths = {
        (seq[0].metadata["exp_id"], seq[0].metadata["sample_id"]): len(seq) for seq in images
    }
    assert lengths[("exp2_short_prompt", "chart_04")] == 2
    assert all(
        count == 6 for key, count in lengths.items() if key != ("exp2_short_prompt", "chart_04")
    )
    assert all(len(video_frames(record.path)) == 8 for record in videos[0])


@pytest.mark.skipif(not RUNS.is_dir(), reason="需要本地正式实验归档")
def test_quant_vector_cli_on_paired_image_and_video(tmp_path):
    subprocess.run(
        [
            sys.executable,
            "-m",
            "src.quant_vector.cli",
            "--runs-dir",
            str(RUNS),
            "--image-sample",
            "poster_01",
            "--video-sample",
            "action_01_wave",
            "--output-dir",
            str(tmp_path),
        ],
        check=True,
    )
    images = pd.read_csv(tmp_path / "tables/vector_metrics.csv")
    videos = pd.read_csv(tmp_path / "tables/video_vector_metrics.csv")
    assert images.groupby("exp_id").size().tolist() == [6, 6, 6, 6]
    assert (
        np.isfinite(
            images[["clip_sim_to_r0", "ssim_global_to_r0", "hsv_corr_to_r0", "umap_x", "umap_y"]]
        )
        .all()
        .all()
    )
    assert images["ocr_char_recall_to_r0"].notna().all()
    assert videos["round"].tolist() == [0, 1, 2, 3]
    assert np.isfinite(videos["clip_video_sim_to_r0"]).all()
    figures = tmp_path / "figures"
    pngs = sorted(figures.glob("fig[1-4]_*.png"))
    assert len(pngs) == 4
    for figure in pngs:
        with Image.open(figure) as bitmap:
            bitmap.verify()
            assert min(bitmap.info["dpi"]) >= 299
        assert figure.with_suffix(".pdf").read_bytes().startswith(b"%PDF-")
