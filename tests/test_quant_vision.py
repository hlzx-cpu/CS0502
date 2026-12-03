import csv
import json
from pathlib import Path

import pytest
from PIL import Image

pytest.importorskip("streamlit", reason="角色 4 测试需要 vision 依赖组")

import numpy as np  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from src.quant_vision.archive import read_sample  # noqa: E402
from src.quant_vision.cli import FIELDS, run_analysis  # noqa: E402
from src.quant_vision.color_palette import color_metrics  # noqa: E402
from src.quant_vision.spatial_diff import spatial_metrics  # noqa: E402


def create_sample(runs, exp_id, sample_id="poster_01"):
    root = runs / exp_id
    root.mkdir(parents=True, exist_ok=True)
    snapshot = {
        "describer": "test-reader",
        "generator": "test-painter",
        "prompt_mode": "detailed",
        "system_prompt": "测试描述",
    }
    (root / "experiment_config.json").write_text(json.dumps(snapshot), encoding="utf-8")
    yy, xx = np.mgrid[:96, :96]
    background = np.stack((xx * 2, yy * 2, (xx + yy)), axis=-1).astype(np.uint8)
    for number in range(6):
        path = root / sample_id / f"round_{number:02d}"
        path.mkdir(parents=True)
        image = background.copy()
        image[20:45, 10 + number * 5 : 35 + number * 5] = [240, 60, 50]
        Image.fromarray(image).save(path / "image.png")
        description = f"{exp_id} 第 {number} 轮测试描述" if number else None
        metadata = {
            "exp_id": exp_id,
            "sample_id": sample_id,
            "category": sample_id.split("_")[0],
            "modality": "image",
            "round": number,
            "describer": "test-reader" if number else None,
            "generator": "test-painter" if number else None,
            "prompt_mode": "detailed",
            "system_prompt": "测试描述",
            "description": description,
            "media_file": "image.png",
            "elapsed_describer_sec": 0,
            "elapsed_generator_sec": 0,
            "created_at": "2026-12-03T12:00:00+08:00",
        }
        (path / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
        if number:
            (path / "description.txt").write_text(description, encoding="utf-8")


@pytest.fixture(scope="module")
def analyzed(tmp_path_factory):
    root = tmp_path_factory.mktemp("vision")
    runs, outputs = root / "runs", root / "outputs"
    for exp in ["exp1_baseline", "exp2_short_prompt"]:
        create_sample(runs, exp)
    rows = run_analysis(runs, outputs, ["exp1_baseline", "exp2_short_prompt"], ["poster_01"])
    return runs, outputs, rows


def test_real_rendering_and_metric_contract(analyzed):
    runs, outputs, rows = analyzed
    assert len(rows) == 12
    with (outputs / "tables/vision_metrics.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == FIELDS
        saved = list(reader)
    assert len({(r["exp_id"], r["sample_id"], r["round"]) for r in saved}) == 12
    for row in rows:
        assert -1 <= row["ssim_to_r0"] <= 1
        assert 0 <= row["edge_iou_to_r0"] <= 1
        assert 0 <= row["mean_saturation"] <= 1
        assert len(json.loads(row["palette_hex_json"])) == 5
        assert row["optical_flow_energy"] == ""
        if row["round"] == 0:
            assert row["ssim_to_r0"] == pytest.approx(1)
            assert row["edge_iou_to_r0"] == pytest.approx(1)
    assert rows[5]["ssim_to_r0"] < rows[0]["ssim_to_r0"]
    for exp in ("exp1_baseline", "exp2_short_prompt"):
        for folder in ("ssim_heatmap", "edge_overlay"):
            paths = list((outputs / "vision" / folder / exp).glob("*.png"))
            assert len(paths) == 6
            for path in paths:
                with Image.open(path) as image:
                    image.verify()
                with Image.open(path) as image:
                    assert min(image.size) > 1000
        audit = json.loads(
            (outputs / "vision/analysis_manifest" / exp / "poster_01.json").read_text()
        )
        assert all(
            sum(p["weight"] for p in r["palette"]) == pytest.approx(1) for r in audit["rounds"]
        )
        with Image.open(
            outputs / "vision/palette_strip" / exp / "poster_01_palette_barcode.png"
        ) as image:
            assert image.width > image.height
    assert not (runs / "exp1_baseline/poster_01/round_00/description.txt").exists()


def test_color_and_structure_distinguish_changes():
    yy, xx = np.mgrid[:64, :64]
    image = np.stack((xx * 4, yy * 4, xx * 2), axis=-1).astype(np.uint8)
    identical, _, _ = spatial_metrics(image, image, image)
    shifted, _, _ = spatial_metrics(image, np.roll(image, 12, axis=1), image)
    assert identical["ssim_to_r0"] == pytest.approx(1)
    assert shifted["ssim_to_r0"] < identical["ssim_to_r0"]
    color = color_metrics(image, image)
    assert color["hsv_corr_to_r0"] == pytest.approx(1)
    assert color["hsv_bhattacharyya_to_r0"] == pytest.approx(0)


def test_missing_and_mismatched_data_fail(tmp_path):
    runs = tmp_path / "runs"
    create_sample(runs, "exp1_baseline")
    path = runs / "exp1_baseline/poster_01/round_05/metadata.json"
    metadata = json.loads(path.read_text())
    metadata["sample_id"] = "wrong_sample"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(ValueError, match="sample_id"):
        read_sample(runs, "exp1_baseline", "poster_01")
    metadata["sample_id"] = "poster_01"
    path.write_text(json.dumps(metadata), encoding="utf-8")
    (path.parent / "image.png").unlink()
    with pytest.raises(FileNotFoundError):
        read_sample(runs, "exp1_baseline", "poster_01")


def test_dashboard_switches_archive_and_round(analyzed, monkeypatch):
    runs, outputs, _ = analyzed
    for number in range(1, 5):
        create_sample(runs, "exp1_baseline", f"chart_{number:02d}")
    monkeypatch.setenv("CS0502_RUNS_DIR", str(runs))
    monkeypatch.setenv("CS0502_OUTPUT_DIR", str(outputs))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "src/app/dashboard.py"))
    app.run(timeout=40)
    assert not app.exception
    assert any("exp1_baseline / poster_01 / 第 5 轮" in e.value for e in app.subheader)
    assert any(
        e.value == "候选样本编号：chart_01、chart_02、chart_03、poster_01" for e in app.caption
    )
    app.select_slider(key="round").set_value(1).run(timeout=40)
    assert not app.exception
    assert any("round_01/image.png" in e.value for e in app.caption)
    assert any("exp1_baseline 第 1 轮测试描述" in e.value for e in app.markdown)
    app.selectbox(key="experiment").set_value("exp2_short_prompt").run(timeout=40)
    assert not app.exception
    assert any("exp2_short_prompt 第 1 轮测试描述" in e.value for e in app.markdown)
    assert any("exp2_short_prompt/poster_01/round_01/image.png" in e.value for e in app.caption)
    assert any(e.value == "候选样本编号：poster_01" for e in app.caption)
    # 修改分析源文件后，面板必须提示重新导出，避免展示过期图表。
    target = runs / "exp2_short_prompt/poster_01/round_01/image.png"
    with Image.open(target) as image:
        altered = image.copy()
    altered.putpixel((0, 0), (255, 255, 255))
    altered.save(target)
    app.run(timeout=40)
    assert any("图片已变化" in e.value for e in app.info)
