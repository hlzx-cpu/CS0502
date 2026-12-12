import json
from base64 import b64decode, b64encode
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from io import BytesIO
from pathlib import Path
from shutil import copytree

import httpx
import httpx2
import pytest
from openai import DefaultHttpxClient, OpenAI
from PIL import Image

from src.video_pipeline import image_contrast_runner as contrast
from src.image_pipeline import cli, relay_client
from src.image_pipeline.config import load_config, load_relay_settings
from src.image_pipeline.relay_client import image_data_url
from src.image_pipeline.runner import EXPERIMENT_CONFIG_FILE, METADATA_FIELDS, is_round_complete

CONFIGS = Path(__file__).resolve().parents[1] / "configs"
BASELINE = CONFIGS / "exp1_baseline.yaml"
SHORT = CONFIGS / "exp2_short_prompt.yaml"
EXPECTED_FIELDS = {
    "exp_id",
    "sample_id",
    "category",
    "modality",
    "round",
    "describer",
    "generator",
    "prompt_mode",
    "system_prompt",
    "description",
    "media_file",
    "elapsed_describer_sec",
    "elapsed_generator_sec",
    "created_at",
}


def picture(color="red", image_format="PNG") -> bytes:
    with BytesIO() as buffer:
        Image.new("RGB", (24, 16), color).save(buffer, format=image_format)
        return buffer.getvalue()


class FakeRelay:
    def __init__(self):
        self.calls = []
        self.authorization_headers = []
        self.request_hosts = []
        self.description = "红底上有一张海报。"
        self.images = [picture("green"), picture("blue")]
        self.response_kind = "base64"
        self.generation_status = 200
        self.download_status = 200
        self.download_headers = {}

    def get_media(self, request):
        assert request.url.host == "media.example"
        assert "authorization" not in request.headers
        self.calls.append(("GET", None))
        return httpx.Response(
            self.download_status, content=self.images[0], headers=self.download_headers
        )

    def __call__(self, request):
        data = json.loads(request.content)
        self.calls.append((request.url.path, data))
        self.request_hosts.append(request.url.host)
        self.authorization_headers.append(request.headers.get("authorization"))
        if request.url.path.endswith("/chat/completions"):
            return httpx2.Response(
                200,
                json={"choices": [{"message": {"role": "assistant", "content": self.description}}]},
            )
        index = sum(path.endswith("/images/generations") for path, _ in self.calls) - 1
        output = {
            "base64": {"b64_json": b64encode(self.images[index % len(self.images)]).decode()},
            "url": {"url": "https://media.example/image"},
            "invalid": {"b64_json": "!!!"},
        }
        return httpx2.Response(self.generation_status, json={"data": [output[self.response_kind]]})


@pytest.fixture
def run_local(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "RELAY_BASE_URL=https://relay.example/v1\nRELAY_API_KEY=test-only-key\n", encoding="utf-8"
    )
    photo = tmp_path / "assets" / "images" / "poster" / "poster_01.png"
    photo.parent.mkdir(parents=True)
    photo.write_bytes(picture())
    relay = FakeRelay()

    def make_sdk(**options):
        return OpenAI(
            **options,
            http_client=DefaultHttpxClient(transport=httpx2.MockTransport(relay)),
        )

    def get_media(url, **kwargs):
        with httpx.Client(transport=httpx.MockTransport(relay.get_media)) as client:
            return client.get(url, **kwargs)

    monkeypatch.setattr(relay_client, "OpenAI", make_sdk)
    monkeypatch.setattr(httpx, "get", get_media)

    def run(*args, config=BASELINE, rounds=1):
        return cli.main(
            ["--config", str(config), "--sample", "poster_01", "--max-rounds", str(rounds), *args]
        )

    return run, relay, photo


@pytest.fixture
def contrast_case(run_local, monkeypatch):
    run, gateway, photo = run_local
    # 用组 1 的模拟 CLI 创建真实格式的配对归档。
    assert run() == 0
    gateway.calls.clear()
    gateway.authorization_headers.clear()
    gateway.request_hosts.clear()
    init = contrast.ImageRelay.__init__

    def handle(request):
        if request.method == "GET":
            return gateway.get_media(request)
        result = gateway(request)
        return httpx.Response(
            result.status_code, content=result.content, headers={"x-request-id": "generation-42"}
        )

    monkeypatch.setattr(
        contrast.ImageRelay,
        "__init__",
        lambda self, settings: init(self, settings, httpx.MockTransport(handle)),
    )

    def invoke(entry=cli.main, group="exp3a_vlm_terra", rounds=1, extra=()):
        return entry(
            [
                "--config",
                str(CONFIGS / f"{group}.yaml"),
                "--baseline-config",
                str(BASELINE),
                "--sample",
                "poster_01",
                "--max-rounds",
                str(rounds),
                *extra,
            ]
        )

    return invoke, gateway


def test_current_config_matrix_and_pairing():
    baseline = load_config(BASELINE)
    short = load_config(SHORT)
    assert baseline.rounds == short.rounds == 5
    assert len(baseline.samples) == 16
    assert short.samples == tuple(
        s for s in baseline.samples if s.sample_id.endswith(("_01", "_02"))
    )
    assert short.describer == baseline.describer
    assert short.generator == baseline.generator
    for filename, expected_samples in (
        ("exp3a_vlm_terra.yaml", baseline.samples),
        ("exp3b_t2i_flux.yaml", short.samples),
    ):
        contrast = load_config(CONFIGS / filename)
        assert baseline.system_prompt == contrast.system_prompt
        assert baseline.user_prompt == contrast.user_prompt
        assert expected_samples == contrast.samples


def test_openrouter_flux_pilot(contrast_case):
    run, relay = contrast_case
    with Path(".env").open("a", encoding="utf-8") as stream:
        stream.write(
            "RELAY_3B_DESCRIBER_BASE_URL=https://reader.example/v1\n"
            "RELAY_3B_DESCRIBER_API_KEY=mock-reader\n"
            "RELAY_3B_GENERATOR_BASE_URL=https://openrouter.ai/api/v1\n"
            "RELAY_3B_GENERATOR_API_KEY=mock-flux\n"
        )
    assert run(group="exp3b_t2i_flux") == 0
    assert relay.calls[-1] == (
        "/api/v1/images",
        {
            "model": "black-forest-labs/flux.2-pro",
            "prompt": relay.description,
            "aspect_ratio": "1:1",
        },
    )
    assert relay.authorization_headers == ["Bearer mock-reader", "Bearer mock-flux"]


def test_separate_3b_credentials_stay_with_3b(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "RELAY_BASE_URL=https://common.example/v1\nRELAY_API_KEY=mock-common\n"
        "RELAY_3B_DESCRIBER_BASE_URL=https://sonnet.example/v1\n"
        "RELAY_3B_DESCRIBER_API_KEY=mock-sonnet\n"
        "RELAY_3B_GENERATOR_BASE_URL=https://flux.example/v1\n",
        encoding="utf-8",
    )
    assert load_relay_settings(env, "exp3a_vlm_terra").generator_api_key == "mock-common"
    with pytest.raises(ValueError, match="RELAY_3B_GENERATOR_API_KEY"):
        load_relay_settings(env, "exp3b_t2i_flux")
    with env.open("a", encoding="utf-8") as stream:
        stream.write("RELAY_3B_GENERATOR_API_KEY=mock-flux\n")
    scoped = load_relay_settings(env, "exp3b_t2i_flux")
    assert (scoped.base_url, scoped.describer_api_key) == (
        "https://sonnet.example/v1",
        "mock-sonnet",
    )
    assert (scoped.generator_base_url, scoped.generator_api_key) == (
        "https://flux.example/v1",
        "mock-flux",
    )


def test_invalid_config_and_missing_key(tmp_path):
    config = tmp_path / "invalid.yaml"
    config.write_text(
        BASELINE.read_text(encoding="utf-8").replace("rounds: 5", "rounds: true"), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="rounds"):
        load_config(config)
    with pytest.raises(ValueError, match="RELAY_BASE_URL"):
        load_relay_settings(tmp_path / ".env")


def test_split_relay_keys_are_sent_to_their_own_routes(run_local):
    run, relay, _ = run_local
    with Path(".env").open("a", encoding="utf-8") as env_file:
        env_file.write(
            "RELAY_DESCRIBER_API_KEY=test-describer-key\n"
            "RELAY_GENERATOR_API_KEY=test-generator-key\n"
        )
    assert run() == 0
    assert relay.authorization_headers == ["Bearer test-describer-key", "Bearer test-generator-key"]


def test_3a_with_two_gateways(contrast_case):
    run, relay = contrast_case
    Path(".env").write_text(
        "RELAY_DESCRIBER_BASE_URL=https://reader.example/v1\n"
        "RELAY_GENERATOR_BASE_URL=https://artist.example/v1\n"
        "RELAY_DESCRIBER_API_KEY=mock-reader\n"
        "RELAY_GENERATOR_API_KEY=mock-artist\n",
        encoding="utf-8",
    )
    assert run(group="exp3a_vlm_terra") == 0
    assert relay.request_hosts == ["reader.example", "artist.example"]
    assert relay.authorization_headers == ["Bearer mock-reader", "Bearer mock-artist"]
    describe, generate = relay.calls
    assert describe[0] == "/v1/chat/completions" and describe[1]["model"] == "gpt-6.1-terra"
    assert describe[1]["messages"][1]["content"][1]["type"] == "image_url"
    assert generate == (
        "/v1/images/generations",
        {
            "model": "gpt-image-2.6-sunburst",
            "prompt": relay.description,
            "n": 1,
            "size": "1024x1024",
        },
    )


def test_shared_token_is_not_forwarded_to_second_gateway(run_local):
    run, relay, _ = run_local
    with Path(".env").open("a", encoding="utf-8") as env_file:
        env_file.write(
            "RELAY_GENERATOR_BASE_URL=https://artist.example/v1\nRELAY_DESCRIBER_API_KEY=mock-reader\n"
        )
    assert run() == 1
    assert not relay.calls


def test_missing_generation_key_stops_before_requests(run_local, capsys):
    run, relay, _ = run_local
    Path(".env").write_text(
        "RELAY_BASE_URL=https://relay.example/v1\nRELAY_DESCRIBER_API_KEY=test-describer-key\n",
        encoding="utf-8",
    )
    assert run() == 1
    assert "RELAY_GENERATOR_API_KEY" in capsys.readouterr().err
    assert not relay.calls


def test_round_archive_previous_image_and_resume(run_local):
    run, relay, photo = run_local
    assert b64decode(image_data_url(photo).split(",", 1)[1]) == photo.read_bytes()
    assert run(rounds=2) == 0
    path = Path("runs/exp1_baseline/poster_01")
    assert sorted(x.name for x in (path / "round_00").iterdir()) == ["image.png", "metadata.json"]
    assert (path / "round_00/image.png").read_bytes() == photo.read_bytes()
    original = json.loads((path / "round_00/metadata.json").read_text(encoding="utf-8"))
    assert original.keys() == METADATA_FIELDS == EXPECTED_FIELDS
    assert all(original[key] is None for key in ("describer", "generator", "description"))

    assert [path for path, _ in relay.calls] == [
        "/v1/chat/completions",
        "/v1/images/generations",
        "/v1/chat/completions",
        "/v1/images/generations",
    ]
    assert relay.authorization_headers == ["Bearer test-only-key"] * 4
    for i in (1, 2):
        folder = path / f"round_{i:02d}"
        metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
        assert metadata.keys() == EXPECTED_FIELDS
        assert metadata["round"] == i
        assert metadata["created_at"].endswith("+08:00")
        request = relay.calls[(i - 1) * 2][1]
        assert request["temperature"] == 0.2 and request["max_tokens"] == 600
        image_url = request["messages"][1]["content"][1]["image_url"]["url"]
        assert (
            b64decode(image_url.split(",", 1)[1])
            == (path / f"round_{i - 1:02d}/image.png").read_bytes()
        )
        generated = relay.calls[(i - 1) * 2 + 1][1]
        assert (
            generated["prompt"]
            == metadata["description"]
            == (folder / "description.txt").read_text(encoding="utf-8")
        )
        assert generated["size"] == "1024x1024" and generated["n"] == 1
        assert is_round_complete(folder)
    assert run(rounds=2) == 0
    assert len(relay.calls) == 4
    Path(".env").unlink()
    assert run("--verify", rounds=2) == 0


@pytest.mark.parametrize(
    "broken_file,content",
    [
        ("description.txt", None),
        ("image.png", None),
        ("image.png", b"broken"),
        ("metadata.json", b"{}"),
    ],
)
def test_broken_round_replays_suffix(run_local, broken_file, content):
    run, relay, _ = run_local
    assert run(rounds=2) == 0
    path = Path("runs/exp1_baseline/poster_01")
    broken = path / "round_01" / broken_file
    if content is None:
        broken.unlink()
    else:
        broken.write_bytes(content)
    assert not is_round_complete(broken.parent)
    assert run("--verify", rounds=2) == 1
    assert run(rounds=2) == 0
    assert len(relay.calls) == 8
    assert is_round_complete(path / "round_02")
    assert list(Path("runs/.image_pipeline/exp1_baseline/recovery/poster_01").glob("*/round_02"))


@pytest.mark.parametrize(
    "scenario,message,expected_calls",
    [
        ("empty", "空描述", 1),
        ("overlong", "不超过 30 个字符", 1),
        ("overlong-mixed", "不超过 30 个字符", 1),
        ("status", "HTTP 503", 2),
        ("other-success-status", "HTTP 201", 2),
        ("broken-data", "无法解码", 2),
        ("bad-base64", "无效 Base64", 2),
        ("bad-download", "HTTP 404", 3),
    ],
)
def test_failed_requests_leave_no_round(run_local, capsys, scenario, message, expected_calls):
    run, relay, _ = run_local
    config = BASELINE
    if scenario == "empty":
        relay.description = "  "
    elif scenario == "overlong":
        config = SHORT
        relay.description = "图" * 31
    elif scenario == "overlong-mixed":
        config = SHORT
        relay.description = "海报写着：" + "WEEKEND MARKET OPEN DAILY 123 " * 15
    elif scenario == "status":
        relay.generation_status = 503
    elif scenario == "other-success-status":
        relay.generation_status = 201
    elif scenario == "broken-data":
        relay.images = [b"not an image"]
    elif scenario == "bad-base64":
        relay.response_kind = "invalid"
    else:
        relay.response_kind = "url"
        relay.download_status = 404

    assert run(config=config) == 1
    error = capsys.readouterr().err
    assert message in error and str(Path("poster_01") / "round_01") in error
    assert "test-only-key" not in error
    assert len(relay.calls) == expected_calls
    path = Path("runs") / load_config(config).exp_id / "poster_01"
    assert is_round_complete(path / "round_00")
    assert not (path / "round_01").exists()


def test_short_description_accepts_mixed_text_within_budget(run_local):
    run, relay, _ = run_local
    relay.description = "海报写着：" + "A1" * 13 + "。"
    assert run(config=SHORT) == 0
    assert relay.calls[-1][1]["prompt"] == relay.description
    assert run("--verify", config=SHORT) == 0


def test_jpeg_original_and_url_generation_become_png(run_local):
    run, relay, original = run_local
    original.unlink()
    original.with_suffix(".jpg").write_bytes(picture(image_format="JPEG"))
    relay.response_kind = "url"
    relay.images = [picture("blue", image_format="WEBP")]
    assert run("--runs-dir", "pilot/runs", config=SHORT) == 0
    path = Path("pilot/runs/exp2_short_prompt/poster_01")
    assert is_round_complete(path / "round_00")
    assert is_round_complete(path / "round_01")
    assert relay.calls[-1][0] == "GET"


def test_changed_recipe_or_origin_stops_before_new_requests(run_local):
    run, relay, original = run_local
    assert run() == 0
    updated = Path("changed.yaml")
    updated.write_text(
        BASELINE.read_text(encoding="utf-8").replace("120 至 180", "100 至 120"), encoding="utf-8"
    )
    assert run(config=updated, rounds=2) == 1
    original.write_bytes(picture("purple"))
    assert run(rounds=2) == 1
    assert len(relay.calls) == 2


def test_transferred_experiment_checks_snapshot_before_resuming(run_local, capsys):
    run, relay, _ = run_local
    assert run() == 0
    exp_id = load_config(BASELINE).exp_id
    transferred = Path("transferred") / exp_id
    copytree(Path("runs") / exp_id, transferred)
    assert run("--runs-dir", "transferred", "--verify") == 0

    changed = Path("changed.yaml")
    changed.write_text(
        BASELINE.read_text(encoding="utf-8").replace("120 至 180", "100 至 120"), encoding="utf-8"
    )
    assert run("--runs-dir", "transferred", "--verify", config=changed) == 1
    assert run("--runs-dir", "transferred", config=changed, rounds=2) == 1
    assert "实验参数已变化" in capsys.readouterr().err
    assert len(relay.calls) == 2

    (transferred / EXPERIMENT_CONFIG_FILE).unlink()
    assert run("--runs-dir", "transferred", "--verify") == 1
    assert run("--runs-dir", "transferred", rounds=2) == 1
    assert f"请从原归档恢复 {EXPERIMENT_CONFIG_FILE}" in capsys.readouterr().err
    assert not (transferred / EXPERIMENT_CONFIG_FILE).exists()
    assert len(relay.calls) == 2


def test_legacy_snapshot_is_migrated_when_resuming(run_local):
    run, relay, _ = run_local
    assert run() == 0
    exp_id = load_config(BASELINE).exp_id
    snapshot = Path("runs") / exp_id / EXPERIMENT_CONFIG_FILE
    legacy_snapshot = Path("runs/.image_pipeline") / exp_id / "config.json"
    snapshot.rename(legacy_snapshot)
    assert run("--verify") == 0
    assert run() == 0
    assert snapshot.read_bytes() == legacy_snapshot.read_bytes()
    assert len(relay.calls) == 2


@pytest.mark.parametrize("config,expected", [(BASELINE, 16), (SHORT, 8)])
def test_mock_full_matrix(tmp_path, run_local, config, expected):
    _, relay, _ = run_local
    experiment = load_config(config)
    for sample in experiment.samples:
        path = sample.input_path(tmp_path / "assets/images")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(picture())
    command = ["--config", str(config), "--runs-dir", "simulation/runs"]
    assert cli.main(command) == 0
    assert len(relay.calls) == expected * 5 * 2
    assert cli.main([*command, "--verify"]) == 0
    assert len(relay.calls) == expected * 5 * 2


def test_contrast_entries_share_lock_and_skip_completed_round(contrast_case, monkeypatch):
    run, gateway = contrast_case
    entered, release = Event(), Event()
    generate = contrast.ImageRelay.generate

    # 在生图阶段停住第一个入口，再从另一个入口进入同一轮。
    def blocked_generate(self, experiment, description):
        entered.set()
        assert release.wait(5)
        return generate(self, experiment, description)

    monkeypatch.setattr(contrast.ImageRelay, "generate", blocked_generate)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(run, contrast.main)
        try:
            assert entered.wait(5)
            assert run(cli.main) == 1
        finally:
            release.set()
        assert first.result() == 0
    assert run(cli.main) == 0
    assert [path for path, _ in gateway.calls] == ["/v1/chat/completions", "/v1/images/generations"]


def test_contrast_pending_blocks_other_entry(contrast_case, monkeypatch):
    run, gateway = contrast_case
    original = FakeRelay.__call__

    def timeout(self, request):
        result = original(self, request)
        if request.url.path.endswith("/generations"):
            raise httpx.ReadTimeout("mock timeout")
        return result

    monkeypatch.setattr(FakeRelay, "__call__", timeout)
    assert run(contrast.main) == 1
    assert Path("runs/.role2/exp3a_vlm_terra/poster_01/round_01/pending.json").exists()
    assert run(cli.main) == 1
    assert len(gateway.calls) == 2


@pytest.mark.parametrize(
    "status,download_id", [(404, "download-17"), (200, "download-17"), (404, None)]
)
def test_image_download_failure_tracks_both_requests(contrast_case, status, download_id):
    run, gateway = contrast_case
    gateway.response_kind = "url"
    gateway.download_status = status
    gateway.images = [b"corrupt"]
    if download_id:
        gateway.download_headers = {"x-request-id": download_id}
    assert run(contrast.main) == 1
    record = json.loads(
        Path("runs/.role2/exp3a_vlm_terra/failures.jsonl").read_text(encoding="utf-8")
    )
    assert record["stage"] == ("image_decode" if status == 200 else "image_download")
    assert record["http_status"] == status
    assert record["request_id"] == record["download_request_id"] == download_id
    assert record["generation_request_id"] == "generation-42"
    assert run(cli.main) == 1
    assert len(gateway.calls) == 3


@pytest.mark.parametrize("group", ["exp3a_vlm_terra", "exp3b_t2i_flux"])
def test_contrast_station_identity_and_offline_verify(contrast_case, group):
    run, gateway = contrast_case
    assert run(group=group) == 0
    env = Path(".env")
    env.write_text(
        "RELAY_BASE_URL=https://RELAY.example:443/v1/\nRELAY_API_KEY=rotated\n", encoding="utf-8"
    )
    assert run(group=group, rounds=2) == 0
    snapshot = Path("runs") / group / "experiment_config.json"
    recipe = json.loads(snapshot.read_text(encoding="utf-8"))
    ids = recipe.pop("relay_sites")
    assert set(ids) == {"describer", "generator"} and all(len(v) == 64 for v in ids.values())
    for stage in ("DESCRIBER", "GENERATOR"):
        env.write_text(
            "RELAY_BASE_URL=https://relay.example/v1\n"
            "RELAY_DESCRIBER_API_KEY=one\nRELAY_GENERATOR_API_KEY=two\n"
            f"RELAY_{stage}_BASE_URL=https://other.example/v1\n",
            encoding="utf-8",
        )
        assert run(group=group, rounds=3) == 1
        assert len(gateway.calls) == 4
    env.unlink()
    assert run(group=group, rounds=2, extra=["--verify"]) == 0
    snapshot.write_text(json.dumps(recipe), encoding="utf-8")
    assert run(group=group, rounds=2, extra=["--verify"]) == 0
    env.write_text("RELAY_BASE_URL=https://relay.example/v1\nRELAY_API_KEY=one\n", encoding="utf-8")
    assert run(group=group, rounds=3) == 1
    assert len(gateway.calls) == 4


def test_legacy_pending_refuses_site_adoption(contrast_case):
    run, gateway = contrast_case
    gateway.generation_status = 503
    assert run(contrast.main) == 1
    path = Path("runs/exp3a_vlm_terra/experiment_config.json")
    recipe = json.loads(path.read_text(encoding="utf-8"))
    del recipe["relay_sites"]
    path.write_text(json.dumps(recipe), encoding="utf-8")
    assert run(cli.main, extra=["--confirmed-unsent-round", "1"]) == 1
    assert json.loads(path.read_text(encoding="utf-8")) == recipe
    assert len(gateway.calls) == 2
