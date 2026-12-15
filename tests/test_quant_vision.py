import csv
import json
import shutil
from pathlib import Path

import pytest
from PIL import Image

pytest.importorskip("streamlit", reason="角色 4 测试需要 vision 依赖组")

import numpy as np  # noqa: E402
import cv2  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

from src.app import export_exhibition  # noqa: E402
from src.app.semantic import read_semantic_data  # noqa: E402
from src.quant_vision.archive import read_sample  # noqa: E402
from src.quant_vision.cli import FIELDS, run_analysis  # noqa: E402
from src.quant_vision.color_palette import color_metrics, hsv_histogram  # noqa: E402
from src.quant_vision.spatial_diff import spatial_metrics  # noqa: E402
from src.quant_vision.video_optical_flow import analyze_video, run_video_analysis  # noqa: E402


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


def test_hsv_correlation_uses_all_histogram_bins():
    random = np.random.default_rng(17)
    original = random.integers(0, 256, (64, 64, 3), dtype=np.uint8)
    current = original.copy()
    current[:32] = (20, 70, 180)
    hist0, _ = hsv_histogram(original)
    histt, _ = hsv_histogram(current)
    expected = np.corrcoef(hist0.ravel(), histt.ravel())[0, 1]
    assert color_metrics(original, current)["hsv_corr_to_r0"] == pytest.approx(expected)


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


def test_batch_skips_only_group2_incomplete_chart(tmp_path, capsys):
    runs, outputs = tmp_path / "runs", tmp_path / "outputs"
    short, terra = "exp2_short_prompt", "exp3a_vlm_terra"
    for exp in (short, terra):
        create_sample(runs, exp, "chart_04")
    create_sample(runs, short)
    for number in range(2, 6):
        shutil.rmtree(runs / short / "chart_04" / f"round_{number:02d}")
    rows = run_analysis(runs, outputs, (short, terra))
    assert len(rows) == 12
    assert {(row["exp_id"], row["sample_id"]) for row in rows} == {
        (short, "poster_01"),
        (terra, "chart_04"),
    }
    assert "chart_04 缺少第 2、3、4、5 轮" in capsys.readouterr().out
    shutil.rmtree(runs / terra / "chart_04/round_05")
    with pytest.raises(ValueError, match="需要完整的 round_00 至 round_05"):
        run_analysis(runs, outputs, (terra,))


def test_dashboard_switches_archive_and_round(analyzed, monkeypatch, tmp_path):
    source_runs, outputs, _ = analyzed
    runs = tmp_path / "runs"
    shutil.copytree(source_runs, runs)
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
    assert any("语义轨迹等待角色 3" in e.value for e in app.info)
    app.toggle(key="quiz_revealed_exp2_short_prompt_poster_01").set_value(True).run(timeout=40)
    assert any(e.value == "exp2_short_prompt 第 5 轮测试描述" for e in app.markdown)
    # 修改分析源文件后，面板必须提示重新导出，避免展示过期图表。
    target = runs / "exp2_short_prompt/poster_01/round_01/image.png"
    with Image.open(target) as image:
        altered = image.copy()
    altered.putpixel((0, 0), (255, 255, 255))
    altered.save(target)
    app.run(timeout=40)
    assert any("图片已变化" in e.value for e in app.info)


def test_semantic_requires_both_files_and_matches_rounds(tmp_path):
    table = tmp_path / "tables/vector_metrics.csv"
    chart = tmp_path / "figures/umap_trajectories_plotly.json"
    table.parent.mkdir()
    chart.parent.mkdir()
    table.write_text(
        "exp_id,sample_id,round,umap_x,umap_y,clip_sim_to_r0\n"
        + "".join(f"exp1_baseline,poster_01,{i},{i},0,1\n" for i in range(6)),
        encoding="utf-8",
    )
    assert read_semantic_data(tmp_path) is None
    trace = {
        "meta": {"exp_id": "exp1_baseline", "sample_id": "poster_01"},
        "x": list(range(6)),
        "y": [0] * 6,
        "customdata": [[i, 1] for i in range(6)],
    }
    chart.write_text(json.dumps({"data": [trace], "layout": {}}), encoding="utf-8")
    assert read_semantic_data(tmp_path)["groups"]["exp1_baseline"]["poster_01"]["visible"]
    trace["customdata"][3][1] = 0.8
    chart.write_text(json.dumps({"data": [trace], "layout": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="第 3 轮的轨迹与向量表不一致"):
        read_semantic_data(tmp_path)


def test_short_chart_semantics_preserves_complete_trajectories(tmp_path):
    table = tmp_path / "tables/vector_metrics.csv"
    chart = tmp_path / "figures/umap_trajectories_plotly.json"
    table.parent.mkdir()
    chart.parent.mkdir()
    identities = (("exp1_baseline", "chart_04", 6), ("exp2_short_prompt", "chart_04", 2))
    traces = [
        {
            "meta": {"exp_id": exp, "sample_id": sample},
            "x": list(range(count)),
            "y": [0] * count,
            "customdata": [[i, 1] for i in range(count)],
        }
        for exp, sample, count in identities
    ]
    table.write_text(
        "exp_id,sample_id,round,umap_x,umap_y,clip_sim_to_r0\n"
        + "".join(
            f"{exp},{sample},{i},{i},0,1\n"
            for exp, sample, count in identities
            for i in range(count)
        ),
        encoding="utf-8",
    )
    chart.write_text(json.dumps({"data": traces, "layout": {}}), encoding="utf-8")
    semantic = read_semantic_data(tmp_path)
    assert (semantic["total"], semantic["complete"]) == (2, 1)
    assert semantic["groups"]["exp2_short_prompt"]["chart_04"]["text"] == ["0", "1"]
    assert len(semantic["groups"]["exp1_baseline"]["chart_04"]["x"]) == 6
    traces[1]["meta"]["exp_id"] = "exp3a_vlm_terra"
    chart.write_text(json.dumps({"data": traces, "layout": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="轮次数不符合归档"):
        read_semantic_data(tmp_path)


def make_movie(path, moving=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 12, (96, 64))
    assert writer.isOpened()
    for frame in range(24):
        image = np.zeros((64, 96, 3), dtype=np.uint8)
        cv2.circle(image, (20 + frame if moving else 20, 32), 9, (50, 180, 240), -1)
        writer.write(image)
    writer.release()


@pytest.fixture(scope="module")
def video_analysis(tmp_path_factory):
    root = tmp_path_factory.mktemp("video_vision")
    runs, outputs = root / "runs", root / "outputs"
    create_sample(runs, "exp1_baseline")
    group = runs / "exp4_video"
    group.mkdir()
    snapshot = {
        "describer": "test-reader",
        "generator": "test-painter",
        "prompt_mode": "video_temporal",
        "system_prompt": "测试时序描述",
    }
    (group / "experiment_config.json").write_text(json.dumps(snapshot), encoding="utf-8")
    for number in range(4):
        folder = group / "action_01_wave" / f"round_{number:02d}"
        folder.mkdir(parents=True)
        make_movie(folder / "video.mp4", moving=number > 0)
        record = {
            "exp_id": "exp4_video",
            "sample_id": "action_01_wave",
            "category": "action_video",
            "modality": "video",
            "round": number,
            "describer": "test-reader" if number else None,
            "generator": "test-painter" if number else None,
            "prompt_mode": "video_temporal",
            "system_prompt": "测试时序描述",
            "description": f"第{number}轮圆球移动" if number else None,
            "media_file": "video.mp4",
            "elapsed_describer_sec": 0,
            "elapsed_generator_sec": 0,
            "created_at": "2026-12-10T12:00:00+08:00",
        }
        (folder / "metadata.json").write_text(json.dumps(record), encoding="utf-8")
        if number:
            (folder / "description.txt").write_text(record["description"], encoding="utf-8")
    rows = run_video_analysis(runs, outputs, ["action_01_wave"])
    return runs, outputs, rows


def test_video_motion_export_and_table(video_analysis):
    runs, outputs, rows = video_analysis
    assert len(rows) == 4
    assert rows[1]["optical_flow_energy"] > rows[0]["optical_flow_energy"] + 1
    assert all(np.isfinite(row["optical_flow_energy"]) for row in rows)
    assert all(row["ssim_to_r0"] == "" for row in rows)
    result = analyze_video(runs / "exp4_video/action_01_wave/round_01/video.mp4")
    assert result.frame_count == 24 and result.fps == 12
    assert len(result.frames) == 6 and result.frames[0].shape[1] == 480
    assert result.timestamps[0] == 0 and result.timestamps[-1] == pytest.approx(23 / 12)
    with Image.open(outputs / "vision/video_flow/action_01_wave_strip_and_flow.png") as image:
        image.verify()
    with (outputs / "tables/vision_metrics.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert reader.fieldnames == FIELDS
        assert len(list(reader)) == 4


def test_video_missing_or_undecodable_fails(tmp_path):
    with pytest.raises(FileNotFoundError):
        analyze_video(tmp_path / "missing.mp4")
    broken = tmp_path / "broken.mp4"
    broken.write_bytes(b"not a video")
    with pytest.raises(ValueError):
        analyze_video(broken)


def test_video_dashboard_switches_round(video_analysis, monkeypatch, tmp_path):
    source_runs, outputs, _ = video_analysis
    runs = tmp_path / "runs"
    shutil.copytree(source_runs, runs)
    monkeypatch.setenv("CS0502_RUNS_DIR", str(runs))
    monkeypatch.setenv("CS0502_OUTPUT_DIR", str(outputs))
    app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "src/app/dashboard.py")).run(
        timeout=40
    )
    assert not app.exception
    assert any("exp4_video/action_01_wave/round_03/video.mp4" in e.value for e in app.caption)
    app.select_slider(key="video_round").set_value(1).run(timeout=40)
    assert not app.exception
    assert any("exp4_video/action_01_wave/round_01/video.mp4" in e.value for e in app.caption)
    assert any("第1轮圆球移动" == e.value for e in app.markdown)

    (runs / "exp1_baseline/poster_01/round_05/image.png").unlink()
    app.run(timeout=40)
    assert not app.exception
    assert any("归档校验失败" in item.value for item in app.error)
    assert any("exp4_video/action_01_wave/round_01/video.mp4" in e.value for e in app.caption)


def test_exhibition_checks_sources_before_writing(analyzed, video_analysis, monkeypatch, tmp_path):
    image_runs, image_outputs, _ = analyzed
    video_runs, video_outputs, _ = video_analysis
    runs, outputs = tmp_path / "runs", tmp_path / "outputs"
    for exp in ("exp1_baseline", "exp2_short_prompt"):
        shutil.copytree(image_runs / exp / "poster_01", runs / exp / "poster_01")
        shutil.copyfile(
            image_runs / exp / "experiment_config.json", runs / exp / "experiment_config.json"
        )
    create_sample(runs, "exp2_short_prompt", "chart_04")
    shutil.rmtree(runs / "exp2_short_prompt/chart_04/round_05")
    shutil.copytree(video_runs / "exp4_video", runs / "exp4_video")
    shutil.copytree(image_outputs / "vision", outputs / "vision")
    shutil.copytree(video_outputs / "vision", outputs / "vision", dirs_exist_ok=True)
    table = outputs / "tables/vision_metrics.csv"
    table.parent.mkdir()
    with table.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for origin in (image_outputs, video_outputs):
            with (origin / "tables/vision_metrics.csv").open(
                encoding="utf-8", newline=""
            ) as source:
                writer.writerows(csv.DictReader(source))
    shutil.copytree(Path(__file__).resolve().parents[1] / "docs", tmp_path / "docs")
    ppt = outputs / "figures/role4_ppt"
    ppt.mkdir(parents=True)
    for name in ("P11_static_overview.png", "P12_video_overview.png"):
        Image.new("RGB", (10, 10)).save(ppt / name)
    monkeypatch.setattr(export_exhibition, "PROJECT", tmp_path)
    target = outputs / "role4_exhibition"
    image = runs / "exp1_baseline/poster_01/round_05/image.png"
    original = image.read_bytes()
    Image.new("RGB", (96, 96)).save(image)
    with pytest.raises(ValueError, match="第 5 轮图片已变化"):
        export_exhibition.export(target)
    assert not target.exists()
    image.write_bytes(original)

    video = runs / "exp4_video/action_01_wave/round_03/video.mp4"
    original = video.read_bytes()
    video.unlink()
    with pytest.raises(FileNotFoundError) as error:
        export_exhibition.export(target)
    assert error.value.filename == str(video)
    assert not table.with_name("role4_paired_summary.csv").exists()
    assert not target.exists()
    video.write_bytes(original)

    assert export_exhibition.export(target) == target
    page = (target / "开始审阅.html").read_text(encoding="utf-8")
    assert "../../runs/exp4_video/action_01_wave/round_03/video.mp4" in page
    assert "chart_04 缺少第 5 轮" in page
    assert 'id="quizReveal"' in page
    assert (target / "role4_paired_summary.csv").is_file()
