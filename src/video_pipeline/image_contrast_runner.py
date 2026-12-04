import argparse
import sys
from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from io import BytesIO
from pathlib import Path
from time import perf_counter

from PIL import Image, UnidentifiedImageError
from src.image_request import generation_request

from .archive import (
    check_relay_snapshot,
    check_snapshot,
    ensure_original,
    experiment_lock,
    hash_media,
    load_experiment,
    load_yaml,
    new_round_state,
    publish_round,
    read_json,
    read_round,
    round_fields,
    round_path,
    snapshot_for,
    verify,
    write_json,
)
from .relay import RelayError, RelayHTTP, json_payload, load_settings, record_failure, request_id

TEMPERATURE = 0.2
MAX_TOKENS = 600
SIZE = "1024x1024"


def image_bytes(raw: bytes, *, require_png: bool = False) -> bytes:
    try:
        with Image.open(BytesIO(raw)) as source:
            source.verify()
        with Image.open(BytesIO(raw)) as source:
            source.load()
            if getattr(source, "n_frames", 1) != 1:
                raise ValueError("需要单帧图片")
            if source.format == "PNG":
                return raw
            if require_png:
                raise ValueError("归档图像必须为 PNG")
            buffer = BytesIO()
            source.convert(
                "RGBA" if "A" in source.getbands() or "transparency" in source.info else "RGB"
            ).save(
                buffer,
                format="PNG",
            )
            return buffer.getvalue()
    except (OSError, SyntaxError, Image.DecompressionBombError, UnidentifiedImageError):
        raise ValueError("图像无法完整解码") from None


def validate_image(path: Path) -> None:
    image_bytes(path.read_bytes(), require_png=True)


def check_controls(experiment, baseline_path):
    baseline = load_yaml(baseline_path)
    expected = {
        "exp_id": "exp1_baseline",
        "describer": "claude-sonnet-5-5",
        "generator": "gpt-image-2.6-sunburst",
        "prompt_mode": experiment.prompt_mode,
        "system_prompt": experiment.system_prompt,
        "user_prompt": experiment.user_prompt,
    }
    matched = {
        "exp3a_vlm_terra": ("gpt-6.1-terra", baseline.get("generator")),
        "exp3b_t2i_flux": (baseline.get("describer"), "flux-2-pro"),
    }
    if (
        any(baseline.get(key) != value for key, value in expected.items())
        or (experiment.describer, experiment.generator) != matched[experiment.exp_id]
        or not isinstance(baseline.get("samples"), list)
        or any(
            "assets/images/" + sample.path.as_posix() not in baseline["samples"]
            for sample in experiment.samples
        )
    ):
        raise ValueError(f"{baseline_path}: 详细提示词、配对样本或单变量模型配置不一致")


def check_baseline_snapshot(experiment, baseline_runs):
    directory = baseline_runs / "exp1_baseline"
    recipe = snapshot_for(
        experiment, temperature=TEMPERATURE, max_tokens=MAX_TOKENS, image_size=SIZE
    )
    recipe.update(describer="claude-sonnet-5-5", generator="gpt-image-2.6-sunburst")
    check_snapshot(directory, recipe)


def check_pairing(experiment, samples, assets, baseline_runs):
    for sample in samples:
        original = assets / sample.path
        base = round_path(baseline_runs, "exp1_baseline", sample.sample_id, 0) / "image.png"
        validate_image(original)
        validate_image(base)
        if hash_media(original) != hash_media(base):
            raise ValueError(f"{base}: 第 0 轮 SHA-256 与同编号正式原图不一致")


class ImageRelay(RelayHTTP):
    def describe(self, experiment, previous: Path) -> str:
        stage = "image_describe"
        encoded = b64encode(previous.read_bytes()).decode("ascii")
        response = self.request(
            stage,
            "POST",
            "/chat/completions",
            "describer",
            {
                "model": experiment.describer,
                "messages": [
                    {"role": "system", "content": experiment.system_prompt},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": experiment.user_prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": "data:image/png;base64," + encoded},
                            },
                        ],
                    },
                ],
                "temperature": TEMPERATURE,
                "max_tokens": MAX_TOKENS,
            },
        )
        try:
            content = json_payload(response, stage)["choices"][0]["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise ValueError
        except (IndexError, KeyError, TypeError, ValueError):
            raise RelayError(stage, "中转站没有返回非空描述", response) from None
        return content.strip()

    def generate(self, experiment, description):
        stage = "image_generate"
        url = self.settings.generator_base_url or self.settings.base_url
        path, body = generation_request(url, experiment.generator, description, SIZE)
        response = self.request(stage, "POST", path, "generator", body)
        generation_id = request_id(response)
        try:
            result = json_payload(response, stage)["data"][0]
            if result.get("b64_json"):
                raw = b64decode(result["b64_json"], validate=True)
            elif result.get("url"):
                download = self.download(result["url"], "image_download")
                raw = download.content
                response = download
                stage = "image_decode"
            else:
                raise ValueError
            return image_bytes(raw)
        except RelayError as error:
            error.generation_request_id = generation_id
            raise
        except (AttributeError, Base64Error, IndexError, KeyError, TypeError, ValueError):
            error = RelayError(stage, "生成响应缺少可解码图片", response)
            error.generation_request_id = generation_id
            raise error from None


def run(experiment, samples, limit, assets, root, relay, confirmed_unsent=None):
    recipe = snapshot_for(
        experiment, temperature=TEMPERATURE, max_tokens=MAX_TOKENS, image_size=SIZE
    )
    with experiment_lock(root, experiment.exp_id) as state:
        check_relay_snapshot(root / experiment.exp_id, recipe, relay.settings.site_ids())
        for sample in samples:
            ensure_original(root, experiment, sample, assets, validate_image)
            for number in range(1, limit + 1):
                target = round_path(root, experiment.exp_id, sample.sample_id, number)
                fields = round_fields(experiment, sample, number)
                if target.exists():
                    read_round(target, validate_image, fields)
                    continue
                if any(
                    round_path(root, experiment.exp_id, sample.sample_id, later).exists()
                    for later in range(number + 1, experiment.rounds + 1)
                ):
                    raise ValueError(f"{target}: 发现缺轮，先从原归档恢复")
                state_path = state / sample.sample_id / target.name / "pending.json"
                pending = read_json(state_path) if state_path.exists() else {}
                staged_media = state_path.with_name("image.png")
                if pending and not staged_media.exists() and confirmed_unsent != number:
                    raise ValueError(f"{target}: 上次生成状态待核对，确认未受理后才可重发")
                if confirmed_unsent == number and (not pending or staged_media.exists()):
                    raise ValueError(f"{target}: 此轮没有待核对的生图请求")
                try:
                    if not pending:
                        started = perf_counter()
                        description = relay.describe(
                            experiment, target.parent / f"round_{number - 1:02d}" / "image.png"
                        )
                        pending = new_round_state(
                            state_path,
                            {
                                "description": description,
                                "elapsed_describer_sec": perf_counter() - started,
                            },
                        )
                    if not staged_media.exists():
                        started = perf_counter()
                        raw = relay.generate(experiment, pending["description"])
                        pending["elapsed_generator_sec"] = perf_counter() - started
                        write_json(state_path, pending)
                        temporary = staged_media.with_suffix(".partial")
                        temporary.write_bytes(raw)
                        temporary.replace(staged_media)
                except RelayError as error:
                    record_failure(
                        state / "failures.jsonl",
                        experiment.exp_id,
                        sample.sample_id,
                        number,
                        error,
                        pending,
                    )
                    raise ValueError(f"{target}: {error.stage} {error}") from None
                publish_round(
                    target,
                    fields,
                    staged_media.read_bytes(),
                    validate_image,
                    pending["description"],
                    (pending["elapsed_describer_sec"], pending["elapsed_generator_sec"]),
                )
                print(f"{experiment.exp_id} {sample.sample_id} {target.name} 已归档")
                state_path.unlink()
                staged_media.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description="运行或校验角色 2 的同级图像对照")
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--baseline-config", type=Path, default=Path("configs/exp1_baseline.yaml"))
    parser.add_argument("--baseline-runs", type=Path, default=Path("runs"))
    parser.add_argument("--sample")
    parser.add_argument("--max-rounds", type=int)
    parser.add_argument("--assets-dir", type=Path, default=Path("assets/images"))
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--confirmed-unsent-round", type=int)
    args = parser.parse_args(argv)
    try:
        experiment = load_experiment(args.config, "image")
        check_controls(experiment, args.baseline_config)
        check_baseline_snapshot(experiment, args.baseline_runs)
        samples = tuple(
            sample
            for sample in experiment.samples
            if not args.sample or args.sample == sample.sample_id
        )
        limit = experiment.rounds if args.max_rounds is None else args.max_rounds
        if not samples or not 1 <= limit <= experiment.rounds:
            parser.error("样本或轮数与配置不符")
        if args.confirmed_unsent_round is not None and (
            args.verify or not args.sample or not 1 <= args.confirmed_unsent_round <= limit
        ):
            parser.error("确认重发须指定单个样本和有效轮次")
        if args.verify:
            check_relay_snapshot(
                args.runs_dir / experiment.exp_id,
                snapshot_for(
                    experiment, temperature=TEMPERATURE, max_tokens=MAX_TOKENS, image_size=SIZE
                ),
            )
            for sample in samples:
                a = round_path(args.runs_dir, experiment.exp_id, sample.sample_id, 0) / "image.png"
                b = (
                    round_path(args.baseline_runs, "exp1_baseline", sample.sample_id, 0)
                    / "image.png"
                )
                if hash_media(a) != hash_media(b):
                    raise ValueError(f"{a}: 第 0 轮 SHA-256 与基准组不一致")
            verify(args.runs_dir, experiment, samples, limit, validate_image)
        else:
            check_pairing(experiment, samples, args.assets_dir, args.baseline_runs)
            with ImageRelay(load_settings(args.env_file, exp_id=experiment.exp_id)) as relay:
                run(
                    experiment,
                    samples,
                    limit,
                    args.assets_dir,
                    args.runs_dir,
                    relay,
                    args.confirmed_unsent_round,
                )
    except (OSError, ValueError) as error:
        print(f"错误：{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
