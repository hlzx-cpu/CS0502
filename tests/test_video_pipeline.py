import csv
import json
from base64 import b64decode, b64encode
from dataclasses import replace
from io import BytesIO
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest
import yaml
from PIL import Image

from src.video_pipeline import attribution_exporter as attribution
from src.video_pipeline import image_contrast_runner as image_runner
from src.video_pipeline import video_runner
from src.video_pipeline.archive import METADATA_FIELDS, load_experiment, read_json
from src.video_pipeline.prepare_videos import validate_video
from src.video_pipeline.relay import RelaySettings, load_settings

CONFIGS = Path(__file__).resolve().parents[1] / "configs"
SETTINGS = RelaySettings("https://relay.example/v1", "mock-describer", "mock-generator")

# 此处路径和请求格式仅服务模拟测试。
PROFILE = {
    "describe": {
        "path": "/mock/describe",
        "method": "POST",
        "body": {
            "model": "{{model}}",
            "prompt": "{{system_prompt}}\n{{user_prompt}}",
            "video": "{{video_data_url}}",
            "thinking": "{{thinking_level}}",
        },
        "description_field": "result.0.text",
    },
    "submit": {
        "path": "/mock/generate",
        "method": "POST",
        "body": {"model": "{{model}}", "prompt": "{{description}}"},
        "task_id_field": "data.id",
    },
    "poll": {
        "path": "/mock/tasks/{{task_id}}",
        "method": "GET",
        "status_field": "data.state",
        "download_url_field": "data.video_url",
        "pending": ["queued"],
        "success": ["ready"],
        "failure": ["failed"],
    },
}


@pytest.fixture
def clip(tmp_path):
    path = tmp_path / "assets" / "action_01_wave.mp4"
    path.parent.mkdir()
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 24, (64, 48))
    assert writer.isOpened()
    try:
        for i in range(16):
            writer.write(np.full((48, 64, 3), 10 * i, dtype=np.uint8))
    finally:
        writer.release()
    validate_video(path)
    return path


class MockVideoGateway:
    def __init__(self, clip):
        self.raw = clip.read_bytes()
        self.calls = []
        self.queue = 1
        self.forced_status = None
        self.download_status = 200
        self.submit_status = 202

    def __call__(self, request):
        path = request.url.path
        self.calls.append(path)
        if path == "/v1/mock/describe":
            assert request.headers["Authorization"] == "Bearer mock-describer"
            payload = json.loads(request.content)
            assert payload["model"] == "gemini-4-hydrogen" and payload["thinking"] == "high"
            assert b64decode(payload["video"].split(",", 1)[1]) == self.raw
            return httpx.Response(200, json={"result": [{"text": "镜头中的人物抬手，再放下。"}]})
        if path == "/v1/mock/generate":
            assert request.headers["Authorization"] == "Bearer mock-generator"
            assert json.loads(request.content) == {
                "model": "wan-3.0",
                "prompt": "镜头中的人物抬手，再放下。",
            }
            return httpx.Response(
                self.submit_status,
                headers={"x-request-id": "req-submit"},
                json={"data": {"id": "task-1"}},
            )
        if path == "/v1/mock/tasks/task-1":
            assert request.headers["Authorization"] == "Bearer mock-generator"
            state = self.forced_status or ("queued" if self.queue else "ready")
            self.queue = max(0, self.queue - 1)
            return httpx.Response(
                200,
                headers={"x-request-id": "req-poll"},
                json={
                    "data": {"state": state, "video_url": "https://media.example/output.mp4"},
                },
            )
        assert path == "/output.mp4" and "Authorization" not in request.headers
        return httpx.Response(
            self.download_status, content=self.raw, headers={"x-request-id": "req-media"}
        )


@pytest.fixture
def video_case(tmp_path, clip):
    settings = load_experiment(CONFIGS / "exp4_video.yaml", "video")
    profile = tmp_path / "relay.yaml"
    profile.write_text(yaml.safe_dump(PROFILE), encoding="utf-8")
    runs = tmp_path / "runs"
    gateway = MockVideoGateway(clip)

    def run(max_seconds=0.2, limit=1, endpoints=SETTINGS, **recovery):
        with video_runner.VideoRelay(
            endpoints, video_runner.load_profile(profile), httpx.MockTransport(gateway)
        ) as relay:
            video_runner.run(
                settings,
                settings.samples[:1],
                limit,
                clip.parent,
                runs,
                relay,
                max_seconds=max_seconds,
                interval=0.01,
                **recovery,
            )

    return run, runs, gateway


def test_async_video_flow_and_completed_resume(video_case, clip):
    run, runs, relay = video_case
    run(limit=3)
    assert relay.calls[:5] == [
        "/v1/mock/describe",
        "/v1/mock/generate",
        "/v1/mock/tasks/task-1",
        "/v1/mock/tasks/task-1",
        "/output.mp4",
    ]
    sample = runs / "exp4_video/action_01_wave"
    assert read_json(sample / "round_00/metadata.json")["generator"] is None
    assert (sample / "round_00/video.mp4").read_bytes() == clip.read_bytes()
    for i in range(1, 4):
        path = sample / f"round_{i:02d}"
        assert set(read_json(path / "metadata.json")) == METADATA_FIELDS
        validate_video(path / "video.mp4")
    total = len(relay.calls)
    run(limit=3)
    assert len(relay.calls) == total
    assert (
        video_runner.main(
            [
                "--verify",
                "--config",
                str(CONFIGS / "exp4_video.yaml"),
                "--sample",
                "action_01_wave",
                "--runs-dir",
                str(runs),
            ]
        )
        == 0
    )


def test_native_video_description_sends_clip_bytes(clip):
    def check_request(request):
        data = json.loads(request.content)["contents"][0]["parts"][0]["inlineData"]
        assert data["mimeType"] == "video/mp4"
        assert b64decode(data["data"], validate=True) == clip.read_bytes()
        return httpx.Response(200, json={"result": [{"text": "人物挥手。"}]})

    body = {
        "contents": [
            {"parts": [{"inlineData": {"mimeType": "video/mp4", "data": "{{video_base64}}"}}]}
        ]
    }
    profile = {**PROFILE, "describe": {**PROFILE["describe"], "body": body}}
    experiment = load_experiment(CONFIGS / "exp4_video.yaml", "video")
    with video_runner.VideoRelay(SETTINGS, profile, httpx.MockTransport(check_request)) as relay:
        assert relay.describe(experiment, clip) == "人物挥手。"


def test_dashscope_async_header_only_on_submission(tmp_path, clip):
    profile_path = tmp_path / "relay.yaml"
    profile_path.write_text(
        yaml.safe_dump(
            {
                **PROFILE,
                "submit": {**PROFILE["submit"], "dashscope_async": True},
            }
        ),
        encoding="utf-8",
    )
    gateway = MockVideoGateway(clip)

    def handle(request):
        expected = "enable" if request.url.path.endswith("/mock/generate") else None
        assert request.headers.get("X-DashScope-Async") == expected
        return gateway(request)

    experiment = load_experiment(CONFIGS / "exp4_video.yaml", "video")
    with video_runner.VideoRelay(
        SETTINGS, video_runner.load_profile(profile_path), httpx.MockTransport(handle)
    ) as relay:
        video_runner.run(
            experiment,
            experiment.samples[:1],
            1,
            clip.parent,
            tmp_path / "runs",
            relay,
            interval=0.01,
        )
    assert gateway.calls.count("/v1/mock/generate") == 1


def test_poll_timeout_resumes_existing_task(video_case):
    run, runs, relay = video_case
    relay.forced_status = "queued"
    with pytest.raises(ValueError, match="轮询超时"):
        run(max_seconds=0.04)
    pending = runs / ".role2/exp4_video/action_01_wave/round_01/pending.json"
    assert read_json(pending)["task_id"] == "task-1"
    failure_log = pending.parents[2] / "failures.jsonl"
    failure = json.loads(failure_log.read_text(encoding="utf-8"))
    assert (failure["exp_id"], failure["sample_id"], failure["round"]) == (
        "exp4_video",
        "action_01_wave",
        1,
    )
    assert (failure["stage"], failure["http_status"], failure["request_id"]) == (
        "video_poll",
        200,
        "req-poll",
    )
    relay.forced_status = "ready"
    run()
    assert relay.calls.count("/v1/mock/generate") == relay.calls.count("/v1/mock/describe") == 1


@pytest.mark.parametrize(
    "mode,stage", [("404", "video_download"), ("invalid media", "video_decode")]
)
def test_download_or_decode_failure_does_not_resubmit(video_case, mode, stage):
    run, runs, relay = video_case
    raw = relay.raw
    if mode == "404":
        relay.download_status = 404
    else:
        # 只破坏下载响应，让描述请求继续使用实际原片字节。
        original = relay.__class__.__call__

        def broken_download(self, request):
            if request.url.path == "/output.mp4":
                return httpx.Response(
                    200, content=b"not an mp4", headers={"x-request-id": "req-media"}
                )
            return original(self, request)

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(MockVideoGateway, "__call__", broken_download)
            with pytest.raises(ValueError, match=stage):
                run()
    if mode == "404":
        with pytest.raises(ValueError, match=stage):
            run()
    assert not (runs / "exp4_video/action_01_wave/round_01").exists()
    relay.download_status = 200
    relay.raw = raw
    run()
    assert relay.calls.count("/v1/mock/generate") == 1
    log = runs / ".role2/exp4_video/failures.jsonl"
    assert json.loads(log.read_text(encoding="utf-8"))["request_id"] == "req-media"


def test_unknown_submit_stops_until_explicit_confirmation(video_case):
    run, runs, relay = video_case
    relay.submit_status = 503
    with pytest.raises(ValueError, match="video_submit"):
        run()
    with pytest.raises(ValueError, match="提交状态未知"):
        run()
    assert relay.calls.count("/v1/mock/generate") == 1
    record = json.loads((runs / ".role2/exp4_video/failures.jsonl").read_text(encoding="utf-8"))
    assert record["http_status"] == 503 and record["request_id"] == "req-submit"
    relay.submit_status = 202
    run(confirmed_unsent=1)
    assert relay.calls.count("/v1/mock/generate") == 2
    assert relay.calls.count("/v1/mock/describe") == 1


def test_recover_task_found_in_gateway_history(video_case):
    run, runs, relay = video_case
    relay.submit_status = 503
    with pytest.raises(ValueError, match="video_submit"):
        run()
    run(recovered_task=(1, "task-1"))
    assert relay.calls.count("/v1/mock/generate") == 1
    assert (runs / "exp4_video/action_01_wave/round_01/video.mp4").is_file()


def test_terminal_failure_requires_confirmation_before_new_task(video_case):
    run, _, relay = video_case
    relay.forced_status = "failed"
    with pytest.raises(ValueError, match="任务失败"):
        run()
    with pytest.raises(ValueError, match="任务终止"):
        run()
    assert relay.calls.count("/v1/mock/generate") == 1
    relay.forced_status = "ready"
    run(confirmed_failed=1)
    assert relay.calls.count("/v1/mock/generate") == 2


def test_rejects_unreadable_video(tmp_path):
    path = tmp_path / "invalid.mp4"
    path.write_bytes(b"invalid")
    with pytest.raises(ValueError, match="文件标识"):
        validate_video(path)


@pytest.mark.parametrize("group", ["exp3a_vlm_terra", "exp3b_t2i_flux"])
def test_contrasts_accept_all_baseline_image_paths(group):
    experiment = load_experiment(CONFIGS / f"{group}.yaml", "image")
    paths = [sample.path.as_posix() for sample in experiment.samples]
    assert paths == [
        f"{category}/{category}_{number:02d}.png"
        for category in ("photo", "comic", "poster", "chart")
        for number in range(1, 5)
    ]
    image_runner.check_controls(experiment, CONFIGS / "exp1_baseline.yaml")


@pytest.mark.parametrize(
    "entry",
    [
        "assets/images/chart/chart_05.png",
        "assets/images/chart/chart_04.jpg",
        "assets/images/poster/chart_04.png",
        "assets/images/map/map_04.png",
        "other/images/chart/chart_04.png",
    ],
)
def test_image_sample_keeps_path_validation(tmp_path, entry):
    config = yaml.safe_load((CONFIGS / "exp3a_vlm_terra.yaml").read_text(encoding="utf-8"))
    config["samples"] = [entry]
    path = tmp_path / "experiment.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    with pytest.raises(ValueError, match="样本路径无效"):
        load_experiment(path, "image")


@pytest.mark.parametrize("response_kind", ["base64", "url"])
@pytest.mark.parametrize("group", ["exp3a_vlm_terra", "exp3b_t2i_flux"])
def test_independent_image_entry(tmp_path, response_kind, group):
    experiment = load_experiment(CONFIGS / f"{group}.yaml", "image")
    sample = next(s for s in experiment.samples if s.sample_id == "poster_01")
    image_runner.check_controls(experiment, CONFIGS / "exp1_baseline.yaml")
    source = tmp_path / "assets" / sample.path
    source.parent.mkdir(parents=True)
    buffer = BytesIO()
    Image.new("RGB", (24, 16), "red").save(buffer, "PNG")
    source.write_bytes(buffer.getvalue())
    runs = tmp_path / "runs"
    base = runs / "exp1_baseline/poster_01/round_00/image.png"
    base.parent.mkdir(parents=True)
    base.write_bytes(buffer.getvalue())
    (runs / "exp1_baseline/experiment_config.json").write_text(
        json.dumps(
            {
                "describer": "claude-sonnet-5-5",
                "generator": "gpt-image-2.6-sunburst",
                "system_prompt": experiment.system_prompt,
                "user_prompt": experiment.user_prompt,
                "prompt_mode": "detailed",
                "temperature": 0.2,
                "max_tokens": 600,
                "image_size": "1024x1024",
            }
        ),
        encoding="utf-8",
    )
    image_runner.check_pairing(experiment, (sample,), source.parents[1], runs)
    env_path = tmp_path / ".env"
    env_path.write_text(
        "RELAY_DESCRIBER_BASE_URL=https://reader.example/v1\nRELAY_DESCRIBER_API_KEY=mock-reader\n"
        "RELAY_GENERATOR_BASE_URL=https://artist.example/v1\nRELAY_GENERATOR_API_KEY=mock-artist\n",
        encoding="utf-8",
    )

    def mock(request):
        if request.url.host == "media.example":
            assert "Authorization" not in request.headers
            return httpx.Response(200, content=buffer.getvalue())
        payload = json.loads(request.content)
        if request.url.path.endswith("/chat/completions"):
            assert (request.url.host, request.headers["Authorization"]) == (
                "reader.example",
                "Bearer mock-reader",
            )
            assert payload["model"] == experiment.describer
            assert payload["messages"][0]["content"] == experiment.system_prompt
            assert payload["messages"][1]["content"][0]["text"] == experiment.user_prompt
            return httpx.Response(200, json={"choices": [{"message": {"content": "海报文字。"}}]})
        assert (request.url.host, request.headers["Authorization"]) == (
            "artist.example",
            "Bearer mock-artist",
        )
        assert payload == {
            "model": experiment.generator,
            "prompt": "海报文字。",
            "n": 1,
            "size": "1024x1024",
        }
        image = {"b64_json": b64encode(buffer.getvalue()).decode("ascii")}
        if response_kind == "url":
            image = {"url": "https://media.example/result.png"}
        return httpx.Response(200, json={"data": [image]})

    with image_runner.ImageRelay(load_settings(env_path), httpx.MockTransport(mock)) as relay:
        image_runner.run(experiment, (sample,), 5, source.parents[1], runs, relay)
    output = runs / group / "poster_01"
    assert (output / "round_00/image.png").read_bytes() == base.read_bytes()
    assert read_json(output / "round_05/metadata.json")["generator"] == experiment.generator
    assert (
        image_runner.main(
            [
                "--verify",
                "--sample",
                "poster_01",
                "--runs-dir",
                str(runs),
                "--baseline-runs",
                str(runs),
                "--config",
                str(CONFIGS / f"{group}.yaml"),
                "--baseline-config",
                str(CONFIGS / "exp1_baseline.yaml"),
            ]
        )
        == 0
    )
    base.write_bytes(b"changed")
    with pytest.raises(ValueError):
        image_runner.check_pairing(experiment, (sample,), source.parents[1], runs)


def test_attribution_review_and_validation(video_case, tmp_path):
    run, runs, _ = video_case
    run(limit=2)
    rows = attribution.scan(runs)
    assert [row.number for row in rows] == [1, 2]
    report = tmp_path / "review" / "review.html"
    attribution.export_review(rows, report.with_suffix(".md"), report)
    assert '<video src="../runs/exp4_video/action_01_wave/round_00/video.mp4"' in report.read_text(
        encoding="utf-8"
    )
    annotations = tmp_path / "review.csv"

    def save_annotation(feature="motion_trajectory", number=1, category="action_video"):
        with annotations.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(attribution.COLUMNS)
            writer.writerow(
                (
                    "exp4_video",
                    "action_01_wave",
                    category,
                    number,
                    feature,
                    "generator_deviation",
                    "仅用于校验格式的模拟条目",
                )
            )

    save_annotation()
    assert len(attribution.validate_csv(annotations, rows, minimum=1)) == 1
    with pytest.raises(ValueError, match="至少 40"):
        attribution.validate_csv(annotations, rows)
    save_annotation(feature="not_a_feature")
    with pytest.raises(ValueError, match="阶段不合法"):
        attribution.validate_csv(annotations, rows, minimum=1)
    save_annotation(number=3)
    with pytest.raises(ValueError, match="找不到"):
        attribution.validate_csv(annotations, rows, minimum=1)


@pytest.mark.parametrize("changed", ["base_url", "generator_base_url"])
def test_video_resume_binds_task_to_sites(video_case, changed):
    run, runs, gateway = video_case
    gateway.forced_status = "queued"
    with pytest.raises(ValueError, match="轮询超时"):
        run(max_seconds=0.04)
    calls = list(gateway.calls)
    with pytest.raises(ValueError, match="新的归档目录"):
        run(endpoints=replace(SETTINGS, **{changed: "https://other.example/v1"}))
    assert gateway.calls == calls
    gateway.forced_status = "ready"
    run()
    assert gateway.calls.count("/v1/mock/generate") == 1
    recipe = read_json(runs / "exp4_video/experiment_config.json")
    assert recipe["relay_protocol"] == PROFILE
    assert set(recipe["relay_sites"]) == {"describer", "generator"}
