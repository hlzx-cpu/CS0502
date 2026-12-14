import argparse
import math
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep

import cv2

from . import frame_input, video_runner
from .archive import (
    SHANGHAI,
    check_relay_snapshot,
    ensure_original,
    experiment_lock,
    hash_media,
    load_experiment,
    read_json,
    read_round,
    round_fields,
    round_path,
    snapshot_for,
    verify,
    write_json,
)
from .prepare_videos import validate_video
from .relay import REQUEST_ID, RelayError, load_settings, record_failure, request_id

FRAME_PROFILE = Path("configs/exp4_video_frames_relay.yaml")
INPUT_PROTOCOL = {
    "representation": "timestamped_jpeg_contact_sheet",
    "sampling_fps": frame_input.SAMPLE_FPS,
    "include_last_frame": True,
    "order": "row_major",
    "prompt": "unchanged_from_configs/exp4_video.yaml",
    "visual_grounding_review": "each_description_reviewed_before_generation",
    "source_crop": "only fixed left-right padding of the two portrait round_00 assets",
}


def evidence_path(root, sample, number):
    return root / sample.sample_id / f"round_{number:02d}"


def prepare(source, evidence, sample, number, font):
    if not evidence.exists():
        frame_input.export_input(
            source,
            evidence,
            font,
            crop_portrait=number == 1 and sample.sample_id in frame_input.PORTRAIT_SAMPLES,
        )
    return read_input(source, evidence)


def read_input(source, evidence):
    record = read_json(evidence / "input.json")
    jpeg = (evidence / frame_input.SHEET_NAME).read_bytes()
    if record.get("video_sha256") != hash_media(source):
        raise ValueError(f"{evidence}: 上一轮视频与输入清单不一致")
    if record.get("image_sha256") != sha256(jpeg).hexdigest():
        raise ValueError(f"{evidence}: 拼图与输入清单不一致")
    return record, jpeg


def read_description(evidence, image_hash):
    receipt = read_json(evidence / "receipt.json")
    if receipt.get("status") != "received" or receipt.get("input_sha256") != image_hash:
        raise ValueError(f"{evidence}: 缺少与拼图对应的 Gemini 回执")
    description = (evidence / "description.txt").read_bytes()
    description_hash = sha256(description).hexdigest()
    elapsed = receipt.get("elapsed_describer_sec")
    if (
        not description.strip()
        or receipt.get("description_sha256", description_hash) != description_hash
        or type(elapsed) not in (int, float)
        or not math.isfinite(elapsed)
        or elapsed < 0
    ):
        raise ValueError(f"{evidence}: 描述或回执无效")
    return (
        description.decode("utf-8"),
        elapsed,
        {
            "description_sha256": description_hash,
            "image_sha256": image_hash,
        },
    )


def approve(source, evidence):
    record, _ = read_input(source, evidence)
    _, _, reviewed = read_description(evidence, record["image_sha256"])
    destination = evidence / "reviewed.json"
    if destination.exists():
        if read_json(destination) != reviewed:
            raise ValueError(f"{evidence}: 审核后的拼图或描述已变化")
    else:
        write_json(destination, reviewed)


def reviewed_description(source, evidence):
    record, _ = read_input(source, evidence)
    description, elapsed, hashes = read_description(evidence, record["image_sha256"])
    marker = evidence / "reviewed.json"
    if not marker.is_file() or read_json(marker) != hashes:
        raise ValueError(f"{evidence}: 请先查看拼图和描述，再用 approve 审核")
    return description, elapsed


def describe(experiment, sample, number, evidence, input_record, jpeg, relay, state):
    receipt = evidence / "receipt.json"
    image_hash = input_record["image_sha256"]
    if receipt.exists():
        description, _, _ = read_description(evidence, image_hash)
        print(description)
        return
    attempts = sorted(evidence.glob("attempt_*.json"), key=lambda p: int(p.stem[8:]))
    if attempts:
        previous = read_json(attempts[-1])
        if previous.get("status") != "error" or previous.get("http_status") not in (429, 503):
            raise ValueError(f"{evidence}: 请先核对上一笔 Gemini 请求和回执")
    for index, delay in enumerate((0, 35, 55), start=len(attempts) + 1):
        if delay:
            sleep(delay)
        attempt = evidence / f"attempt_{index:02d}.json"
        stamp = {
            "model": experiment.describer,
            "created_at": datetime.now(SHANGHAI).isoformat(timespec="seconds"),
            "input_sha256": image_hash,
            "status": "pending",
        }
        write_json(attempt, stamp)
        started = monotonic()
        try:
            description, response, payload = relay.describe_frames(experiment, jpeg)
        except RelayError as error:
            write_json(
                attempt,
                {
                    **stamp,
                    "status": "error",
                    "http_status": error.status,
                    "request_id": error.request_id,
                    "reason": str(error),
                },
            )
            record_failure(
                state / "failures.jsonl", experiment.exp_id, sample.sample_id, number, error
            )
            if error.status == 503 and delay != 55:
                continue
            raise
        elapsed = round(monotonic() - started, 3)
        text = description.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
        usage = payload.get("usage")
        result = {
            **stamp,
            "status": "received",
            "http_status": response.status_code,
            "request_id": request_id(response),
            "elapsed_describer_sec": elapsed,
            "description_sha256": sha256(text).hexdigest(),
            "usage": {
                key: usage[key]
                for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                if isinstance(usage, dict) and type(usage.get(key)) is int
            },
        }
        (evidence / "description.txt").write_bytes(text)
        write_json(receipt, result)
        write_json(attempt, result)
        print(description)
        return


def verify_batch(experiment, samples, runs, assets, evidence, font):
    verify(runs, experiment, samples, experiment.rounds, validate_video)
    counts = set()
    with TemporaryDirectory(prefix="group4-verify-") as scratch:
        for sample in samples:
            directory = round_path(runs, experiment.exp_id, sample.sample_id, 0).parent
            if hash_media(assets / sample.path) != hash_media(directory / "round_00/video.mp4"):
                raise ValueError(f"{directory}: 第 0 轮视频与正式原片不一致")
            for number in range(1, experiment.rounds + 1):
                name = f"round_{number:02d}"
                source = directory / f"round_{number - 1:02d}" / "video.mp4"
                reference = evidence_path(evidence, sample, number)
                target = Path(scratch) / sample.sample_id / name
                rebuilt, _ = prepare(source, target, sample, number, font)
                frame_input.verify_evidence(
                    target, rebuilt, reference, directory / name / "description.txt"
                )
                _, elapsed = reviewed_description(source, reference)
                if (
                    elapsed
                    != read_json(directory / name / "metadata.json")["elapsed_describer_sec"]
                ):
                    raise ValueError(f"{reference}: 描述用时与正式元数据不一致")
                frame_count = len(rebuilt["frame_times_seconds"])
                counts.add(frame_count)
                print(f"{sample.sample_id} {name} {frame_count} 帧核验通过")
    print(
        f"已核验 {len(samples) * experiment.rounds} 个传递轮次，"
        f"含原片共 {len(samples) * (experiment.rounds + 1)} 条归档记录，"
        f"每张拼图帧数 {', '.join(map(str, sorted(counts)))}"
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description="组 4 正式带时标拼图工作流")
    parser.add_argument("mode", choices=("prepare", "describe", "approve", "generate", "verify"))
    parser.add_argument("--config", type=Path, default=Path("configs/exp4_video.yaml"))
    parser.add_argument("--relay-config", type=Path, default=FRAME_PROFILE)
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--assets-dir", type=Path, default=Path("assets/videos"))
    parser.add_argument("--evidence-dir", type=Path, default=Path("outputs/group4_frame_evidence"))
    parser.add_argument("--font", type=Path, default=frame_input.DEFAULT_FONT)
    parser.add_argument("--sample")
    parser.add_argument("--round", type=int)
    parser.add_argument("--poll-timeout", type=float, default=video_runner.MAX_POLL_SEC)
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--recover-task", metavar="TASK_ID")
    recovery.add_argument("--confirmed-unsent", action="store_true")
    recovery.add_argument("--confirmed-failed", action="store_true")
    args = parser.parse_args(argv)
    try:
        experiment = load_experiment(args.config, "video")
        samples = tuple(
            s for s in experiment.samples if not args.sample or s.sample_id == args.sample
        )
        if not samples or not 0 < args.poll_timeout < float("inf"):
            parser.error("样本或轮询时限无效")
        if args.mode == "verify":
            if args.round is not None:
                parser.error("verify 核对所选样本的全部轮次")
        elif not args.sample or args.round is None or not 1 <= args.round <= experiment.rounds:
            parser.error("请指定 --sample 和本轮 --round")
        if args.recover_task and not REQUEST_ID.fullmatch(args.recover_task):
            parser.error("任务 ID 格式无效")
        if args.mode != "generate" and (
            args.recover_task or args.confirmed_unsent or args.confirmed_failed
        ):
            parser.error("任务恢复参数仅用于 generate")
        profile = video_runner.load_profile(args.relay_config, frames=True)
        archive = args.runs_dir / experiment.exp_id
        recipe = snapshot_for(
            experiment, thinking_level=experiment.thinking_level, relay_protocol=profile
        )
        if args.mode == "verify":
            check_relay_snapshot(archive, recipe)
            protocol = read_json(archive / "input_protocol.json")
            if any(protocol.get(key) != value for key, value in INPUT_PROTOCOL.items()):
                raise ValueError(f"{archive}: 抽帧协议与正式批次不符")
            verify_batch(
                experiment, samples, args.runs_dir, args.assets_dir, args.evidence_dir, args.font
            )
            return 0

        sample, number = samples[0], args.round
        target = round_path(args.runs_dir, experiment.exp_id, sample.sample_id, number)
        source = target.parent / f"round_{number - 1:02d}" / "video.mp4"
        evidence = evidence_path(args.evidence_dir, sample, number)
        if args.mode == "generate":
            if not source.is_file():
                raise ValueError(f"缺少上一轮视频 {source}")

            def read_reviewed(item, current, previous):
                return reviewed_description(
                    previous, evidence_path(args.evidence_dir, item, current)
                )

            settings = load_settings(args.env_file, video=True)
            with video_runner.VideoRelay(settings, profile) as relay:
                video_runner.run(
                    experiment,
                    samples,
                    number,
                    args.assets_dir,
                    args.runs_dir,
                    relay,
                    max_seconds=args.poll_timeout,
                    confirmed_unsent=number if args.confirmed_unsent else None,
                    confirmed_failed=number if args.confirmed_failed else None,
                    recovered_task=(number, args.recover_task) if args.recover_task else None,
                    reviewed_description=read_reviewed,
                )
            return 0

        with experiment_lock(args.runs_dir, experiment.exp_id) as state:
            if args.mode == "approve":
                approve(source, evidence)
                print(f"{evidence} 已记录审核")
                return 0
            if target.exists():
                read_round(target, validate_video, round_fields(experiment, sample, number))
                print(f"{target} 已完成")
                return 0
            settings = load_settings(args.env_file, video=True)
            check_relay_snapshot(archive, recipe, settings.site_ids())
            if number == 1:
                ensure_original(args.runs_dir, experiment, sample, args.assets_dir, validate_video)
            protocol = archive / "input_protocol.json"
            if not protocol.exists():
                write_json(
                    protocol, {**INPUT_PROTOCOL, "evidence_directory": args.evidence_dir.as_posix()}
                )
            inputs, jpeg = prepare(source, evidence, sample, number, args.font)
            print(f"{evidence} · {len(inputs['frame_times_seconds'])} 帧")
            if args.mode == "describe":
                with video_runner.VideoRelay(settings, profile) as relay:
                    describe(experiment, sample, number, evidence, inputs, jpeg, relay, state)
    except (OSError, ValueError, KeyError, RelayError, cv2.error) as error:
        parser.exit(1, f"错误：{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
