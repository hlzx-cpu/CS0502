import json
from base64 import b64decode
from pathlib import Path

import cv2
import httpx
import numpy as np
import pytest
from PIL import ImageFont

from src.video_pipeline import frame_input, frame_workflow, video_runner
from src.video_pipeline.archive import load_experiment, read_json
from src.video_pipeline.relay import RelaySettings

CONFIGS = Path(__file__).resolve().parents[1] / "configs"
DESCRIPTION = "镜头中的人物抬手，再放下。"


@pytest.fixture
def frame_case(tmp_path, monkeypatch):
    runs = tmp_path / "runs"
    evidence = tmp_path / "evidence"
    review = evidence / "action_01_wave/round_01"
    assets = tmp_path / "assets"
    assets.mkdir()
    clip = assets / "action_01_wave.mp4"
    writer = cv2.VideoWriter(str(clip), cv2.VideoWriter_fourcc(*"mp4v"), 24, (64, 48))
    try:
        assert writer.isOpened()
        for number in range(96):
            writer.write(np.full((48, 64, 3), number, dtype=np.uint8))
    finally:
        writer.release()
    font = ImageFont.load_default(size=16)
    font_file = tmp_path / "mock.ttf"
    font_file.touch()
    monkeypatch.setattr(frame_input.ImageFont, "truetype", lambda *args: font)
    endpoints = RelaySettings(
        "https://reader.example", "mock-reader", "mock-wan", "https://wan.example/api/v1"
    )
    monkeypatch.setattr(frame_workflow, "load_settings", lambda *args, **kwargs: endpoints)
    state = {"calls": [], "submit_status": 200, "poll_state": "SUCCEEDED"}
    experiment = load_experiment(CONFIGS / "exp4_video.yaml", "video")

    def handle(request):
        path = request.url.path
        state["calls"].append(path)
        if path == "/v1/chat/completions":
            req = json.loads(request.content)
            assert request.url.host == "reader.example"
            assert req["model"] == "gemini-4-hydrogen" and req["reasoning_effort"] == "high"
            assert req["messages"][0]["content"] == experiment.system_prompt
            message = req["messages"][1]["content"]
            url = message[0]["image_url"]["url"]
            assert url.startswith("data:image/jpeg;base64,")
            assert b64decode(url.split(",", 1)[1]) == (review / frame_input.SHEET_NAME).read_bytes()
            assert message[1]["text"] == experiment.user_prompt
            return httpx.Response(
                200,
                headers={"x-request-id": "desc-1"},
                json={
                    "choices": [{"message": {"content": DESCRIPTION}}],
                    "usage": {"prompt_tokens": 20, "total_tokens": 25},
                },
            )
        if path.endswith("/video-synthesis"):
            assert request.url.host == "wan.example"
            assert request.headers["X-DashScope-Async"] == "enable"
            assert json.loads(request.content) == {
                "model": "wan3.0-video",
                "input": {"prompt": DESCRIPTION},
                "parameters": {
                    "duration": 4,
                    "resolution": "720P",
                    "ratio": "16:9",
                    "prompt_extend": False,
                },
            }
            return httpx.Response(
                state["submit_status"],
                headers={"x-request-id": "submit-1"},
                json={"output": {"task_id": "task-1"}},
            )
        if path.endswith("/tasks/task-1"):
            return httpx.Response(
                200,
                json={
                    "output": {
                        "task_status": state["poll_state"],
                        "video_url": "https://media.example/output.mp4",
                    }
                },
            )
        assert path == "/output.mp4" and "Authorization" not in request.headers
        return httpx.Response(200, content=clip.read_bytes())

    original_init = video_runner.VideoRelay.__init__
    monkeypatch.setattr(
        video_runner.VideoRelay,
        "__init__",
        lambda self, settings, profile: original_init(
            self, settings, profile, httpx.MockTransport(handle)
        ),
    )

    def invoke(mode, *extra):
        return frame_workflow.main(
            [
                mode,
                "--config",
                str(CONFIGS / "exp4_video.yaml"),
                "--relay-config",
                str(CONFIGS / frame_workflow.FRAME_PROFILE.name),
                "--runs-dir",
                str(runs),
                "--assets-dir",
                str(assets),
                "--evidence-dir",
                str(evidence),
                "--font",
                str(font_file),
                "--sample",
                "action_01_wave",
                "--round",
                "1",
                *extra,
            ]
        )

    return invoke, runs, review, state


def test_frame_workflow_reviews_and_skips_a_completed_round(frame_case):
    invoke, runs, review, state = frame_case
    assert invoke("prepare") == 0
    assert not state["calls"]
    times = read_json(review / "input.json")["frame_times_seconds"]
    assert len(times) == 17 and times[-1] == 3.958
    assert invoke("describe") == invoke("describe") == 0
    assert state["calls"].count("/v1/chat/completions") == 1
    receipt = read_json(review / "receipt.json")
    assert receipt["request_id"] == "desc-1"
    assert receipt["usage"] == {"prompt_tokens": 20, "total_tokens": 25}
    with pytest.raises(SystemExit):
        invoke("generate")
    assert not any(call.endswith("/video-synthesis") for call in state["calls"])
    assert invoke("approve") == invoke("generate") == 0
    archived = runs / "exp4_video/action_01_wave/round_01"
    assert (archived / "description.txt").read_bytes() == (review / "description.txt").read_bytes()
    assert (
        read_json(archived / "metadata.json")["elapsed_describer_sec"]
        == (receipt["elapsed_describer_sec"])
    )
    before = list(state["calls"])
    assert invoke("generate") == invoke("describe") == 0
    assert state["calls"] == before


@pytest.mark.parametrize("unknown_submit", [False, True])
def test_frame_workflow_reuses_the_task_after_a_failure(frame_case, unknown_submit):
    invoke, runs, _, state = frame_case
    assert invoke("describe") == invoke("approve") == 0
    state["submit_status"] = 503 if unknown_submit else 200
    state["poll_state"] = "RUNNING"
    with pytest.raises(SystemExit):
        invoke("generate", "--poll-timeout", "0.05")
    journal = runs / ".role2/exp4_video/failures.jsonl"
    entry = json.loads(journal.read_text(encoding="utf-8"))
    assert (entry["sample_id"], entry["round"]) == ("action_01_wave", 1)
    assert (entry["stage"], entry["task_id"]) == (
        ("video_submit", None) if unknown_submit else ("video_poll", "task-1")
    )
    if unknown_submit:
        assert entry["request_id"] == "submit-1"
        before = list(state["calls"])
        with pytest.raises(SystemExit):
            invoke("generate")
        assert state["calls"] == before
    state["poll_state"] = "SUCCEEDED"
    recovery = ("--recover-task", "task-1") if unknown_submit else ()
    assert invoke("generate", *recovery) == 0
    assert sum(call.endswith("/video-synthesis") for call in state["calls"]) == 1


def test_frame_workflow_rejects_changed_reviewed_description(frame_case):
    invoke, _, review, state = frame_case
    assert invoke("describe") == invoke("approve") == 0
    (review / "description.txt").write_text("修改过的描述", encoding="utf-8")
    with pytest.raises(SystemExit):
        invoke("generate")
    assert state["calls"] == ["/v1/chat/completions"]
