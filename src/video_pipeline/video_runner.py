import argparse
import re
from base64 import b64encode
from pathlib import Path
from time import monotonic, sleep

from .archive import (
    check_relay_snapshot,
    ensure_original,
    experiment_lock,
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
from .prepare_videos import UPLOAD_LIMIT, validate_video
from .relay import REQUEST_ID, RelayError, RelayHTTP, json_payload, load_settings, record_failure

MAX_POLL_SEC = 600
POLL_INTERVAL_SEC = 5
PLACEHOLDER = re.compile(r"\{\{([a-z_][a-z0-9_]*)\}\}")


def substitute(value, variables):
    if isinstance(value, str):
        return PLACEHOLDER.sub(lambda match: variables[match[1]], value)
    if isinstance(value, list):
        return [substitute(item, variables) for item in value]
    if isinstance(value, dict):
        return {key: substitute(item, variables) for key, item in value.items()}
    return value


def response_value(payload, selector):
    for key in selector.split("."):
        payload = payload[int(key)] if isinstance(payload, list) else payload[key]
    if not isinstance(payload, str) or not payload.strip():
        raise ValueError("预期响应字段为非空字符串")
    return payload.strip()


def load_profile(path, *, frames=False):
    config = load_yaml(path)
    required = {
        "describe": {"path", "method", "body", "description_field"},
        "submit": {"path", "method", "body", "task_id_field"},
        "poll": {
            "path",
            "method",
            "status_field",
            "download_url_field",
            "pending",
            "success",
            "failure",
        },
    }
    optional = {"auth_header", "auth_prefix", "body"}
    if config.keys() != required.keys():
        raise ValueError(f"{path}: 需提供 describe、submit、poll 三个接口节")
    for name, fields in required.items():
        section = config[name]
        allowed = fields | optional
        if name == "submit":
            allowed.add("dashscope_async")
        if not isinstance(section, dict) or not fields <= section.keys() <= allowed:
            raise ValueError(f"{path}: {name} 接口字段缺失或不受支持")
        if type(section.get("dashscope_async", False)) is not bool:
            raise ValueError(f"{path}: dashscope_async 必须为布尔值")
        for key in fields - {"body", "pending", "success", "failure"}:
            if not isinstance(section[key], str) or not section[key]:
                raise ValueError(f"{path}: {name}.{key} 必须为非空字符串")
        if section["method"] not in ({"GET", "POST"} if name == "poll" else {"POST"}):
            raise ValueError(f"{path}: {name}.method 无效")
        if "body" in section and not isinstance(section["body"], dict):
            raise ValueError(f"{path}: {name}.body 必须为映射")
        if not re.fullmatch(r"[A-Za-z0-9-]+", section.get("auth_header", "Authorization")):
            raise ValueError(f"{path}: {name}.auth_header 无效")
        if not isinstance(section.get("auth_prefix", ""), str):
            raise ValueError(f"{path}: {name}.auth_prefix 必须为文本")
    statuses = []
    for name in ("pending", "success", "failure"):
        values = config["poll"][name]
        if (
            not isinstance(values, list)
            or not values
            or any(not isinstance(x, str) or not x for x in values)
        ):
            raise ValueError(f"{path}: poll.{name} 需要非空状态列表")
        statuses.extend(values)
    if len(set(statuses)) != len(statuses):
        raise ValueError(f"{path}: 轮询状态列表不能重叠")
    # 试填模板，发出第一个请求前发现未知占位符。
    media_fields = ("frame_image_url",) if frames else ("video_base64", "video_data_url")
    test_variables = {
        "describe": (
            "model",
            "system_prompt",
            "user_prompt",
            "thinking_level",
            *media_fields,
        ),
        "submit": ("model", "description"),
        "poll": ("task_id",),
    }
    for name, variables in test_variables.items():
        section = config[name]
        try:
            declared = {key: "sample" for key in variables}
            resolved = substitute(section["path"], declared)
            substitute(section.get("body"), declared)
        except KeyError:
            raise ValueError(f"{path}: {name} 含未定义的占位符") from None
        if (
            not resolved.startswith("/")
            or resolved.startswith("//")
            or any(char in resolved for char in "?#\\")
        ):
            raise ValueError(f"{path}: {name}.path 必须为相对接口路径")
    if frames and "{{frame_image_url}}" not in str(config["describe"]["body"]):
        raise ValueError(f"{path}: 抽帧配置的 describe.body 必须使用 frame_image_url")
    return config


class VideoRelay(RelayHTTP):
    def __init__(self, settings, profile, transport=None):
        super().__init__(settings, transport)
        self.profile = profile

    def _call(self, kind, role, variables, timeout=120):
        stage = "video_" + kind
        section = self.profile[kind]
        response = self.request(
            stage,
            section["method"],
            substitute(section["path"], variables),
            role,
            substitute(section.get("body"), variables),
            timeout=timeout,
            auth_header=section.get("auth_header", "Authorization"),
            auth_prefix=section.get("auth_prefix", "Bearer "),
            extra_headers={"X-DashScope-Async": "enable"}
            if section.get("dashscope_async")
            else None,
        )
        return response, json_payload(response, stage)

    def describe(self, experiment, previous):
        raw = previous.read_bytes()
        if len(raw) > UPLOAD_LIMIT:
            raise RelayError("video_describe", "上一轮视频超过 10 MB，无法直接提交")
        encoded = b64encode(raw).decode("ascii")
        description, _, _ = self._describe(
            experiment,
            {"video_base64": encoded, "video_data_url": "data:video/mp4;base64," + encoded},
        )
        return description

    def describe_frames(self, experiment, jpeg):
        encoded = b64encode(jpeg).decode("ascii")
        return self._describe(experiment, {"frame_image_url": "data:image/jpeg;base64," + encoded})

    def _describe(self, experiment, media):
        response, payload = self._call(
            "describe",
            "describer",
            {
                "model": experiment.describer,
                "system_prompt": experiment.system_prompt,
                "user_prompt": experiment.user_prompt,
                "thinking_level": experiment.thinking_level,
                **media,
            },
        )
        try:
            description = response_value(payload, self.profile["describe"]["description_field"])
        except (IndexError, KeyError, TypeError, ValueError):
            raise RelayError("video_describe", "缺少有效视频描述", response) from None
        return description, response, payload

    def submit(self, experiment, description):
        response, payload = self._call(
            "submit",
            "generator",
            {
                "model": experiment.generator,
                "description": description,
            },
        )
        try:
            task_id = response_value(payload, self.profile["submit"]["task_id_field"])
            if not REQUEST_ID.fullmatch(task_id):
                raise ValueError
            return task_id
        except (IndexError, KeyError, TypeError, ValueError):
            raise RelayError(
                "video_submit", "找不到有效任务 ID，请核对中转记录", response
            ) from None

    def wait_for_video(self, task_id, max_seconds, interval):
        deadline = monotonic() + max_seconds
        poll_config = self.profile["poll"]
        response = None
        while (remaining := deadline - monotonic()) > 0:
            response, payload = self._call(
                "poll", "generator", {"task_id": task_id}, timeout=min(120, remaining)
            )
            try:
                status = response_value(payload, poll_config["status_field"])
                if status in poll_config["success"]:
                    return response_value(payload, poll_config["download_url_field"])
            except (IndexError, KeyError, TypeError, ValueError):
                raise RelayError("video_poll", "视频任务状态或下载地址缺失", response) from None
            if status in poll_config["failure"]:
                raise RelayError(
                    "video_poll", "中转站报告任务失败，请核对任务记录", response, terminal=True
                )
            if status not in poll_config["pending"]:
                raise RelayError("video_poll", "中转站返回未配置的任务状态", response)
            sleep(max(0, min(interval, deadline - monotonic())))
        raise RelayError("video_poll", "任务轮询超时，下次续跑将查询原任务", response)


def run(
    experiment,
    samples,
    limit,
    assets,
    root,
    relay,
    max_seconds=MAX_POLL_SEC,
    interval=POLL_INTERVAL_SEC,
    confirmed_unsent=None,
    confirmed_failed=None,
    recovered_task=None,
    reviewed_description=None,
):
    recipe = snapshot_for(
        experiment, thinking_level=experiment.thinking_level, relay_protocol=relay.profile
    )
    with experiment_lock(root, experiment.exp_id) as state:
        check_relay_snapshot(root / experiment.exp_id, recipe, relay.settings.site_ids())
        for sample in samples:
            ensure_original(root, experiment, sample, assets, validate_video)
        for sample in samples:
            for number in range(1, limit + 1):
                target = round_path(root, experiment.exp_id, sample.sample_id, number)
                fields = round_fields(experiment, sample, number)
                if target.exists():
                    read_round(target, validate_video, fields)
                    continue
                if any(
                    round_path(root, experiment.exp_id, sample.sample_id, later).exists()
                    for later in range(number + 1, experiment.rounds + 1)
                ):
                    raise ValueError(f"{target}: 发现缺轮，先从原归档恢复")

                previous = target.parent / f"round_{number - 1:02d}" / "video.mp4"
                reviewed = (
                    reviewed_description(sample, number, previous) if reviewed_description else None
                )
                state_path = state / sample.sample_id / target.name / "pending.json"
                staged = state_path.with_name("video.mp4")
                pending = read_json(state_path) if state_path.exists() else {}
                if reviewed and pending and pending["description"] != reviewed[0]:
                    raise ValueError(f"{target}: 待提交描述与已审核描述不一致")
                task_id = pending.get("task_id")
                if recovered_task and recovered_task[0] == number:
                    if not pending or task_id:
                        raise ValueError(f"{target}: 此轮没有待补录任务 ID 的请求")
                    task_id = recovered_task[1]
                    pending["task_id"] = task_id
                    write_json(state_path, pending)
                if confirmed_failed == number:
                    if not task_id or not pending.get("terminal_failure"):
                        raise ValueError(f"{target}: 此轮没有已记录的终止任务")
                    pending.pop("task_id")
                    pending.pop("terminal_failure")
                    pending = new_round_state(state_path, pending)
                    task_id = None
                elif pending.get("terminal_failure"):
                    raise ValueError(f"{target}: 中转站报告任务终止，重试前先确认任务结果")
                if pending and not task_id and number not in (confirmed_unsent, confirmed_failed):
                    raise ValueError(f"{target}: 提交状态未知，先在中转站核对是否受理")
                if confirmed_unsent == number and (not pending or task_id):
                    raise ValueError(f"{target}: 此轮无状态未知且可确认重发的提交")
                started = monotonic()
                try:
                    if not pending:
                        if reviewed:
                            description, elapsed = reviewed
                        else:
                            description = relay.describe(experiment, previous)
                            elapsed = monotonic() - started
                        pending = new_round_state(
                            state_path,
                            {
                                "description": description,
                                "elapsed_describer_sec": elapsed,
                                "elapsed_generator_sec": 0,
                            },
                        )
                        started = monotonic()
                    if not task_id:
                        task_id = relay.submit(experiment, pending["description"])
                        pending["task_id"] = task_id
                        write_json(state_path, pending)
                    if not staged.exists():
                        url = relay.wait_for_video(task_id, max_seconds, interval)
                        response = relay.download(url, "video_download")
                        partial = staged.with_suffix(".partial.mp4")
                        partial.write_bytes(response.content)
                        try:
                            validate_video(partial)
                            if partial.stat().st_size > UPLOAD_LIMIT:
                                raise ValueError("视频超过后续直传大小")
                        except (OSError, ValueError):
                            raise RelayError(
                                "video_decode", "下载视频无法完整解码或超过 10 MB", response
                            ) from None
                        pending["elapsed_generator_sec"] += monotonic() - started
                        write_json(state_path, pending)
                        partial.replace(staged)
                except RelayError as error:
                    if pending:
                        pending["elapsed_generator_sec"] += monotonic() - started
                        if error.terminal:
                            pending["terminal_failure"] = True
                        write_json(state_path, pending)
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
                    staged.read_bytes(),
                    validate_video,
                    pending["description"],
                    (pending["elapsed_describer_sec"], pending["elapsed_generator_sec"]),
                )
                print(f"{experiment.exp_id} {sample.sample_id} {target.name} 已归档")
                state_path.unlink()
                staged.unlink()


def main(argv=None):
    parser = argparse.ArgumentParser(description="运行或校验角色 2 的短视频传话")
    parser.add_argument("--config", type=Path, default=Path("configs/exp4_video.yaml"))
    parser.add_argument("--relay-config", type=Path, help="按项目实际接口文档填写的本机 YAML")
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    parser.add_argument("--sample")
    parser.add_argument("--max-rounds", type=int)
    parser.add_argument("--assets-dir", type=Path, default=Path("assets/videos"))
    parser.add_argument("--runs-dir", type=Path, default=Path("runs"))
    parser.add_argument("--poll-timeout", type=float, default=MAX_POLL_SEC)
    parser.add_argument("--verify", action="store_true")
    recovery = parser.add_mutually_exclusive_group()
    recovery.add_argument("--confirmed-unsent-round", type=int)
    recovery.add_argument("--confirmed-failed-round", type=int)
    recovery.add_argument("--recover-task", nargs=2, metavar=("ROUND", "TASK_ID"))
    args = parser.parse_args(argv)
    try:
        experiment = load_experiment(args.config, "video")
        samples = tuple(
            sample
            for sample in experiment.samples
            if not args.sample or args.sample == sample.sample_id
        )
        limit = experiment.rounds if args.max_rounds is None else args.max_rounds
        if (
            not samples
            or not 1 <= limit <= experiment.rounds
            or not 0 < args.poll_timeout < float("inf")
        ):
            parser.error("样本、轮数或轮询时限无效")
        recovery_round = (
            args.confirmed_unsent_round
            if args.confirmed_unsent_round is not None
            else args.confirmed_failed_round
        )
        recovered_task = None
        if args.recover_task:
            recovery_round = int(args.recover_task[0])
            if not REQUEST_ID.fullmatch(args.recover_task[1]):
                parser.error("任务 ID 格式无效")
            recovered_task = (recovery_round, args.recover_task[1])
        if recovery_round is not None and (
            args.verify or not args.sample or not 1 <= recovery_round <= limit
        ):
            parser.error("恢复任务须指定单个样本和有效轮次")
        directory = args.runs_dir / experiment.exp_id
        if args.verify:
            profile = (
                load_profile(args.relay_config)
                if args.relay_config
                else read_json(directory / "experiment_config.json").get("relay_protocol")
            )
            if not isinstance(profile, dict) or not profile:
                raise ValueError("快照缺少中转接口配置")
            check_relay_snapshot(
                directory,
                snapshot_for(
                    experiment, thinking_level=experiment.thinking_level, relay_protocol=profile
                ),
            )
            verify(args.runs_dir, experiment, samples, limit, validate_video)
        else:
            if not args.relay_config:
                parser.error("真实运行需要 --relay-config，请使用项目中转站实际文档")
            with VideoRelay(
                load_settings(args.env_file, video=True), load_profile(args.relay_config)
            ) as relay:
                run(
                    experiment,
                    samples,
                    limit,
                    args.assets_dir,
                    args.runs_dir,
                    relay,
                    max_seconds=args.poll_timeout,
                    confirmed_unsent=args.confirmed_unsent_round,
                    confirmed_failed=args.confirmed_failed_round,
                    recovered_task=recovered_task,
                )
    except (OSError, ValueError) as error:
        parser.exit(1, f"错误：{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
